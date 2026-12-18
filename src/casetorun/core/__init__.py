"""Core domain models, verdict aggregation, policy gate, and metrics."""

from casetorun.core.metrics import SuiteMetrics, compute_suite_metrics
from casetorun.core.models import (
    AcceptanceCriterion,
    ACVerdict,
    ApprovalStatus,
    AutomationMode,
    BindingManifest,
    CaseVerdict,
    EvidenceItem,
    EvidenceType,
    ExecutionAttempt,
    PolicyIssue,
    PolicySeverity,
    PreflightCheck,
    PreflightResult,
    RunEnvironment,
    ScriptBinding,
    SuiteReport,
    TestCase,
    TestStatus,
    TestSuiteIR,
)
from casetorun.core.policy import PolicyGate, compute_file_sha256
from casetorun.core.verdict import VerdictEngine

__all__ = [
    "ACVerdict",
    "AcceptanceCriterion",
    "ApprovalStatus",
    "AutomationMode",
    "BindingManifest",
    "CaseVerdict",
    "EvidenceItem",
    "EvidenceType",
    "ExecutionAttempt",
    "PolicyGate",
    "PolicyIssue",
    "PolicySeverity",
    "PreflightCheck",
    "PreflightResult",
    "RunEnvironment",
    "ScriptBinding",
    "SuiteMetrics",
    "SuiteReport",
    "TestCase",
    "TestStatus",
    "TestSuiteIR",
    "VerdictEngine",
    "compute_file_sha256",
    "compute_suite_metrics",
]
