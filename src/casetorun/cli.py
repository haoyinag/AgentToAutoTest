"""CaseToRun deterministic CLI built with Typer."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from casetorun import __version__
from casetorun.adapters import get_adapter
from casetorun.agent_bridge import export_schemas, scaffold_agent_kits
from casetorun.core.models import (
    BindingManifest,
    ExecutionAttempt,
    PolicySeverity,
    TestStatus,
    TestSuiteIR,
)
from casetorun.core.policy import PolicyGate
from casetorun.evidence.store import EvidenceStore
from casetorun.i18n import cli_t
from casetorun.orchestrator import Orchestrator
from casetorun.parsers import parse_case_file
from casetorun.reporters import HtmlReporter

app = typer.Typer(
    name="casetorun",
    help="From test cases to executable, evidence-driven workflows.",
    no_args_is_help=True,
)


def _load_suite(path: Path) -> TestSuiteIR:
    if not path.exists():
        typer.secho(f"Error: cases file not found: {path}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    return parse_case_file(path)


def _load_bindings(path: Path) -> BindingManifest:
    if not path.exists():
        return BindingManifest()
    return BindingManifest.model_validate_json(path.read_text(encoding="utf-8"))


@app.command("version")
def version_cmd() -> None:
    """Print CaseToRun version."""
    typer.echo(f"casetorun {__version__}")


@app.command("init")
def init_cmd(
    root: Annotated[Path, typer.Option("--root", help="Project root directory")] = Path("."),
) -> None:
    """Initialize a .casetorun workspace directory."""
    ws = root / ".casetorun"
    (ws / "flows").mkdir(parents=True, exist_ok=True)
    (ws / "runs").mkdir(parents=True, exist_ok=True)
    bindings_file = ws / "bindings.json"
    if not bindings_file.exists():
        bindings_file.write_text(BindingManifest().model_dump_json(indent=2), encoding="utf-8")
    typer.secho(f"Initialized CaseToRun workspace at {ws.resolve()}", fg=typer.colors.GREEN)


@app.command("import")
def import_cmd(
    source: Annotated[Path, typer.Argument(help="Path to .xmind or .json test case file")],
    out: Annotated[
        Path, typer.Option("--out", "-o", help="Output standardized IR JSON path")
    ] = Path(".casetorun/cases.json"),
) -> None:
    """Import an XMind or JSON test case file into standardized TestSuiteIR."""
    suite = _load_suite(source)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(suite.model_dump_json(indent=2), encoding="utf-8")
    ac_count = sum(len(c.acceptance_criteria) for c in suite.cases)
    typer.secho(
        f"Imported {len(suite.cases)} cases ({ac_count} ACs) from '{source.name}' -> {out}",
        fg=typer.colors.GREEN,
    )


@app.command("check")
def check_cmd(
    cases: Annotated[Path, typer.Option("--cases", help="Path to cases JSON/XMind")] = Path(
        ".casetorun/cases.json"
    ),
    bindings: Annotated[Path, typer.Option("--bindings", help="Path to bindings.json")] = Path(
        ".casetorun/bindings.json"
    ),
    allow_prod: Annotated[
        bool, typer.Option("--allow-prod", help="Explicitly allow production target_env")
    ] = False,
) -> None:
    """Run static PolicyGate checks on IR and bound scripts."""
    suite = _load_suite(cases)
    manifest = _load_bindings(bindings)
    base_dir = bindings.parent if bindings.exists() else Path.cwd()
    issues = PolicyGate().validate(suite, manifest, base_dir=base_dir, allow_prod=allow_prod)

    if not issues:
        typer.secho("PolicyGate passed with 0 issues.", fg=typer.colors.GREEN)
        return

    errors = 0
    for issue in issues:
        color = typer.colors.RED if issue.severity == PolicySeverity.ERROR else typer.colors.YELLOW
        if issue.severity == PolicySeverity.ERROR:
            errors += 1
        typer.secho(f"[{issue.severity.value.upper()}] {issue.code}: {issue.message}", fg=color)

    if errors > 0:
        raise typer.Exit(code=1)


@app.command("preflight")
def preflight_cmd(
    adapter: Annotated[str, typer.Option("--adapter", help="Adapter name (maestro|fake)")] = "maestro",
) -> None:
    """Run environment preflight checks for the selected adapter."""
    result = get_adapter(adapter).preflight()
    for chk in result.checks:
        icon = "OK" if chk.passed else "FAIL"
        color = typer.colors.GREEN if chk.passed else typer.colors.RED
        typer.secho(f"[{icon}] {chk.name}: {chk.message}", fg=color)
    if not result.passed:
        raise typer.Exit(code=1)


@app.command("run")
def run_cmd(
    cases: Annotated[Path, typer.Option("--cases", help="Path to cases JSON/XMind")] = Path(
        ".casetorun/cases.json"
    ),
    bindings: Annotated[Path, typer.Option("--bindings", help="Path to bindings.json")] = Path(
        ".casetorun/bindings.json"
    ),
    adapter: Annotated[str, typer.Option("--adapter", help="Adapter name (maestro|fake)")] = "maestro",
    retries: Annotated[int, typer.Option("--retries", min=0, help="Max retries per failed AC")] = 0,
    runs_dir: Annotated[Path, typer.Option("--runs-dir", help="Output runs directory")] = Path(
        ".casetorun/runs"
    ),
    allow_prod: Annotated[bool, typer.Option("--allow-prod")] = False,
    lang: Annotated[
        str, typer.Option("--lang", help="Report/output language: auto|zh-CN|en")
    ] = "auto",
) -> None:
    """Execute tests deterministically, archive evidence, and generate JSON + HTML reports."""
    suite = _load_suite(cases)
    manifest = _load_bindings(bindings)
    base_dir = bindings.parent if bindings.exists() else Path.cwd()

    store = EvidenceStore(runs_dir)
    orch = Orchestrator(adapter=get_adapter(adapter), evidence_store=store)
    report, run_dir = orch.run_suite(
        suite=suite,
        manifest=manifest,
        base_dir=base_dir,
        max_retries=retries,
        allow_prod=allow_prod,
    )
    html_path = HtmlReporter().render(report, run_dir, lang=lang)

    _print_summary(report, run_dir / "report.json", html_path, lang=lang)


@app.command("retry")
def retry_cmd(
    run_id: Annotated[str, typer.Option("--run-id", help="Previous run_id to retry failed ACs from")],
    cases: Annotated[Path, typer.Option("--cases")] = Path(".casetorun/cases.json"),
    bindings: Annotated[Path, typer.Option("--bindings")] = Path(".casetorun/bindings.json"),
    adapter: Annotated[str, typer.Option("--adapter")] = "maestro",
    runs_dir: Annotated[Path, typer.Option("--runs-dir")] = Path(".casetorun/runs"),
    lang: Annotated[
        str, typer.Option("--lang", help="Report/output language: auto|zh-CN|en")
    ] = "auto",
) -> None:
    """Re-run only FAIL/ERROR ACs from a previous run while preserving first-attempt history."""
    store = EvidenceStore(runs_dir)
    prev_dir = store.get_run_dir(run_id)
    prev_report = store.load_report_json(prev_dir)

    prior_map: dict[str, list[ExecutionAttempt]] = {}
    retry_targets: set[str] = set()
    for cv in prev_report.case_verdicts:
        for acv in cv.ac_verdicts:
            prior_map[acv.ac_id] = list(acv.attempts)
            if acv.status in {TestStatus.FAIL, TestStatus.ERROR}:
                retry_targets.add(acv.ac_id)

    if not retry_targets:
        typer.secho(f"Run '{run_id}' has no FAIL/ERROR ACs to retry.", fg=typer.colors.GREEN)
        return

    suite = _load_suite(cases)
    manifest = _load_bindings(bindings)
    base_dir = bindings.parent if bindings.exists() else Path.cwd()

    orch = Orchestrator(adapter=get_adapter(adapter), evidence_store=store)
    report, run_dir = orch.run_suite(
        suite=suite,
        manifest=manifest,
        base_dir=base_dir,
        prior_attempts_by_ac=prior_map,
        only_ac_ids=retry_targets,
    )
    html_path = HtmlReporter().render(report, run_dir, lang=lang)
    _print_summary(report, run_dir / "report.json", html_path, lang=lang)


@app.command("report")
def report_cmd(
    run_id: Annotated[str, typer.Option("--run-id", help="Existing run_id to render HTML report for")],
    runs_dir: Annotated[Path, typer.Option("--runs-dir")] = Path(".casetorun/runs"),
    lang: Annotated[
        str, typer.Option("--lang", help="Report/output language: auto|zh-CN|en")
    ] = "auto",
) -> None:
    """Render HTML report from an existing run's report.json."""
    store = EvidenceStore(runs_dir)
    run_dir = store.get_run_dir(run_id)
    report = store.load_report_json(run_dir)
    html_path = HtmlReporter().render(report, run_dir, lang=lang)
    typer.secho(cli_t(lang, "rendered_html", path=html_path), fg=typer.colors.GREEN)


@app.command("init-agent")
def init_agent_cmd(
    target: Annotated[
        str, typer.Option("--target", help="Target coding agent: claude|codex|generic|all")
    ] = "all",
    root: Annotated[Path, typer.Option("--root", help="Project root directory")] = Path("."),
) -> None:
    """Scaffold BYO-Agent skill/instruction files for Claude Code and Codex."""
    written = scaffold_agent_kits(root, target=target)
    for path in written:
        typer.secho(f"Created agent kit: {path}", fg=typer.colors.GREEN)


@app.command("schema")
def schema_cmd(
    out: Annotated[Path, typer.Option("--out", help="Directory to write JSON Schema files")] = Path(
        ".casetorun/schemas"
    ),
) -> None:
    """Export JSON Schemas for TestSuiteIR, BindingManifest, and SuiteReport."""
    written = export_schemas(out)
    for path in written:
        typer.secho(f"Exported schema: {path}", fg=typer.colors.GREEN)


def _print_summary(report, json_path: Path, html_path: Path, lang: str = "auto") -> None:
    counts = report.metrics.get("cases_by_status", {})
    typer.echo("\n" + cli_t(lang, "run_header", run_id=report.run_id, suite_name=report.suite_name))
    typer.echo(
        cli_t(
            lang,
            "cases_line",
            total=report.metrics.get("total_cases", 0),
            PASS=counts.get("PASS", 0),
            FAIL=counts.get("FAIL", 0),
            PARTIAL=counts.get("PARTIAL", 0),
            BLOCKED=counts.get("BLOCKED", 0),
            ERROR=counts.get("ERROR", 0),
            NEEDS_CLARIFICATION=counts.get("NEEDS_CLARIFICATION", 0),
        )
    )
    typer.echo(
        cli_t(
            lang,
            "acs_line",
            executed=report.metrics.get("executed_acs", 0),
            total=report.metrics.get("total_acs", 0),
            flaky=report.metrics.get("flaky_ac_count", 0),
        )
    )
    typer.secho(cli_t(lang, "json_report", path=json_path), fg=typer.colors.CYAN)
    typer.secho(cli_t(lang, "html_report", path=html_path), fg=typer.colors.CYAN)
