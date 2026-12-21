"""Zero-dependency parser for modern XMind (.xmind ZIP containing content.json)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from casetorun.core.models import TestSuiteIR
from casetorun.parsers.xmind_tree import parse_xmind_sheets


class XMindCaseParser:
    """Parses modern XMind files (content.json inside .xmind zip) into TestSuiteIR.

    Supports both:
    - 4-level chain layout: Root -> Case -> Preconditions -> Steps -> Expected
    - 5-level module layout: Root -> Module -> Case -> Preconditions/Steps -> Expected
    """

    def parse(self, path: Path) -> TestSuiteIR:
        if not zipfile.is_zipfile(path):
            raise ValueError(f"File '{path}' is not a valid .xmind ZIP archive.")

        with zipfile.ZipFile(path, "r") as zf:
            if "content.json" not in zf.namelist():
                raise ValueError(
                    f"'{path.name}' does not contain 'content.json'. "
                    "Legacy XMind 8 XML-only archives are not supported in v0.1."
                )
            sheets = json.loads(zf.read("content.json").decode("utf-8"))

        if not isinstance(sheets, list) or not sheets:
            raise ValueError(f"'{path.name}' has no sheets in content.json.")

        return parse_xmind_sheets(
            sheets=sheets,
            suite_name_fallback=path.stem,
            source_file=str(path),
            source_name=path.name,
        )
