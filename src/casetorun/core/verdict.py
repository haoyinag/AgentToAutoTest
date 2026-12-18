"""Deterministic, anti-hallucination Verdict Engine."""

from __future__ import annotations

from pathlib import Path

from casetorun.core.models import (
    AcceptanceCriterion,
    ACVerdict,
    ApprovalStatus,
    AutomationMode,
    CaseVerdict,
    ExecutionAttempt,
    ScriptBinding,
    TestCase,
    TestStatus,
)


class VerdictEngine:
    """Evaluates AcceptanceCriteria and aggregates TestCase verdicts deterministically.

    Enforces core trust invariants:
    - Never marks PASS without required, existing, non-empty evidence files.
    - Never upgrades PARTIAL, BLOCKED, ERROR, MANUAL, or NEEDS_CLARIFICATION to PASS.
    - Preserves all retry attempts and sets `flaky=True` when an AC fails then passes.
    """

    def evaluate_ac(
        self,
        case: TestCase,
        ac: AcceptanceCriterion,
        attempts: list[ExecutionAttempt],
        binding: ScriptBinding | None = None,
        run_dir: Path | None = None,
    ) -> ACVerdict:
        warnings: list[str] = []

        if ac.automation_mode == AutomationMode.NEEDS_CLARIFICATION:
            return ACVerdict(
                ac_id=ac.id,
                case_id=case.id,
                description=ac.description,
                required=ac.required,
                automation_mode=ac.automation_mode,
                status=TestStatus.NEEDS_CLARIFICATION,
                flaky=False,
                reason=ac.clarification_note or "Requirement or expected outcome is ambiguous.",
                attempts=attempts,
            )

        if ac.automation_mode == AutomationMode.MANUAL and not attempts:
            return ACVerdict(
                ac_id=ac.id,
                case_id=case.id,
                description=ac.description,
                required=ac.required,
                automation_mode=ac.automation_mode,
                status=TestStatus.MANUAL,
                flaky=False,
                reason="Requires manual verification.",
                attempts=[],
            )

        if not attempts:
            return ACVerdict(
                ac_id=ac.id,
                case_id=case.id,
                description=ac.description,
                required=ac.required,
                automation_mode=ac.automation_mode,
                status=TestStatus.NOT_RUN,
                flaky=False,
                reason="No execution attempt recorded.",
                attempts=[],
            )

        if binding and binding.approval_status == ApprovalStatus.DRAFT:
            warnings.append("UNAPPROVED_SCRIPT: Executed script is still in 'draft' status.")

        latest = attempts[-1]
        status = latest.raw_status
        reason = latest.summary or latest.error_message or ""

        # Anti-hallucination evidence gate: PASS requires all required evidence types to exist.
        if status == TestStatus.PASS:
            missing = self._find_missing_evidence(ac, latest, run_dir=run_dir)
            if missing:
                status = TestStatus.ERROR
                missing_str = ", ".join(missing)
                reason = (
                    f"MISSING_REQUIRED_EVIDENCE: Raw result was PASS, but required evidence "
                    f"is missing or empty ({missing_str}). Downgraded to ERROR."
                )

        # Flaky detection: earlier attempt failed/errored, final effective status is PASS.
        had_prior_failure = any(
            a.raw_status in {TestStatus.FAIL, TestStatus.ERROR} for a in attempts[:-1]
        )
        flaky = had_prior_failure and status == TestStatus.PASS
        if flaky:
            warnings.append(
                f"FLAKY_RETRY_PASS: Passed on attempt {latest.attempt_number} after earlier failure."
            )

        return ACVerdict(
            ac_id=ac.id,
            case_id=case.id,
            description=ac.description,
            required=ac.required,
            automation_mode=ac.automation_mode,
            status=status,
            flaky=flaky,
            reason=reason,
            warnings=warnings,
            attempts=attempts,
        )

    def aggregate_case(self, case: TestCase, ac_verdicts: list[ACVerdict]) -> CaseVerdict:
        """Aggregate AC verdicts into a single CaseVerdict using strict precedence."""
        total_duration = sum(
            sum(a.duration_ms for a in acv.attempts) for acv in ac_verdicts
        )
        flaky = any(acv.flaky for acv in ac_verdicts)

        if not ac_verdicts:
            return CaseVerdict(
                case_id=case.id,
                title=case.title,
                module=case.module,
                priority=case.priority,
                source_ref=case.source_ref,
                status=TestStatus.NEEDS_CLARIFICATION,
                flaky=False,
                reason="TestCase has zero acceptance criteria defined.",
                duration_ms=0,
                ac_verdicts=[],
            )

        required_verdicts = [v for v in ac_verdicts if v.required]
        target = required_verdicts if required_verdicts else ac_verdicts
        statuses = {v.status for v in target}

        if TestStatus.FAIL in statuses:
            status = TestStatus.FAIL
            reason = "One or more required acceptance criteria failed."
        elif TestStatus.ERROR in statuses:
            status = TestStatus.ERROR
            reason = "One or more required acceptance criteria encountered script/tooling errors."
        elif TestStatus.BLOCKED in statuses:
            status = TestStatus.BLOCKED
            reason = "Execution blocked by environment or precondition failure."
        elif TestStatus.NEEDS_CLARIFICATION in statuses:
            status = TestStatus.NEEDS_CLARIFICATION
            reason = "One or more required acceptance criteria need requirement clarification."
        elif statuses == {TestStatus.PASS}:
            status = TestStatus.PASS
            reason = "All required acceptance criteria passed with verified evidence."
        elif TestStatus.PASS in statuses and statuses.issubset(
            {TestStatus.PASS, TestStatus.MANUAL, TestStatus.NOT_RUN}
        ):
            status = TestStatus.PARTIAL
            reason = "Some required acceptance criteria passed; others remain manual or not run."
        elif statuses == {TestStatus.MANUAL}:
            status = TestStatus.MANUAL
            reason = "All required acceptance criteria require manual verification."
        else:
            status = TestStatus.NOT_RUN
            reason = "Required acceptance criteria have not been executed."

        return CaseVerdict(
            case_id=case.id,
            title=case.title,
            module=case.module,
            priority=case.priority,
            source_ref=case.source_ref,
            status=status,
            flaky=flaky,
            reason=reason,
            duration_ms=total_duration,
            ac_verdicts=ac_verdicts,
        )

    @staticmethod
    def _find_missing_evidence(
        ac: AcceptanceCriterion,
        attempt: ExecutionAttempt,
        run_dir: Path | None = None,
    ) -> list[str]:
        present_valid: set[str] = set()
        for item in attempt.evidence:
            evidence_path = Path(item.path)
            if not evidence_path.is_absolute() and run_dir is not None:
                evidence_path = run_dir / evidence_path
            if evidence_path.exists() and evidence_path.is_file() and evidence_path.stat().st_size > 0:
                present_valid.add(item.type.value)

        return [req.value for req in ac.required_evidence if req.value not in present_valid]
