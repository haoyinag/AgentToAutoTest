# Contributing to CaseToRun

Thank you for your interest in contributing to **CaseToRun**!

## Core Principles

All contributions must preserve CaseToRun's core invariants:
1. **Deterministic Runtime**: `casetorun run` and `casetorun report` must never require an LLM API call.
2. **Evidence-First Verdicts**: Never mark a test case or acceptance criterion as `PASS` without required execution evidence.
3. **Privacy & Safety**: Never commit real business code, private endpoints, credentials, or real customer test data. Use fictional sample data only.

## Local Development Setup

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"
pytest
```

## Code Quality

- Formatting & linting: `ruff check src tests`
- Type checking: `mypy src`
- Tests: `pytest`

## Pull Requests

1. Fork the repository and create a feature branch.
2. Add or update unit/contract tests for high-risk logic (verdict rules, policy checks, parsers, adapters).
3. Update `CHANGELOG.md` and relevant docs under `docs/`.
4. Open a PR with a clear description and test evidence.
