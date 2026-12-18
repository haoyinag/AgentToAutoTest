# Changelog

All notable changes to **CaseToRun** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-18

### Added
- Core IR models (`TestCase`, `AcceptanceCriterion`, `ExecutionPlan`, `ScriptBinding`, `RunRecord`, `EvidenceItem`, `CaseVerdict`, `SuiteReport`) built with Pydantic v2.
- Deterministic `VerdictEngine` implementing strict anti-hallucination aggregation rules, evidence completeness enforcement, and independent `FLAKY` tracking.
- Static `PolicyGate` for pre-execution script assertion checks, approval lock integrity verification, and production environment guardrails.
- `JsonCaseParser` and `XMindCaseParser` (zero external dependencies for modern XMind `content.json`).
- Adapter SPI (`TestAdapter`) with `MaestroAdapter` (Android) and `FakeAdapter` (deterministic offline verification).
- `Orchestrator` with preflight checks, retry with append-only attempt history, and immutable evidence archiving.
- `JsonReporter` and self-contained single-file `HtmlReporter` with full traceability.
- BYO-Agent bridge (`casetorun init-agent`) generating Claude Code & Codex Skill/instruction templates with zero extra LLM API cost.
- Complete 8-scenario fictional sample suite validating all core trust invariants.
