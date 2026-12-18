"""Strongly-typed Pydantic v2 domain models for CaseToRun."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class TestStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL = "PARTIAL"
    BLOCKED = "BLOCKED"
    MANUAL = "MANUAL"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    ERROR = "ERROR"
    NOT_RUN = "NOT_RUN"


class AutomationMode(StrEnum):
    AUTOMATED = "automated"
    MANUAL = "manual"
    NEEDS_CLARIFICATION = "needs_clarification"


class ApprovalStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class EvidenceType(StrEnum):
    SCREENSHOT = "screenshot"
    VIDEO = "video"
    LOG = "log"
    RAW_OUTPUT = "raw_output"
    ASSERTION_DIFF = "assertion_diff"
    ENVIRONMENT = "environment"


class PolicySeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AcceptanceCriterion(BaseModel):
    """Single verifiable acceptance point belonging to a TestCase."""

    id: str = Field(..., description="Unique AC identifier, e.g. TC-001-AC-1")
    description: str = Field(..., min_length=1)
    expected: str = Field(default="", description="Expected outcome from requirement/test case")
    required: bool = Field(default=True, description="Whether this AC is required for Case PASS")
    automation_mode: AutomationMode = Field(default=AutomationMode.AUTOMATED)
    clarification_note: str | None = Field(
        default=None,
        description="Recorded ambiguity when automation_mode is needs_clarification",
    )
    required_evidence: list[EvidenceType] = Field(
        default_factory=lambda: [EvidenceType.LOG],
        description="Evidence types required before this AC can be judged PASS",
    )


class TestCase(BaseModel):
    """Standardized test case IR."""

    id: str = Field(..., description="Unique case ID, e.g. TC-001")
    title: str = Field(..., min_length=1)
    module: str = Field(default="general")
    priority: str = Field(default="P1")
    preconditions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    test_data: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    source_ref: str | None = Field(
        default=None, description="Traceability pointer to original XMind/JSON node"
    )
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)


class TestSuiteIR(BaseModel):
    """Standardized collection of test cases."""

    schema_version: str = Field(default="0.1")
    suite_name: str = Field(default="default-suite")
    source_file: str | None = Field(default=None)
    generated_at: datetime = Field(default_factory=utc_now)
    cases: list[TestCase] = Field(default_factory=list)


class ScriptBinding(BaseModel):
    """Maps an AcceptanceCriterion to an executable test script & adapter."""

    ac_id: str = Field(..., description="Target AcceptanceCriterion.id")
    case_id: str = Field(..., description="Parent TestCase.id")
    adapter: str = Field(..., description="Adapter name, e.g. maestro or fake")
    script_path: str = Field(..., description="Relative or absolute path to executable script")
    approval_status: ApprovalStatus = Field(default=ApprovalStatus.DRAFT)
    script_sha256: str | None = Field(
        default=None, description="Optional locked SHA-256 hash of approved script"
    )
    timeout_seconds: int = Field(default=120, ge=1)
    env_vars: dict[str, str] = Field(default_factory=dict)
    target_env: str = Field(
        default="test", description="Target environment label; 'prod'/'production' blocked by policy"
    )


class BindingManifest(BaseModel):
    """Collection of AC-to-script bindings."""

    schema_version: str = Field(default="0.1")
    bindings: list[ScriptBinding] = Field(default_factory=list)

    def get_binding(self, ac_id: str) -> ScriptBinding | None:
        for binding in self.bindings:
            if binding.ac_id == ac_id:
                return binding
        return None


class EvidenceItem(BaseModel):
    """Single immutable execution artifact."""

    type: EvidenceType
    path: str = Field(..., description="File path relative to run directory or absolute path")
    description: str = Field(default="")
    sha256: str | None = Field(default=None)
    size_bytes: int | None = Field(default=None)


class ExecutionAttempt(BaseModel):
    """Single concrete execution attempt of an AC (append-only; retries never overwrite)."""

    attempt_number: int = Field(..., ge=1)
    adapter: str
    script_path: str | None = Field(default=None)
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime = Field(default_factory=utc_now)
    duration_ms: int = Field(default=0, ge=0)
    raw_status: TestStatus
    exit_code: int | None = Field(default=None)
    summary: str = Field(default="")
    actual_value: str | None = Field(default=None)
    expected_value: str | None = Field(default=None)
    error_message: str | None = Field(default=None)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ACVerdict(BaseModel):
    """Final deterministic verdict for a single AcceptanceCriterion."""

    ac_id: str
    case_id: str
    description: str
    required: bool = True
    automation_mode: AutomationMode
    status: TestStatus
    flaky: bool = False
    reason: str = ""
    warnings: list[str] = Field(default_factory=list)
    attempts: list[ExecutionAttempt] = Field(default_factory=list)


class CaseVerdict(BaseModel):
    """Aggregated deterministic verdict for a single TestCase."""

    case_id: str
    title: str
    module: str
    priority: str
    source_ref: str | None = None
    status: TestStatus
    flaky: bool = False
    reason: str = ""
    duration_ms: int = 0
    ac_verdicts: list[ACVerdict] = Field(default_factory=list)


class PreflightCheck(BaseModel):
    name: str
    passed: bool
    message: str


class PreflightResult(BaseModel):
    adapter: str
    passed: bool
    checks: list[PreflightCheck] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=utc_now)


class PolicyIssue(BaseModel):
    code: str
    severity: PolicySeverity
    message: str
    case_id: str | None = None
    ac_id: str | None = None
    script_path: str | None = None


class RunEnvironment(BaseModel):
    os_name: str
    python_version: str
    adapter: str
    device_info: dict[str, Any] = Field(default_factory=dict)


class SuiteReport(BaseModel):
    """Top-level traceable test execution report."""

    schema_version: str = Field(default="0.1")
    run_id: str
    suite_name: str
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    environment: RunEnvironment
    preflight: PreflightResult
    policy_issues: list[PolicyIssue] = Field(default_factory=list)
    case_verdicts: list[CaseVerdict] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
