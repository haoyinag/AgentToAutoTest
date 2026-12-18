"""Zero-dependency parser for modern XMind (.xmind ZIP containing content.json)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from casetorun.core.models import (
    AcceptanceCriterion,
    AutomationMode,
    EvidenceType,
    TestCase,
    TestSuiteIR,
)
from casetorun.parsers.json_parser import _looks_ambiguous

PRECONDITION_PREFIXES = ("precondition:", "preconditions:", "前置:", "前置条件:", "前提:")
EXPECTED_PREFIXES = ("expected:", "expect:", "预期:", "预期结果:", "验收:")
MANUAL_PREFIXES = ("[manual]", "manual:", "[人工]", "人工:")


def _attached_children(topic: dict[str, Any]) -> list[dict[str, Any]]:
    children = topic.get("children")
    if not isinstance(children, dict):
        return []
    attached = children.get("attached")
    return attached if isinstance(attached, list) else []


def _extract_note(topic: dict[str, Any]) -> str:
    notes = topic.get("notes")
    if not isinstance(notes, dict):
        return ""
    plain = notes.get("plain")
    if isinstance(plain, dict) and isinstance(plain.get("content"), str):
        return plain["content"].strip()
    return ""


def _extract_priority(topic: dict[str, Any]) -> str:
    markers = topic.get("markers")
    if isinstance(markers, list):
        for marker in markers:
            marker_id = str(marker.get("markerId", "")) if isinstance(marker, dict) else str(marker)
            if marker_id.startswith("priority-"):
                return f"P{marker_id.split('-', 1)[1]}"
    return "P1"


def _strip_prefix(text: str, prefixes: tuple[str, ...]) -> tuple[bool, str]:
    lowered = text.strip().lower()
    for p in prefixes:
        if lowered.startswith(p.lower()):
            return True, text.strip()[len(p) :].strip()
    return False, text.strip()


class XMindCaseParser:
    """Parses modern XMind files (content.json inside .xmind zip) into TestSuiteIR.

    Expected default mind-map hierarchy:
      Root Topic (Suite Name)
        └── Module Topic
              └── Test Case Topic (optional priority marker, notes -> preconditions)
                    └── Step / Precondition / Expected Topic
                          └── Expected Result Topic (leaf -> AcceptanceCriterion)
    """

    def parse(self, path: Path) -> TestSuiteIR:
        if not zipfile.is_zipfile(path):
            raise ValueError(f"File '{path}' is not a valid .xmind ZIP archive.")

        with zipfile.ZipFile(path, "r") as zf:
            if "content.json" not in zf.namelist():
                raise ValueError(
                    f"'{path.name}' does not contain 'content.json'. "
                    "Legacy XMind 8 XML-only archives are not supported in v0.1."
                )
            sheets = json.loads(zf.read("content.json").decode("utf-8"))

        if not isinstance(sheets, list) or not sheets:
            raise ValueError(f"'{path.name}' has no sheets in content.json.")

        root_sheet = sheets[0]
        root_topic = root_sheet.get("rootTopic")
        if not isinstance(root_topic, dict):
            raise ValueError(f"'{path.name}' sheet[0] is missing rootTopic.")

        suite_name = str(root_topic.get("title") or path.stem).strip()
        cases: list[TestCase] = []
        counter = 0

        for mod_idx, module_node in enumerate(_attached_children(root_topic), start=1):
            module_name = str(module_node.get("title") or f"module-{mod_idx}").strip()
            for case_idx, case_node in enumerate(_attached_children(module_node), start=1):
                counter += 1
                case_id = f"TC-{counter:03d}"
                source_ref = f"{path.name}#sheet0/m{mod_idx}/c{case_idx}"
                cases.append(
                    self._parse_case_node(
                        case_node=case_node,
                        case_id=case_id,
                        module_name=module_name,
                        source_ref=source_ref,
                    )
                )

        return TestSuiteIR(
            suite_name=suite_name,
            source_file=str(path),
            cases=cases,
        )

    def _parse_case_node(
        self,
        case_node: dict[str, Any],
        case_id: str,
        module_name: str,
        source_ref: str,
    ) -> TestCase:
        title = str(case_node.get("title") or case_id).strip()
        priority = _extract_priority(case_node)
        preconditions: list[str] = []
        steps: list[str] = []
        expected_items: list[tuple[str, AutomationMode]] = []

        note = _extract_note(case_node)
        if note:
            preconditions.append(note)

        labels = case_node.get("labels")
        tags = [str(lb).strip() for lb in labels if str(lb).strip()] if isinstance(labels, list) else []

        for child in _attached_children(case_node):
            child_title = str(child.get("title") or "").strip()
            if not child_title:
                continue

            is_pre, pre_text = _strip_prefix(child_title, PRECONDITION_PREFIXES)
            if is_pre:
                if pre_text:
                    preconditions.append(pre_text)
                for sub in _attached_children(child):
                    sub_text = str(sub.get("title") or "").strip()
                    if sub_text:
                        preconditions.append(sub_text)
                continue

            is_exp, exp_text = _strip_prefix(child_title, EXPECTED_PREFIXES)
            if is_exp:
                if exp_text:
                    expected_items.append(self._classify_expected(exp_text))
                for sub in _attached_children(child):
                    sub_text = str(sub.get("title") or "").strip()
                    if sub_text:
                        expected_items.append(self._classify_expected(sub_text))
                continue

            # Otherwise treat as a step; its children (if any) are expected outcomes.
            steps.append(child_title)
            for leaf in _attached_children(child):
                leaf_text = str(leaf.get("title") or "").strip()
                if leaf_text:
                    _, clean_leaf = _strip_prefix(leaf_text, EXPECTED_PREFIXES)
                    expected_items.append(self._classify_expected(clean_leaf))

        acs: list[AcceptanceCriterion] = []
        if not expected_items:
            acs.append(
                AcceptanceCriterion(
                    id=f"{case_id}-AC-1",
                    description="Clarify missing expected outcome",
                    expected="",
                    automation_mode=AutomationMode.NEEDS_CLARIFICATION,
                    clarification_note=f"XMind case '{title}' has no expected outcome nodes.",
                    required_evidence=[EvidenceType.LOG],
                )
            )
        else:
            for ac_idx, (exp_text, mode) in enumerate(expected_items, start=1):
                note_msg = (
                    f"Ambiguous expected result in XMind: '{exp_text}'."
                    if mode == AutomationMode.NEEDS_CLARIFICATION
                    else None
                )
                acs.append(
                    AcceptanceCriterion(
                        id=f"{case_id}-AC-{ac_idx}",
                        description=exp_text,
                        expected=exp_text,
                        automation_mode=mode,
                        clarification_note=note_msg,
                        required_evidence=[EvidenceType.LOG],
                    )
                )

        return TestCase(
            id=case_id,
            title=title,
            module=module_name,
            priority=priority,
            preconditions=preconditions,
            steps=steps,
            tags=tags,
            source_ref=source_ref,
            acceptance_criteria=acs,
        )

    @staticmethod
    def _classify_expected(text: str) -> tuple[str, AutomationMode]:
        is_manual, clean = _strip_prefix(text, MANUAL_PREFIXES)
        if is_manual:
            return clean or text, AutomationMode.MANUAL
        if _looks_ambiguous(text):
            return text, AutomationMode.NEEDS_CLARIFICATION
        return text, AutomationMode.AUTOMATED
