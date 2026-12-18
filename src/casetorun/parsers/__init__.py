"""Test case parsers for JSON and XMind inputs."""

from __future__ import annotations

from pathlib import Path

from casetorun.core.models import TestSuiteIR
from casetorun.parsers.json_parser import JsonCaseParser
from casetorun.parsers.xmind_parser import XMindCaseParser


def parse_case_file(path: Path) -> TestSuiteIR:
    """Dispatch to the appropriate parser based on file suffix."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        return JsonCaseParser().parse(path)
    if suffix == ".xmind":
        return XMindCaseParser().parse(path)
    raise ValueError(f"Unsupported test case file format '{suffix}'. Supported: .json, .xmind")


__all__ = ["JsonCaseParser", "XMindCaseParser", "parse_case_file"]
