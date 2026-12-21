"""High-risk unit tests for JSON and XMind parsers."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from casetorun.core.models import AutomationMode
from casetorun.parsers import parse_case_file


def _build_xmind(path: Path, content: list[dict]) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.json", json.dumps(content, ensure_ascii=False))
    return path


def test_xmind_parser_extracts_modules_steps_manual_and_ambiguity(tmp_path: Path) -> None:
    xmind_content = [
        {
            "id": "sheet-1",
            "title": "Sheet 1",
            "rootTopic": {
                "id": "root",
                "title": "Demo Mobile Suite",
                "children": {
                    "attached": [
                        {
                            "id": "mod-1",
                            "title": "Checkout",
                            "children": {
                                "attached": [
                                    {
                                        "id": "c-1",
                                        "title": "Submit order",
                                        "markers": [{"markerId": "priority-0"}],
                                        "notes": {"plain": {"content": "User is logged in"}},
                                        "children": {
                                            "attached": [
                                                {
                                                    "id": "s-1",
                                                    "title": "Tap Pay button",
                                                    "children": {
                                                        "attached": [
                                                            {"id": "e-1", "title": "Order confirmation shown"},
                                                            {"id": "e-2", "title": "[MANUAL] Haptic feedback felt"},
                                                        ]
                                                    },
                                                }
                                            ]
                                        },
                                    },
                                    {
                                        "id": "c-2",
                                        "title": "Refund policy edge case",
                                        "children": {
                                            "attached": [
                                                {
                                                    "id": "s-2",
                                                    "title": "Request refund after 30 days",
                                                    "children": {
                                                        "attached": [
                                                            {"id": "e-3", "title": "Expected: TBD"},
                                                        ]
                                                    },
                                                }
                                            ]
                                        },
                                    },
                                ]
                            },
                        }
                    ]
                },
            },
        }
    ]
    xmind_path = _build_xmind(tmp_path / "cases.xmind", xmind_content)
    suite = parse_case_file(xmind_path)

    assert suite.suite_name == "Demo Mobile Suite"
    assert len(suite.cases) == 2

    c1 = suite.cases[0]
    assert c1.module == "Checkout"
    assert c1.priority == "P0"
    assert c1.preconditions == ["User is logged in"]
    assert len(c1.acceptance_criteria) == 2
    assert c1.acceptance_criteria[0].automation_mode == AutomationMode.AUTOMATED
    assert c1.acceptance_criteria[1].automation_mode == AutomationMode.MANUAL

    c2 = suite.cases[1]
    assert c2.acceptance_criteria[0].automation_mode == AutomationMode.NEEDS_CLARIFICATION


def test_raw_json_missing_expected_flags_needs_clarification(tmp_path: Path) -> None:
    raw = [{"id": "TC-99", "title": "Incomplete case", "steps": ["Open settings"]}]
    src = tmp_path / "raw.json"
    src.write_text(json.dumps(raw), encoding="utf-8")

    suite = parse_case_file(src)
    assert len(suite.cases) == 1
    assert suite.cases[0].acceptance_criteria[0].automation_mode == AutomationMode.NEEDS_CLARIFICATION


def test_exported_xmind_json_4_level_chain_splits_multiline_acs(tmp_path: Path) -> None:
    exported = {
        "title": "Sample Feature Suite",
        "sheets": [
            {
                "title": "Sample Feature Suite",
                "rootTopic": {
                    "title": "Sample Feature Suite",
                    "children": [
                        {
                            "title": "Widget entry visibility",
                            "children": [
                                {
                                    "title": "1. User is logged in\n2. Profile is complete",
                                    "children": [
                                        {
                                            "title": "1. Open Home screen\n2. Scroll to tools grid",
                                            "children": [
                                                {
                                                    "title": "1. Widget entry is visible\n2. Entry appears after Settings"
                                                }
                                            ],
                                        }
                                    ],
                                }
                            ],
                        },
                        {
                            "title": "Multi-branch case",
                            "children": [
                                {
                                    "title": "1. Branch A precondition",
                                    "children": [
                                        {
                                            "title": "1. Do step A",
                                            "children": [{"title": "1. Result A"}],
                                        }
                                    ],
                                },
                                {
                                    "title": "1. Branch B precondition",
                                    "children": [
                                        {
                                            "title": "1. Do step B",
                                            "children": [{"title": "1. Result B"}],
                                        }
                                    ],
                                },
                            ],
                        },
                    ],
                },
            }
        ],
    }
    src = tmp_path / "exported_xmind.json"
    src.write_text(json.dumps(exported, ensure_ascii=False), encoding="utf-8")

    suite = parse_case_file(src)
    assert suite.suite_name == "Sample Feature Suite"
    assert len(suite.cases) == 3

    c1 = suite.cases[0]
    assert c1.title == "Widget entry visibility"
    assert c1.preconditions == ["User is logged in", "Profile is complete"]
    assert c1.steps == ["Open Home screen", "Scroll to tools grid"]
    assert [ac.expected for ac in c1.acceptance_criteria] == [
        "Widget entry is visible",
        "Entry appears after Settings",
    ]

    assert suite.cases[1].title == "Multi-branch case (场景 1)"
    assert suite.cases[2].title == "Multi-branch case (场景 2)"

