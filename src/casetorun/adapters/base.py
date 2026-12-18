"""Minimal Adapter Service Provider Interface (SPI)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from casetorun.core.models import (
    AcceptanceCriterion,
    ExecutionAttempt,
    PreflightResult,
    ScriptBinding,
)
from casetorun.evidence.store import EvidenceStore


class TestAdapter(ABC):
    """Minimal contract every execution adapter must implement."""

    name: str = "base"

    @abstractmethod
    def preflight(self) -> PreflightResult:
        """Verify local tooling, device connectivity, and runtime readiness."""

    def device_info(self) -> dict[str, Any]:
        """Optional environment/device metadata for the run report."""
        return {}

    @abstractmethod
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
        """Execute a bound script once and return raw status + collected evidence."""
