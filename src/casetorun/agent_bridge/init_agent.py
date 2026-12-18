"""Generates native Skill / instruction packs for Claude Code, Codex, and generic coding agents."""

from __future__ import annotations

import json
from pathlib import Path

from casetorun.core.models import BindingManifest, SuiteReport, TestSuiteIR

_AGENT_GUIDE_CONTENT = """# CaseToRun Agent Workflow Guide (BYO-Agent)

You are collaborating with **CaseToRun**, a deterministic, evidence-first test automation framework.
Follow these strict rules when reviewing test cases, decomposing acceptance criteria (ACs), generating Maestro scripts, or analyzing failures.

## Non-Negotiable Anti-Hallucination Rules

1. **Oracle Isolation**: Expected outcomes and assertions MUST come strictly from the human-authored test case or requirement spec. NEVER derive or relax expected behavior from current application implementation code.
2. **Locator Read-Only Access**: You MAY read UI source files (e.g. React Native `testID`, `accessibilityLabel`) or inspect the live device view hierarchy to write stable locators.
3. **Never Fake PASS**: Never mark a test case or AC as passing without executing `casetorun run` and verifying real evidence artifacts.
4. **Preserve Ambiguity**: If a test case has missing or conflicting expected results, set `automation_mode: "needs_clarification"` and record `clarification_note`. Do NOT guess.
5. **Respect Draft/Approval Separation**: Newly generated scripts MUST be bound with `approval_status: "draft"` until a human reviewer approves them.
6. **Production Guardrail**: Never set `target_env` to `prod` or `production`.

## Standard Agent Loop (Zero Extra API Cost)

1. Import raw cases into IR:
   ```bash
   casetorun import <cases.xmind|cases.json> --out .casetorun/cases.json
   ```
2. Export JSON Schemas for validation:
   ```bash
   casetorun schema --out .casetorun/schemas
   ```
3. Review `.casetorun/cases.json`:
   - Split multi-assertion cases into atomic `acceptance_criteria` entries.
   - Flag ambiguous items with `automation_mode: "needs_clarification"`.
   - Flag non-automatable items with `automation_mode: "manual"`.
4. Author Maestro YAML flows under `.casetorun/flows/` and register bindings in `.casetorun/bindings.json` (each flow MUST contain explicit assertions such as `assertVisible` / `assertNotVisible`).
5. Run static PolicyGate checks:
   ```bash
   casetorun check --cases .casetorun/cases.json --bindings .casetorun/bindings.json
   ```
6. Run deterministic execution (no AI involved at runtime):
   ```bash
   casetorun run --cases .casetorun/cases.json --bindings .casetorun/bindings.json --adapter maestro
   ```
7. Inspect `.casetorun/runs/<run_id>/report.json` and `report.html` to triage failures.
"""

_CLAUDE_SKILL_FRONTMATTER = """---
name: casetorun
description: Run CaseToRun evidence-first test case analysis, Maestro script authoring, policy checks, and deterministic execution.
---

"""


def export_schemas(output_dir: Path) -> list[Path]:
    """Export Pydantic v2 JSON Schemas so external AI agents validate all generated files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = {
        "test_suite_ir.schema.json": TestSuiteIR.model_json_schema(),
        "binding_manifest.schema.json": BindingManifest.model_json_schema(),
        "suite_report.schema.json": SuiteReport.model_json_schema(),
    }
    written: list[Path] = []
    for filename, schema in targets.items():
        path = output_dir / filename
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False), encoding="utf-8")
        written.append(path)
    return written


def scaffold_agent_kits(project_root: Path, target: str = "all") -> list[Path]:
    """Install agent skill / instruction files for Claude Code, Codex, or both."""
    normalized = target.strip().lower()
    if normalized not in {"claude", "codex", "generic", "all"}:
        raise ValueError(f"Unknown target '{target}'. Choose from: claude, codex, generic, all.")

    written: list[Path] = []

    if normalized in {"claude", "all"}:
        claude_skill = project_root / ".claude" / "skills" / "casetorun" / "SKILL.md"
        claude_skill.parent.mkdir(parents=True, exist_ok=True)
        claude_skill.write_text(_CLAUDE_SKILL_FRONTMATTER + _AGENT_GUIDE_CONTENT, encoding="utf-8")
        written.append(claude_skill)

    if normalized in {"codex", "generic", "all"}:
        agents_md = project_root / "AGENTS.casetorun.md"
        agents_md.write_text(_AGENT_GUIDE_CONTENT, encoding="utf-8")
        written.append(agents_md)

    return written
