# CaseToRun Architecture

## Design Philosophy

CaseToRun separates **non-deterministic AI authoring** from **deterministic test execution and verdict governance**:

```text
[XMind / JSON] --> Parsers --> Standardized IR (.casetorun/cases.json)
                                      |
             (Optional BYO-Agent: Claude Code / Codex via Skills)
                                      v
                         Bindings & Scripts (.casetorun/bindings.json + flows/)
                                      |
                                  PolicyGate (static checks, approval lock, prod guard)
                                      |
                                 Orchestrator (preflight -> adapter.run -> retry)
                                      |
                                EvidenceStore (immutable run dir + redaction)
                                      |
                                VerdictEngine (strict aggregation + metrics)
                                      |
                             Reporters (report.json + self-contained report.html)
```

## Module Boundaries

| Module | Responsibility | Allowed Dependencies |
| :--- | :--- | :--- |
| `casetorun.core` | Domain models (Pydantic v2), `VerdictEngine`, `PolicyGate`, `MetricsCalculator`, integrity hashing. | Stdlib, Pydantic, PyYAML |
| `casetorun.parsers` | Parse JSON and `.xmind` (`content.json`) into `TestSuiteIR`. | `core`, stdlib `zipfile`/`json` |
| `casetorun.adapters` | `TestAdapter` protocol + `MaestroAdapter` + `FakeAdapter`. | `core`, `evidence`, subprocess |
| `casetorun.evidence` | Immutable run artifact storage and secret redaction. | `core`, stdlib |
| `casetorun.orchestrator` | Preflight, execution loop, append-only retries, verdict computation. | `core`, `adapters`, `evidence` |
| `casetorun.reporters` | Generate `report.json` and single-file `report.html`. | `core`, stdlib `html`/`json` |
| `casetorun.agent_bridge` | Export JSON schemas and scaffold Claude Code / Codex agent skills. | `core`, stdlib |
| `casetorun.cli` | Typer CLI wiring all deterministic commands. | All above |
