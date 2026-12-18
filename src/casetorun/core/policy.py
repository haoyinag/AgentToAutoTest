"""Static PolicyGate for pre-execution safety, assertion, and integrity checks."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from casetorun.core.models import (
    ApprovalStatus,
    AutomationMode,
    BindingManifest,
    PolicyIssue,
    PolicySeverity,
    ScriptBinding,
    TestSuiteIR,
)

PROD_ENV_BLOCKLIST = {"prod", "production", "live", "mainnet"}
MAESTRO_ASSERTION_KEYS = {
    "assertVisible",
    "assertNotVisible",
    "assertTrue",
    "assertFalse",
    "assertWithAI",
    "assertNoDefectsWithAI",
}


def compute_file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    hasher.update(path.read_bytes())
    return hasher.hexdigest()


class PolicyGate:
    """Performs deterministic pre-execution checks on IR and bound scripts."""

    def validate(
        self,
        suite: TestSuiteIR,
        manifest: BindingManifest,
        base_dir: Path | None = None,
        allow_prod: bool = False,
    ) -> list[PolicyIssue]:
        issues: list[PolicyIssue] = []
        root = base_dir or Path.cwd()

        ac_index: dict[str, tuple[str, AutomationMode]] = {}
        for case in suite.cases:
            if not case.acceptance_criteria:
                issues.append(
                    PolicyIssue(
                        code="EMPTY_ACCEPTANCE_CRITERIA",
                        severity=PolicySeverity.WARNING,
                        message=f"Case {case.id} has no acceptance criteria.",
                        case_id=case.id,
                    )
                )
            for ac in case.acceptance_criteria:
                ac_index[ac.id] = (case.id, ac.automation_mode)

        for binding in manifest.bindings:
            if binding.ac_id not in ac_index:
                issues.append(
                    PolicyIssue(
                        code="ORPHAN_BINDING",
                        severity=PolicySeverity.ERROR,
                        message=f"Binding references unknown ac_id '{binding.ac_id}'.",
                        case_id=binding.case_id,
                        ac_id=binding.ac_id,
                        script_path=binding.script_path,
                    )
                )

            if not allow_prod and binding.target_env.strip().lower() in PROD_ENV_BLOCKLIST:
                issues.append(
                    PolicyIssue(
                        code="PRODUCTION_ENV_BLOCKED",
                        severity=PolicySeverity.ERROR,
                        message=(
                            f"Binding for {binding.ac_id} targets restricted environment "
                            f"'{binding.target_env}'. Explicit authorization is required."
                        ),
                        case_id=binding.case_id,
                        ac_id=binding.ac_id,
                        script_path=binding.script_path,
                    )
                )

            script_file = self._resolve_script_path(binding.script_path, root)
            if not script_file.exists():
                issues.append(
                    PolicyIssue(
                        code="MISSING_SCRIPT_FILE",
                        severity=PolicySeverity.ERROR,
                        message=f"Bound script file does not exist: {binding.script_path}",
                        case_id=binding.case_id,
                        ac_id=binding.ac_id,
                        script_path=binding.script_path,
                    )
                )
                continue

            # Integrity check for locked/approved scripts
            if binding.script_sha256:
                actual_hash = compute_file_sha256(script_file)
                if actual_hash != binding.script_sha256:
                    issues.append(
                        PolicyIssue(
                            code="SCRIPT_HASH_MISMATCH",
                            severity=PolicySeverity.ERROR,
                            message=(
                                f"Script '{binding.script_path}' was modified after approval "
                                f"(expected {binding.script_sha256[:12]}..., got {actual_hash[:12]}...)."
                            ),
                            case_id=binding.case_id,
                            ac_id=binding.ac_id,
                            script_path=binding.script_path,
                        )
                    )
            elif binding.approval_status == ApprovalStatus.DRAFT:
                issues.append(
                    PolicyIssue(
                        code="UNAPPROVED_DRAFT_SCRIPT",
                        severity=PolicySeverity.WARNING,
                        message=f"Script '{binding.script_path}' is still in 'draft' approval status.",
                        case_id=binding.case_id,
                        ac_id=binding.ac_id,
                        script_path=binding.script_path,
                    )
                )

            if binding.adapter == "maestro":
                issues.extend(self._validate_maestro_flow(binding, script_file))

        return issues

    def _validate_maestro_flow(self, binding: ScriptBinding, script_file: Path) -> list[PolicyIssue]:
        issues: list[PolicyIssue] = []
        raw_text = script_file.read_text(encoding="utf-8")
        try:
            docs = list(yaml.safe_load_all(raw_text))
        except yaml.YAMLError as exc:
            issues.append(
                PolicyIssue(
                    code="MAESTRO_YAML_SYNTAX_ERROR",
                    severity=PolicySeverity.ERROR,
                    message=f"Invalid Maestro YAML syntax: {exc}",
                    case_id=binding.case_id,
                    ac_id=binding.ac_id,
                    script_path=binding.script_path,
                )
            )
            return issues

        commands: list[Any] = []
        for doc in docs:
            if isinstance(doc, list):
                commands.extend(doc)

        if not commands:
            issues.append(
                PolicyIssue(
                    code="MAESTRO_EMPTY_FLOW",
                    severity=PolicySeverity.ERROR,
                    message="Maestro flow contains no executable commands.",
                    case_id=binding.case_id,
                    ac_id=binding.ac_id,
                    script_path=binding.script_path,
                )
            )
            return issues

        has_assertion = False
        for cmd in commands:
            if isinstance(cmd, dict) and any(k in MAESTRO_ASSERTION_KEYS for k in cmd):
                has_assertion = True
                break

        if not has_assertion:
            issues.append(
                PolicyIssue(
                    code="MISSING_ASSERTION",
                    severity=PolicySeverity.WARNING,
                    message=(
                        "Maestro flow contains no explicit assertion command "
                        "(e.g. assertVisible / assertNotVisible / assertTrue)."
                    ),
                    case_id=binding.case_id,
                    ac_id=binding.ac_id,
                    script_path=binding.script_path,
                )
            )

        return issues

    @staticmethod
    def _resolve_script_path(script_path: str, base_dir: Path) -> Path:
        p = Path(script_path)
        return p if p.is_absolute() else (base_dir / p)
