"""Deterministic test workflow orchestrator."""

from __future__ import annotations

import platform
import time
from datetime import UTC, datetime
from pathlib import Path

from casetorun.adapters.base import TestAdapter
from casetorun.core.metrics import compute_suite_metrics
from casetorun.core.models import (
    AcceptanceCriterion,
    ACVerdict,
    AutomationMode,
    BindingManifest,
    CaseVerdict,
    ExecutionAttempt,
    PolicyIssue,
    PolicySeverity,
    RunEnvironment,
    SuiteReport,
    TestStatus,
    TestSuiteIR,
)
from casetorun.core.policy import PolicyGate
from casetorun.core.verdict import VerdictEngine
from casetorun.evidence.store import EvidenceStore


class Orchestrator:
    """Runs PolicyGate -> Preflight -> Adapter execution -> VerdictEngine -> Evidence persistence."""

    def __init__(
        self,
        adapter: TestAdapter,
        evidence_store: EvidenceStore,
        policy_gate: PolicyGate | None = None,
        verdict_engine: VerdictEngine | None = None,
    ) -> None:
        self.adapter = adapter
        self.evidence_store = evidence_store
        self.policy_gate = policy_gate or PolicyGate()
        self.verdict_engine = verdict_engine or VerdictEngine()

    def run_suite(
        self,
        suite: TestSuiteIR,
        manifest: BindingManifest,
        base_dir: Path,
        max_retries: int = 0,
        allow_prod: bool = False,
        run_id: str | None = None,
        prior_attempts_by_ac: dict[str, list[ExecutionAttempt]] | None = None,
        only_ac_ids: set[str] | None = None,
    ) -> tuple[SuiteReport, Path]:
        started_at = datetime.now(UTC)
        t0 = time.monotonic()

        rid, run_dir = self.evidence_store.create_run_dir(run_id=run_id)
        policy_issues = self.policy_gate.validate(
            suite=suite,
            manifest=manifest,
            base_dir=base_dir,
            allow_prod=allow_prod,
        )
        blocking_errors_by_ac = self._index_blocking_policy_errors(policy_issues)
        preflight = self.adapter.preflight()

        case_verdicts: list[CaseVerdict] = []
        prior_map = prior_attempts_by_ac or {}

        for case in suite.cases:
            ac_verdicts: list[ACVerdict] = []
            for ac in case.acceptance_criteria:
                binding = manifest.get_binding(ac.id)
                attempts = list(prior_map.get(ac.id, []))

                if ac.automation_mode in {AutomationMode.MANUAL, AutomationMode.NEEDS_CLARIFICATION}:
                    ac_verdicts.append(
                        self.verdict_engine.evaluate_ac(
                            case=case, ac=ac, attempts=attempts, binding=binding, run_dir=run_dir
                        )
                    )
                    continue

                if only_ac_ids is not None and ac.id not in only_ac_ids:
                    ac_verdicts.append(
                        self.verdict_engine.evaluate_ac(
                            case=case, ac=ac, attempts=attempts, binding=binding, run_dir=run_dir
                        )
                    )
                    continue

                if not preflight.passed:
                    failed_checks = "; ".join(c.message for c in preflight.checks if not c.passed)
                    attempts.append(
                        ExecutionAttempt(
                            attempt_number=len(attempts) + 1,
                            adapter=self.adapter.name,
                            script_path=binding.script_path if binding else None,
                            raw_status=TestStatus.BLOCKED,
                            summary=f"Preflight failed: {failed_checks}",
                            error_message=failed_checks,
                        )
                    )
                    ac_verdicts.append(
                        self.verdict_engine.evaluate_ac(
                            case=case, ac=ac, attempts=attempts, binding=binding, run_dir=run_dir
                        )
                    )
                    continue

                if ac.id in blocking_errors_by_ac:
                    issue = blocking_errors_by_ac[ac.id]
                    raw_status = (
                        TestStatus.BLOCKED
                        if issue.code == "PRODUCTION_ENV_BLOCKED"
                        else TestStatus.ERROR
                    )
                    attempts.append(
                        ExecutionAttempt(
                            attempt_number=len(attempts) + 1,
                            adapter=self.adapter.name,
                            script_path=binding.script_path if binding else None,
                            raw_status=raw_status,
                            summary=f"PolicyGate [{issue.code}]: {issue.message}",
                            error_message=issue.message,
                        )
                    )
                    ac_verdicts.append(
                        self.verdict_engine.evaluate_ac(
                            case=case, ac=ac, attempts=attempts, binding=binding, run_dir=run_dir
                        )
                    )
                    continue

                if binding is None:
                    # Automated AC without a script binding -> remains NOT_RUN
                    ac_verdicts.append(
                        self.verdict_engine.evaluate_ac(
                            case=case, ac=ac, attempts=attempts, binding=None, run_dir=run_dir
                        )
                    )
                    continue

                script_file = self._resolve_script(binding.script_path, base_dir)
                attempts = self._execute_with_retries(
                    binding_ac=ac,
                    binding=binding,
                    script_file=script_file,
                    run_dir=run_dir,
                    existing_attempts=attempts,
                    max_retries=max_retries,
                )
                ac_verdicts.append(
                    self.verdict_engine.evaluate_ac(
                        case=case, ac=ac, attempts=attempts, binding=binding, run_dir=run_dir
                    )
                )

            case_verdicts.append(self.verdict_engine.aggregate_case(case, ac_verdicts))

        finished_at = datetime.now(UTC)
        duration_ms = int((time.monotonic() - t0) * 1000)
        metrics = compute_suite_metrics(case_verdicts)

        report = SuiteReport(
            run_id=rid,
            suite_name=suite.suite_name,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=duration_ms,
            environment=RunEnvironment(
                os_name=f"{platform.system()} {platform.release()}",
                python_version=platform.python_version(),
                adapter=self.adapter.name,
                device_info=self.adapter.device_info(),
            ),
            preflight=preflight,
            policy_issues=policy_issues,
            case_verdicts=case_verdicts,
            metrics=metrics.model_dump(),
        )
        self.evidence_store.save_report_json(run_dir, report)
        return report, run_dir

    def _execute_with_retries(
        self,
        binding_ac: AcceptanceCriterion,
        binding,
        script_file: Path,
        run_dir: Path,
        existing_attempts: list[ExecutionAttempt],
        max_retries: int,
    ) -> list[ExecutionAttempt]:
        attempts = list(existing_attempts)
        total_new_runs = 1 + max(0, max_retries)
        for _ in range(total_new_runs):
            attempt_no = len(attempts) + 1
            attempt_dir = self.evidence_store.prepare_attempt_dir(run_dir, binding_ac.id, attempt_no)
            attempt = self.adapter.execute(
                binding=binding,
                ac=binding_ac,
                script_file=script_file,
                run_dir=run_dir,
                attempt_dir=attempt_dir,
                attempt_number=attempt_no,
                evidence_store=self.evidence_store,
            )
            attempts.append(attempt)
            if attempt.raw_status in {TestStatus.PASS, TestStatus.BLOCKED}:
                break
        return attempts

    @staticmethod
    def _index_blocking_policy_errors(issues: list[PolicyIssue]) -> dict[str, PolicyIssue]:
        blocked: dict[str, PolicyIssue] = {}
        for issue in issues:
            if issue.severity == PolicySeverity.ERROR and issue.ac_id and issue.ac_id not in blocked:
                blocked[issue.ac_id] = issue
        return blocked

    @staticmethod
    def _resolve_script(script_path: str, base_dir: Path) -> Path:
        p = Path(script_path)
        return p if p.is_absolute() else (base_dir / p)
