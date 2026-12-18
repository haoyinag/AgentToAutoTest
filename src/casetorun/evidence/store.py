"""Immutable per-run evidence storage."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import uuid

from casetorun.core.models import EvidenceItem, EvidenceType, SuiteReport
from casetorun.core.policy import compute_file_sha256
from casetorun.evidence.redact import redact_secrets


class EvidenceStore:
    """Manages `.casetorun/runs/<run_id>/` immutable evidence layout."""

    def __init__(self, runs_root: Path) -> None:
        self.runs_root = runs_root
        self.runs_root.mkdir(parents=True, exist_ok=True)

    def create_run_dir(self, run_id: str | None = None) -> tuple[str, Path]:
        rid = run_id or f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:6]}"
        run_dir = self.runs_root / rid
        (run_dir / "evidence").mkdir(parents=True, exist_ok=True)
        return rid, run_dir

    def get_run_dir(self, run_id: str) -> Path:
        return self.runs_root / run_id

    def prepare_attempt_dir(self, run_dir: Path, ac_id: str, attempt_number: int) -> Path:
        safe_ac = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in ac_id)
        attempt_dir = run_dir / "evidence" / safe_ac / f"attempt_{attempt_number}"
        attempt_dir.mkdir(parents=True, exist_ok=True)
        return attempt_dir

    def write_text_evidence(
        self,
        run_dir: Path,
        attempt_dir: Path,
        filename: str,
        content: str,
        evidence_type: EvidenceType = EvidenceType.LOG,
        description: str = "",
        redact: bool = True,
    ) -> EvidenceItem:
        target = attempt_dir / filename
        payload = redact_secrets(content) if redact else content
        target.write_text(payload, encoding="utf-8")
        return self.register_file(run_dir, target, evidence_type, description)

    def register_file(
        self,
        run_dir: Path,
        file_path: Path,
        evidence_type: EvidenceType,
        description: str = "",
    ) -> EvidenceItem:
        try:
            rel_path = file_path.relative_to(run_dir).as_posix()
        except ValueError:
            rel_path = str(file_path)
        size = file_path.stat().st_size if file_path.exists() else 0
        sha = compute_file_sha256(file_path) if file_path.exists() else None
        return EvidenceItem(
            type=evidence_type,
            path=rel_path,
            description=description,
            sha256=sha,
            size_bytes=size,
        )

    def save_report_json(self, run_dir: Path, report: SuiteReport) -> Path:
        out = run_dir / "report.json"
        out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return out

    def load_report_json(self, run_dir: Path) -> SuiteReport:
        src = run_dir / "report.json"
        return SuiteReport.model_validate_json(src.read_text(encoding="utf-8"))
