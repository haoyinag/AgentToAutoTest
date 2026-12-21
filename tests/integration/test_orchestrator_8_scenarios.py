"""Integration test verifying all 8 MVP trust scenarios end-to-end without an Android device."""

from __future__ import annotations

from pathlib import Path

from casetorun.adapters.fake import FakeAdapter
from casetorun.core.models import BindingManifest, TestStatus
from casetorun.evidence.store import EvidenceStore
from casetorun.orchestrator import Orchestrator
from casetorun.parsers import parse_case_file
from casetorun.reporters import HtmlReporter

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = REPO_ROOT / "examples" / "sample-cases"


def test_eight_trust_scenarios_end_to_end(tmp_path: Path) -> None:
    suite = parse_case_file(SAMPLE_DIR / "sample_cases.json")
    manifest = BindingManifest.model_validate_json(
        (SAMPLE_DIR / "sample_bindings.json").read_text(encoding="utf-8")
    )

    store = EvidenceStore(tmp_path / "runs")
    orch = Orchestrator(adapter=FakeAdapter(preflight_ok=True), evidence_store=store)
    report, run_dir = orch.run_suite(
        suite=suite,
        manifest=manifest,
        base_dir=SAMPLE_DIR,
        max_retries=1,
    )
    html_path = HtmlReporter().render(report, run_dir)

    by_id = {cv.case_id: cv for cv in report.case_verdicts}
    assert by_id["TC-001"].status == TestStatus.PASS
    assert by_id["TC-002"].status == TestStatus.FAIL
    assert by_id["TC-003"].status == TestStatus.BLOCKED
    assert by_id["TC-004"].status == TestStatus.ERROR
    assert by_id["TC-005"].status == TestStatus.PARTIAL
    assert by_id["TC-006"].status == TestStatus.NEEDS_CLARIFICATION

    # TC-007 fails on attempt 1 and passes on attempt 2 -> PASS + flaky=True, both attempts preserved
    assert by_id["TC-007"].status == TestStatus.PASS
    assert by_id["TC-007"].flaky is True
    assert len(by_id["TC-007"].ac_verdicts[0].attempts) == 2
    assert by_id["TC-007"].ac_verdicts[0].attempts[0].raw_status == TestStatus.FAIL

    # TC-008 claimed PASS without required evidence -> downgraded to ERROR
    assert by_id["TC-008"].status == TestStatus.ERROR

    # Report artifacts exist and HTML is self-contained
    assert (run_dir / "report.json").exists()
    assert html_path.exists()
    html_text = html_path.read_text(encoding="utf-8")
    assert "TC-001" in html_text
    assert "FLAKY" in html_text
    assert "data:image/png;base64," in html_text
    assert "CaseToRun 测试执行报告" in html_text
    assert "setLang(" in html_text


def test_preflight_failure_blocks_all_automated_cases(tmp_path: Path) -> None:
    suite = parse_case_file(SAMPLE_DIR / "sample_cases.json")
    manifest = BindingManifest.model_validate_json(
        (SAMPLE_DIR / "sample_bindings.json").read_text(encoding="utf-8")
    )

    store = EvidenceStore(tmp_path / "runs")
    orch = Orchestrator(adapter=FakeAdapter(preflight_ok=False), evidence_store=store)
    report, _ = orch.run_suite(suite=suite, manifest=manifest, base_dir=SAMPLE_DIR)

    assert report.preflight.passed is False
    by_id = {cv.case_id: cv for cv in report.case_verdicts}
    assert by_id["TC-001"].status == TestStatus.BLOCKED
    assert by_id["TC-006"].status == TestStatus.NEEDS_CLARIFICATION
