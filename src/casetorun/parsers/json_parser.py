"""JSON parser supporting both native TestSuiteIR and simplified raw case JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from casetorun.core.models import (
    AcceptanceCriterion,
    AutomationMode,
    EvidenceType,
    TestCase,
    TestSuiteIR,
)
from casetorun.parsers.xmind_tree import looks_ambiguous, parse_xmind_sheets


class JsonCaseParser:
    """Parses structured JSON test cases into standardized TestSuiteIR."""

    def parse(self, path: Path) -> TestSuiteIR:
        raw = json.loads(path.read_text(encoding="utf-8"))

        # Exported XMind tree JSON: {"title": "...", "sheets": [{"rootTopic": {...}}]}
        if isinstance(raw, dict) and isinstance(raw.get("sheets"), list):
            return parse_xmind_sheets(
                sheets=raw["sheets"],
                suite_name_fallback=str(raw.get("title") or path.stem),
                source_file=str(path),
                source_name=path.name,
            )

        # Native TestSuiteIR payload
        if isinstance(raw, dict) and "cases" in raw and isinstance(raw["cases"], list):
            if raw["cases"] and isinstance(raw["cases"][0], dict) and "acceptance_criteria" in raw["cases"][0]:
                suite = TestSuiteIR.model_validate(raw)
                if not suite.source_file:
                    suite.source_file = str(path)
                return suite
            raw_cases = raw["cases"]
            suite_name = str(raw.get("suite_name") or path.stem)
        elif isinstance(raw, list):
            raw_cases = raw
            suite_name = path.stem
        else:
            raise ValueError("JSON input must be a TestSuiteIR object or a list of test case objects.")

        cases: list[TestCase] = []
        for idx, item in enumerate(raw_cases, start=1):
            cases.append(self._normalize_raw_case(item, idx, path.name))

        return TestSuiteIR(
            suite_name=suite_name,
            source_file=str(path),
            cases=cases,
        )

    def _normalize_raw_case(self, item: dict[str, Any], index: int, source_name: str) -> TestCase:
        case_id = str(item.get("id") or f"TC-{index:03d}")
        title = str(item.get("title") or item.get("name") or f"Untitled Case {index}").strip()
        module = str(item.get("module") or "general").strip()
        priority = str(item.get("priority") or "P1").strip()

        preconditions = self._as_str_list(item.get("preconditions"))
        steps = self._as_str_list(item.get("steps"))
        test_data = item.get("test_data") if isinstance(item.get("test_data"), dict) else {}
        tags = self._as_str_list(item.get("tags"))

        expected_list = self._as_str_list(item.get("expected") or item.get("expected_results"))
        acs: list[AcceptanceCriterion] = []
        if not expected_list:
            acs.append(
                AcceptanceCriterion(
                    id=f"{case_id}-AC-1",
                    description="Verify expected outcome",
                    expected="",
                    automation_mode=AutomationMode.NEEDS_CLARIFICATION,
                    clarification_note="Missing expected result in source JSON test case.",
                    required_evidence=[EvidenceType.LOG],
                )
            )
        else:
            for ac_idx, exp in enumerate(expected_list, start=1):
                if looks_ambiguous(exp):
                    acs.append(
                        AcceptanceCriterion(
                            id=f"{case_id}-AC-{ac_idx}",
                            description=exp or "Clarify expected outcome",
                            expected=exp,
                            automation_mode=AutomationMode.NEEDS_CLARIFICATION,
                            clarification_note=f"Ambiguous expected result: '{exp}'.",
                            required_evidence=[EvidenceType.LOG],
                        )
                    )
                else:
                    acs.append(
                        AcceptanceCriterion(
                            id=f"{case_id}-AC-{ac_idx}",
                            description=exp,
                            expected=exp,
                            automation_mode=AutomationMode.AUTOMATED,
                            required_evidence=[EvidenceType.LOG],
                        )
                    )

        return TestCase(
            id=case_id,
            title=title,
            module=module,
            priority=priority,
            preconditions=preconditions,
            steps=steps,
            test_data=test_data,
            tags=tags,
            source_ref=f"{source_name}#{case_id}",
            acceptance_criteria=acs,
        )

    @staticmethod
    def _as_str_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            text = value.strip()
            return [text] if text else []
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return [str(value).strip()]
