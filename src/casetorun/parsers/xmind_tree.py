"""Shared tree-to-TestSuiteIR parser for both native .xmind content.json and exported XMind JSON."""

from __future__ import annotations

import re
from typing import Any

from casetorun.core.models import (
    AcceptanceCriterion,
    AutomationMode,
    EvidenceType,
    TestCase,
    TestSuiteIR,
)

AMBIGUITY_MARKERS = ("tbd", "todo", "待确认", "待定", "不明确", "???")
PRECONDITION_PREFIXES = ("precondition:", "preconditions:", "前置:", "前置条件:", "前提:")
EXPECTED_PREFIXES = ("expected:", "expect:", "预期:", "预期结果:", "验收:")
MANUAL_PREFIXES = ("[manual]", "manual:", "[人工]", "人工:")

_LIST_PREFIX_RE = re.compile(r"^\s*(?:\d+[.、)）]|[-*•])\s*")


def looks_ambiguous(text: str) -> bool:
    lowered = text.strip().lower()
    return not lowered or any(marker in lowered for marker in AMBIGUITY_MARKERS)


def split_multiline_items(text: str) -> list[str]:
    """Split multiline numbered or bulleted text into clean atomic items."""
    items: list[str] = []
    for raw_line in text.splitlines():
        cleaned = _LIST_PREFIX_RE.sub("", raw_line.strip()).strip()
        if cleaned:
            items.append(cleaned)
    return items


def get_children(topic: dict[str, Any]) -> list[dict[str, Any]]:
    """Return child topics for both native XMind ({attached: [...]}) and exported JSON ([...])."""
    children = topic.get("children")
    if isinstance(children, list):
        return [c for c in children if isinstance(c, dict)]
    if isinstance(children, dict):
        attached = children.get("attached")
        if isinstance(attached, list):
            return [c for c in attached if isinstance(c, dict)]
    return []


def _extract_note(topic: dict[str, Any]) -> str:
    notes = topic.get("notes")
    if isinstance(notes, str):
        return notes.strip()
    if isinstance(notes, dict):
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


def _classify_expected(text: str) -> tuple[str, AutomationMode]:
    is_manual, clean = _strip_prefix(text, MANUAL_PREFIXES)
    if is_manual:
        return clean or text, AutomationMode.MANUAL
    if looks_ambiguous(text):
        return text, AutomationMode.NEEDS_CLARIFICATION
    return text, AutomationMode.AUTOMATED


def _max_depth(node: dict[str, Any]) -> int:
    kids = get_children(node)
    if not kids:
        return 0
    return 1 + max(_max_depth(k) for k in kids)


def _is_chain_case_node(node: dict[str, Any]) -> bool:
    """Detect the standard QA chain: Case -> Preconditions -> Steps -> Expected (depth == 3).

    Distinguishes `Case -> Precondition -> Steps -> Expected` from `Module -> Case -> Step -> Expected`:
    - Child nodes must not carry case-level metadata (markers, notes, labels) or explicit prefixes.
    - Each branch must form a single-path chain (1 step-block -> 1 expected-block leaf), which is the
      signature of multiline-block XMind cases (`1. ...\\n2. ...`).
    """
    pre_nodes = get_children(node)
    if not pre_nodes:
        return False
    for pre in pre_nodes:
        if pre.get("markers") or pre.get("notes") or pre.get("labels"):
            return False
        title = str(pre.get("title") or "").strip()
        is_pre, _ = _strip_prefix(title, PRECONDITION_PREFIXES)
        is_exp, _ = _strip_prefix(title, EXPECTED_PREFIXES)
        if is_pre or is_exp:
            return False
        step_nodes = get_children(pre)
        if len(step_nodes) != 1:
            return False
        exp_nodes = get_children(step_nodes[0])
        if len(exp_nodes) != 1:
            return False
        if get_children(exp_nodes[0]):
            return False
    return True


def parse_xmind_sheets(
    sheets: list[dict[str, Any]],
    suite_name_fallback: str,
    source_file: str,
    source_name: str,
) -> TestSuiteIR:
    """Parse one or more XMind sheets into standardized TestSuiteIR."""
    if not sheets:
        raise ValueError(f"'{source_name}' contains no sheets.")

    cases: list[TestCase] = []
    suite_name = suite_name_fallback
    counter = 0

    for sheet_idx, sheet in enumerate(sheets):
        root_topic = sheet.get("rootTopic")
        if not isinstance(root_topic, dict):
            continue
        root_title = str(root_topic.get("title") or sheet.get("title") or suite_name_fallback).strip()
        if sheet_idx == 0 and root_title:
            suite_name = root_title

        top_nodes = get_children(root_topic)
        for top_idx, top_node in enumerate(top_nodes, start=1):
            # Case A: Depth-1 node is directly a 4-level chain TestCase (Case -> Pre -> Step -> Expected)
            if _is_chain_case_node(top_node):
                extracted, counter = _parse_chain_case(
                    case_node=top_node,
                    module_name=root_title,
                    source_prefix=f"{source_name}#sheet{sheet_idx}/c{top_idx}",
                    counter=counter,
                )
                cases.extend(extracted)
                continue

            # Case B: Depth-1 node is a Module containing TestCase nodes at Depth-2
            module_name = str(top_node.get("title") or f"module-{top_idx}").strip()
            for case_idx, case_node in enumerate(get_children(top_node), start=1):
                if _is_chain_case_node(case_node):
                    extracted, counter = _parse_chain_case(
                        case_node=case_node,
                        module_name=module_name,
                        source_prefix=f"{source_name}#sheet{sheet_idx}/m{top_idx}/c{case_idx}",
                        counter=counter,
                    )
                    cases.extend(extracted)
                else:
                    counter += 1
                    cases.append(
                        _parse_tagged_case(
                            case_node=case_node,
                            case_id=f"TC-{counter:03d}",
                            module_name=module_name,
                            source_ref=f"{source_name}#sheet{sheet_idx}/m{top_idx}/c{case_idx}",
                        )
                    )

    return TestSuiteIR(
        suite_name=suite_name,
        source_file=source_file,
        cases=cases,
    )


def _parse_chain_case(
    case_node: dict[str, Any],
    module_name: str,
    source_prefix: str,
    counter: int,
) -> tuple[list[TestCase], int]:
    """Parse Case -> Preconditions -> Steps -> Expected leaf chain (handles multi-branch cases)."""
    base_title = str(case_node.get("title") or "Untitled Case").strip()
    priority = _extract_priority(case_node)
    labels = case_node.get("labels")
    tags = [str(lb).strip() for lb in labels if str(lb).strip()] if isinstance(labels, list) else []
    note = _extract_note(case_node)

    pre_nodes = get_children(case_node)
    results: list[TestCase] = []
    multi_branch = len(pre_nodes) > 1

    for b_idx, pre_node in enumerate(pre_nodes, start=1):
        counter += 1
        case_id = f"TC-{counter:03d}"
        title = f"{base_title} (场景 {b_idx})" if multi_branch else base_title

        preconditions = split_multiline_items(str(pre_node.get("title") or ""))
        if note:
            preconditions.insert(0, note)

        steps: list[str] = []
        expected_items: list[tuple[str, AutomationMode]] = []

        for step_node in get_children(pre_node):
            steps.extend(split_multiline_items(str(step_node.get("title") or "")))
            for exp_node in get_children(step_node):
                for line in split_multiline_items(str(exp_node.get("title") or "")):
                    _, clean_line = _strip_prefix(line, EXPECTED_PREFIXES)
                    expected_items.append(_classify_expected(clean_line))

        acs = _build_acs(case_id, title, expected_items)
        ref = f"{source_prefix}/b{b_idx}" if multi_branch else source_prefix
        results.append(
            TestCase(
                id=case_id,
                title=title,
                module=module_name,
                priority=priority,
                preconditions=preconditions,
                steps=steps,
                tags=tags,
                source_ref=ref,
                acceptance_criteria=acs,
            )
        )

    return results, counter


def _parse_tagged_case(
    case_node: dict[str, Any],
    case_id: str,
    module_name: str,
    source_ref: str,
) -> TestCase:
    """Parse flexible Case -> Step/Precondition/Expected -> Expected layout."""
    title = str(case_node.get("title") or case_id).strip()
    priority = _extract_priority(case_node)
    preconditions: list[str] = []
    steps: list[str] = []
    expected_items: list[tuple[str, AutomationMode]] = []

    note = _extract_note(case_node)
    if note:
        preconditions.extend(split_multiline_items(note))

    labels = case_node.get("labels")
    tags = [str(lb).strip() for lb in labels if str(lb).strip()] if isinstance(labels, list) else []

    for child in get_children(case_node):
        child_title = str(child.get("title") or "").strip()
        if not child_title:
            continue

        is_pre, pre_text = _strip_prefix(child_title, PRECONDITION_PREFIXES)
        if is_pre:
            preconditions.extend(split_multiline_items(pre_text))
            for sub in get_children(child):
                preconditions.extend(split_multiline_items(str(sub.get("title") or "")))
            continue

        is_exp, exp_text = _strip_prefix(child_title, EXPECTED_PREFIXES)
        if is_exp:
            for line in split_multiline_items(exp_text):
                expected_items.append(_classify_expected(line))
            for sub in get_children(child):
                for line in split_multiline_items(str(sub.get("title") or "")):
                    expected_items.append(_classify_expected(line))
            continue

        steps.extend(split_multiline_items(child_title))
        for leaf in get_children(child):
            for line in split_multiline_items(str(leaf.get("title") or "")):
                _, clean_leaf = _strip_prefix(line, EXPECTED_PREFIXES)
                expected_items.append(_classify_expected(clean_leaf))

    return TestCase(
        id=case_id,
        title=title,
        module=module_name,
        priority=priority,
        preconditions=preconditions,
        steps=steps,
        tags=tags,
        source_ref=source_ref,
        acceptance_criteria=_build_acs(case_id, title, expected_items),
    )


def _build_acs(
    case_id: str,
    title: str,
    expected_items: list[tuple[str, AutomationMode]],
) -> list[AcceptanceCriterion]:
    if not expected_items:
        return [
            AcceptanceCriterion(
                id=f"{case_id}-AC-1",
                description="Clarify missing expected outcome",
                expected="",
                automation_mode=AutomationMode.NEEDS_CLARIFICATION,
                clarification_note=f"Case '{title}' has no expected outcome nodes.",
                required_evidence=[EvidenceType.LOG],
            )
        ]

    acs: list[AcceptanceCriterion] = []
    for ac_idx, (exp_text, mode) in enumerate(expected_items, start=1):
        note_msg = (
            f"Ambiguous expected result: '{exp_text}'."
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
    return acs
