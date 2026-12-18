"""Coverage and quality metrics calculator.

Explicitly separates TestCase counts, AcceptanceCriterion counts, and ExecutionAttempt counts.
Never inflates actual execution coverage with potential automation capability.
"""

from __future__ import annotations

from pydantic import BaseModel

from casetorun.core.models import AutomationMode, CaseVerdict, TestStatus


class SuiteMetrics(BaseModel):
    total_cases: int
    total_acs: int
    automated_acs: int
    manual_acs: int
    clarification_acs: int
    executed_acs: int
    total_attempts: int

    cases_by_status: dict[str, int]
    acs_by_status: dict[str, int]

    automation_implementation_rate: float
    actual_ac_execution_coverage: float
    full_case_pass_rate: float
    executed_ac_pass_rate: float
    blocked_case_rate: float
    flaky_case_count: int
    flaky_ac_count: int
    flaky_rate: float
    manual_intervention_count: int
    total_duration_ms: int


def _ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


def compute_suite_metrics(case_verdicts: list[CaseVerdict]) -> SuiteMetrics:
    total_cases = len(case_verdicts)
    cases_by_status = {s.value: 0 for s in TestStatus}
    acs_by_status = {s.value: 0 for s in TestStatus}

    total_acs = 0
    automated_acs = 0
    manual_acs = 0
    clarification_acs = 0
    executed_acs = 0
    total_attempts = 0
    flaky_case_count = 0
    flaky_ac_count = 0
    total_duration_ms = 0

    for cv in case_verdicts:
        cases_by_status[cv.status.value] += 1
        total_duration_ms += cv.duration_ms
        if cv.flaky:
            flaky_case_count += 1

        for acv in cv.ac_verdicts:
            total_acs += 1
            acs_by_status[acv.status.value] += 1
            total_attempts += len(acv.attempts)

            if acv.automation_mode == AutomationMode.AUTOMATED:
                automated_acs += 1
            elif acv.automation_mode == AutomationMode.MANUAL:
                manual_acs += 1
            elif acv.automation_mode == AutomationMode.NEEDS_CLARIFICATION:
                clarification_acs += 1

            if acv.attempts:
                executed_acs += 1
            if acv.flaky:
                flaky_ac_count += 1

    passed_cases = cases_by_status[TestStatus.PASS.value]
    blocked_cases = cases_by_status[TestStatus.BLOCKED.value]
    passed_acs = acs_by_status[TestStatus.PASS.value]
    manual_interventions = (
        acs_by_status[TestStatus.MANUAL.value]
        + acs_by_status[TestStatus.NEEDS_CLARIFICATION.value]
    )

    return SuiteMetrics(
        total_cases=total_cases,
        total_acs=total_acs,
        automated_acs=automated_acs,
        manual_acs=manual_acs,
        clarification_acs=clarification_acs,
        executed_acs=executed_acs,
        total_attempts=total_attempts,
        cases_by_status=cases_by_status,
        acs_by_status=acs_by_status,
        automation_implementation_rate=_ratio(automated_acs, total_acs),
        actual_ac_execution_coverage=_ratio(executed_acs, total_acs),
        full_case_pass_rate=_ratio(passed_cases, total_cases),
        executed_ac_pass_rate=_ratio(passed_acs, executed_acs),
        blocked_case_rate=_ratio(blocked_cases, total_cases),
        flaky_case_count=flaky_case_count,
        flaky_ac_count=flaky_ac_count,
        flaky_rate=_ratio(flaky_ac_count, executed_acs),
        manual_intervention_count=manual_interventions,
        total_duration_ms=total_duration_ms,
    )
