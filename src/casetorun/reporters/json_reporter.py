"""Machine-readable JSON reporter."""

from __future__ import annotations

from pathlib import Path

from casetorun.core.models import SuiteReport


class JsonReporter:
    """Writes a pretty-printed SuiteReport JSON file."""

    def render(self, report: SuiteReport, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return output_path
