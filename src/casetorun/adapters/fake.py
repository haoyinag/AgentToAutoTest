"""Deterministic offline FakeAdapter for framework self-testing and 8-scenario demos."""

from __future__ import annotations

import base64
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from casetorun.adapters.base import TestAdapter
from casetorun.core.models import (
    AcceptanceCriterion,
    EvidenceItem,
    EvidenceType,
    ExecutionAttempt,
    PreflightCheck,
    PreflightResult,
    ScriptBinding,
    TestStatus,
)
from casetorun.evidence.store import EvidenceStore

# Valid 1x1 transparent PNG bytes so screenshot evidence is real and viewable in HTML reports.
_SAMPLE_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class FakeAdapter(TestAdapter):
    """Simulates deterministic test outcomes from YAML directive files without a physical device.

    Supported directive fields in YAML:
      outcome: PASS | FAIL | ERROR | BLOCKED | FLAKY_PASS | MISSING_EVIDENCE
      summary: optional summary text
      actual: optional actual value
      expected: optional expected value
      emit_screenshot: true/false (default true unless outcome == MISSING_EVIDENCE)
      emit_log: true/false (default true unless outcome == MISSING_EVIDENCE)
    """

    name = "fake"

    def __init__(self, preflight_ok: bool = True) -> None:
        self._preflight_ok = preflight_ok

    def preflight(self) -> PreflightResult:
        return PreflightResult(
            adapter=self.name,
            passed=self._preflight_ok,
            checks=[
                PreflightCheck(
                    name="fake_runtime",
                    passed=self._preflight_ok,
                    message=(
                        "FakeAdapter ready (deterministic offline mode)."
                        if self._preflight_ok
                        else "Simulated preflight failure (device/environment unavailable)."
                    ),
                )
            ],
        )

    def device_info(self) -> dict[str, Any]:
        return {"platform": "fake-offline", "device": "virtual-test-harness"}

    def execute(
        self,
        binding: ScriptBinding,
        ac: AcceptanceCriterion,
        script_file: Path,
        run_dir: Path,
        attempt_dir: Path,
        attempt_number: int,
        evidence_store: EvidenceStore,
    ) -> ExecutionAttempt:
        started = datetime.now(UTC)
        t0 = time.monotonic()

        raw_text = script_file.read_text(encoding="utf-8")
        try:
            spec = yaml.safe_load(raw_text)
        except yaml.YAMLError as exc:
            finished = datetime.now(UTC)
            log_item = evidence_store.write_text_evidence(
                run_dir, attempt_dir, "fake.log", f"YAML parse error: {exc}\n", EvidenceType.LOG
            )
            return ExecutionAttempt(
                attempt_number=attempt_number,
                adapter=self.name,
                script_path=str(script_file),
                started_at=started,
                finished_at=finished,
                duration_ms=int((time.monotonic() - t0) * 1000),
                raw_status=TestStatus.ERROR,
                exit_code=2,
                summary="Script YAML syntax error.",
                error_message=str(exc),
                evidence=[log_item],
            )

        if not isinstance(spec, dict):
            spec = {"outcome": "ERROR", "summary": "Script file must be a YAML mapping."}

        outcome = str(spec.get("outcome", "PASS")).upper()
        summary = str(spec.get("summary") or f"Simulated outcome: {outcome}")
        actual = spec.get("actual")
        expected = spec.get("expected") or ac.expected or None

        emit_log = bool(spec.get("emit_log", outcome != "MISSING_EVIDENCE"))
        emit_screenshot = bool(spec.get("emit_screenshot", outcome != "MISSING_EVIDENCE"))

        if outcome == "FLAKY_PASS":
            raw_status = TestStatus.FAIL if attempt_number == 1 else TestStatus.PASS
            summary = (
                "Attempt 1 failed intermittently (simulated flake)."
                if attempt_number == 1
                else f"Attempt {attempt_number} passed on retry."
            )
            exit_code = 1 if attempt_number == 1 else 0
        elif outcome == "MISSING_EVIDENCE":
            raw_status = TestStatus.PASS
            exit_code = 0
            summary = "Adapter reported PASS without emitting required evidence."
        elif outcome in TestStatus._value2member_map_:
            raw_status = TestStatus(outcome)
            exit_code = 0 if raw_status == TestStatus.PASS else 1
        else:
            raw_status = TestStatus.ERROR
            exit_code = 2
            summary = f"Unknown FakeAdapter outcome directive: {outcome}"

        evidence: list[EvidenceItem] = []
        if emit_log:
            log_content = (
                f"[FakeAdapter] ac_id={ac.id} attempt={attempt_number} outcome={outcome}\n"
                f"summary={summary}\n"
                f"expected={expected}\n"
                f"actual={actual}\n"
            )
            evidence.append(
                evidence_store.write_text_evidence(
                    run_dir=run_dir,
                    attempt_dir=attempt_dir,
                    filename="execution.log",
                    content=log_content,
                    evidence_type=EvidenceType.LOG,
                    description="Simulated execution log",
                )
            )

        if emit_screenshot:
            png_path = attempt_dir / "screen.png"
            png_path.write_bytes(_SAMPLE_PNG_BYTES)
            evidence.append(
                evidence_store.register_file(
                    run_dir=run_dir,
                    file_path=png_path,
                    evidence_type=EvidenceType.SCREENSHOT,
                    description="Simulated device screenshot",
                )
            )

        finished = datetime.now(UTC)
        return ExecutionAttempt(
            attempt_number=attempt_number,
            adapter=self.name,
            script_path=str(script_file),
            started_at=started,
            finished_at=finished,
            duration_ms=max(1, int((time.monotonic() - t0) * 1000)),
            raw_status=raw_status,
            exit_code=exit_code,
            summary=summary,
            actual_value=str(actual) if actual is not None else None,
            expected_value=str(expected) if expected is not None else None,
            error_message=summary if raw_status in {TestStatus.FAIL, TestStatus.ERROR, TestStatus.BLOCKED} else None,
            evidence=evidence,
        )
