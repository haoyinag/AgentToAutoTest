"""High-risk unit tests for VerdictEngine, PolicyGate, and secret redaction."""

from __future__ import annotations

from pathlib import Path

from casetorun.core.models import (
    AcceptanceCriterion,
    ApprovalStatus,
    AutomationMode,
    BindingManifest,
    EvidenceItem,
    EvidenceType,
    ExecutionAttempt,
    PolicySeverity,
    ScriptBinding,
    TestCase,
    TestStatus,
    TestSuiteIR,
)
from casetorun.core.policy import PolicyGate, compute_file_sha256
from casetorun.core.verdict import VerdictEngine
from casetorun.evidence.redact import redact_secrets


def _make_case(acs: list[AcceptanceCriterion]) -> TestCase:
    return TestCase(id="TC-1", title="Sample Case", acceptance_criteria=acs)


def test_verdict_rejects_pass_when_required_evidence_missing(tmp_path: Path) -> None:
    ac = AcceptanceCriterion(
        id="TC-1-AC-1",
        description="Must have log and screenshot",
        required_evidence=[EvidenceType.LOG, EvidenceType.SCREENSHOT],
    )
    case = _make_case([ac])
    attempt = ExecutionAttempt(
        attempt_number=1,
        adapter="fake",
        raw_status=TestStatus.PASS,
        evidence=[],
    )
    verdict = VerdictEngine().evaluate_ac(case, ac, [attempt], run_dir=tmp_path)
    assert verdict.status == TestStatus.ERROR
    assert "MISSING_REQUIRED_EVIDENCE" in verdict.reason


def test_verdict_flaky_preserves_first_failure_and_sets_flag(tmp_path: Path) -> None:
    log_file = tmp_path / "run.log"
    log_file.write_text("ok", encoding="utf-8")
    ac = AcceptanceCriterion(
        id="TC-1-AC-1",
        description="Flaky AC",
        required_evidence=[EvidenceType.LOG],
    )
    case = _make_case([ac])
    attempts = [
        ExecutionAttempt(attempt_number=1, adapter="fake", raw_status=TestStatus.FAIL, summary="fail 1"),
        ExecutionAttempt(
            attempt_number=2,
            adapter="fake",
            raw_status=TestStatus.PASS,
            summary="pass 2",
            evidence=[EvidenceItem(type=EvidenceType.LOG, path=str(log_file))],
        ),
    ]
    verdict = VerdictEngine().evaluate_ac(case, ac, attempts, run_dir=tmp_path)
    assert verdict.status == TestStatus.PASS
    assert verdict.flaky is True
    assert len(verdict.attempts) == 2
    assert verdict.attempts[0].raw_status == TestStatus.FAIL


def test_case_aggregation_partial_never_upgrades_to_pass(tmp_path: Path) -> None:
    log_file = tmp_path / "run.log"
    log_file.write_text("ok", encoding="utf-8")
    ac1 = AcceptanceCriterion(id="TC-1-AC-1", description="Auto", required_evidence=[EvidenceType.LOG])
    ac2 = AcceptanceCriterion(
        id="TC-1-AC-2", description="Manual", automation_mode=AutomationMode.MANUAL
    )
    case = _make_case([ac1, ac2])
    engine = VerdictEngine()
    v1 = engine.evaluate_ac(
        case,
        ac1,
        [
            ExecutionAttempt(
                attempt_number=1,
                adapter="fake",
                raw_status=TestStatus.PASS,
                evidence=[EvidenceItem(type=EvidenceType.LOG, path=str(log_file))],
            )
        ],
        run_dir=tmp_path,
    )
    v2 = engine.evaluate_ac(case, ac2, [], run_dir=tmp_path)
    case_verdict = engine.aggregate_case(case, [v1, v2])
    assert case_verdict.status == TestStatus.PARTIAL


def test_policy_gate_blocks_prod_and_detects_script_tampering(tmp_path: Path) -> None:
    flow = tmp_path / "flow.yaml"
    flow.write_text("appId: com.demo\n---\n- launchApp\n", encoding="utf-8")
    original_hash = compute_file_sha256(flow)
    # Tamper with script after approval
    flow.write_text("appId: com.demo\n---\n- launchApp\n- tapOn: Next\n", encoding="utf-8")

    ac = AcceptanceCriterion(id="TC-1-AC-1", description="Check")
    suite = TestSuiteIR(cases=[_make_case([ac])])
    manifest = BindingManifest(
        bindings=[
            ScriptBinding(
                ac_id="TC-1-AC-1",
                case_id="TC-1",
                adapter="maestro",
                script_path="flow.yaml",
                approval_status=ApprovalStatus.APPROVED,
                script_sha256=original_hash,
                target_env="production",
            )
        ]
    )

    issues = PolicyGate().validate(suite, manifest, base_dir=tmp_path)
    codes = {i.code for i in issues}
    assert "PRODUCTION_ENV_BLOCKED" in codes
    assert "SCRIPT_HASH_MISMATCH" in codes
    assert "MISSING_ASSERTION" in codes
    assert any(i.severity == PolicySeverity.ERROR for i in issues)


def test_secret_redaction() -> None:
    raw = "Authorization: Bearer eyJhbGciOi.secret.token\napi_key=my_secret_123\npassword: p@ssword!"
    redacted = redact_secrets(raw)
    assert "eyJhbGciOi" not in redacted
    assert "my_secret_123" not in redacted
    assert "p@ssword!" not in redacted
    assert "[REDACTED]" in redacted
