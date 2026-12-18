"""Zero-CDN, self-contained single-file HTML report generator."""

from __future__ import annotations

import base64
import html
from pathlib import Path

from casetorun.core.models import (
    ACVerdict,
    CaseVerdict,
    EvidenceItem,
    EvidenceType,
    SuiteReport,
    TestStatus,
)

_STATUS_COLORS: dict[str, tuple[str, str]] = {
    TestStatus.PASS.value: ("#166534", "#dcfce7"),
    TestStatus.FAIL.value: ("#991b1b", "#fee2e2"),
    TestStatus.ERROR.value: ("#9a3412", "#ffedd5"),
    TestStatus.BLOCKED.value: ("#854d0e", "#fef9c3"),
    TestStatus.PARTIAL.value: ("#1e40af", "#dbeafe"),
    TestStatus.MANUAL.value: ("#6b21a8", "#f3e8ff"),
    TestStatus.NEEDS_CLARIFICATION.value: ("#9d174d", "#fce7f3"),
    TestStatus.NOT_RUN.value: ("#374151", "#f3f4f6"),
}


def _badge(status: str, flaky: bool = False) -> str:
    fg, bg = _STATUS_COLORS.get(status, ("#374151", "#f3f4f6"))
    flaky_html = (
        ' <span class="badge" style="color:#92400e;background:#fef3c7;">FLAKY</span>'
        if flaky
        else ""
    )
    return (
        f'<span class="badge" style="color:{fg};background:{bg};">'
        f"{html.escape(status)}</span>{flaky_html}"
    )


class HtmlReporter:
    """Renders a traceable, self-contained single-file HTML report."""

    def render(self, report: SuiteReport, run_dir: Path, output_path: Path | None = None) -> Path:
        out = output_path or (run_dir / "report.html")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self._build_html(report, run_dir), encoding="utf-8")
        return out

    def _build_html(self, report: SuiteReport, run_dir: Path) -> str:
        m = report.metrics
        pct = lambda v: f"{float(v) * 100:.1f}%"

        cases_html = "\n".join(self._render_case(cv, run_dir) for cv in report.case_verdicts)
        policy_html = self._render_policy_issues(report)
        preflight_badge = _badge("PASS" if report.preflight.passed else "BLOCKED")

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>CaseToRun Report — {html.escape(report.suite_name)}</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --border: #e2e8f0;
    --text: #0f172a; --muted: #475569;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5;
  }}
  .container {{ max-width: 1120px; margin: 0 auto; }}
  header {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 20px 24px; margin-bottom: 20px;
  }}
  h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
  .meta {{ color: var(--muted); font-size: 13px; display: flex; flex-wrap: wrap; gap: 16px; }}
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px; margin-bottom: 20px;
  }}
  .kpi {{
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 14px 16px;
  }}
  .kpi-label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .kpi-value {{ font-size: 22px; font-weight: 700; margin-top: 4px; }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 11px; font-weight: 700; letter-spacing: .03em; vertical-align: middle;
  }}
  .section {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 18px 20px; margin-bottom: 18px;
  }}
  .section h2 {{ margin: 0 0 12px 0; font-size: 16px; }}
  details.case-card {{
    border: 1px solid var(--border); border-radius: 10px; margin-bottom: 10px;
    background: #fff; overflow: hidden;
  }}
  details.case-card summary {{
    padding: 12px 16px; cursor: pointer; display: flex; justify-content: space-between;
    align-items: center; gap: 12px; background: #fcfcfd; list-style: none;
  }}
  details.case-card summary::-webkit-details-marker {{ display: none; }}
  .case-title {{ font-weight: 600; }}
  .case-body {{ padding: 14px 16px; border-top: 1px solid var(--border); }}
  .ac-block {{
    border-left: 3px solid #cbd5e1; padding: 8px 12px; margin-bottom: 12px; background: #f8fafc;
    border-radius: 0 8px 8px 0;
  }}
  .attempt {{
    margin-top: 8px; padding: 8px 10px; background: #fff; border: 1px solid var(--border);
    border-radius: 6px; font-size: 13px;
  }}
  pre {{
    background: #0f172a; color: #e2e8f0; padding: 10px; border-radius: 6px;
    overflow-x: auto; font-size: 12px; max-height: 220px;
  }}
  img.thumb {{
    max-width: 240px; max-height: 180px; border: 1px solid var(--border);
    border-radius: 6px; margin-top: 6px; display: block;
  }}
  .warn {{ color: #92400e; background: #fef3c7; padding: 4px 8px; border-radius: 6px; font-size: 12px; margin-top: 6px; }}
  .muted {{ color: var(--muted); font-size: 13px; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>CaseToRun Execution Report — {html.escape(report.suite_name)}</h1>
    <div class="meta">
      <span><strong>Run ID:</strong> {html.escape(report.run_id)}</span>
      <span><strong>Adapter:</strong> {html.escape(report.environment.adapter)}</span>
      <span><strong>Preflight:</strong> {preflight_badge}</span>
      <span><strong>OS:</strong> {html.escape(report.environment.os_name)}</span>
      <span><strong>Duration:</strong> {report.duration_ms} ms</span>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi"><div class="kpi-label">Cases (PASS / Total)</div><div class="kpi-value">{m.get('cases_by_status', {}).get('PASS', 0)} / {m.get('total_cases', 0)}</div></div>
    <div class="kpi"><div class="kpi-label">ACs (Executed / Total)</div><div class="kpi-value">{m.get('executed_acs', 0)} / {m.get('total_acs', 0)}</div></div>
    <div class="kpi"><div class="kpi-label">Full Case Pass Rate</div><div class="kpi-value">{pct(m.get('full_case_pass_rate', 0))}</div></div>
    <div class="kpi"><div class="kpi-label">Actual AC Coverage</div><div class="kpi-value">{pct(m.get('actual_ac_execution_coverage', 0))}</div></div>
    <div class="kpi"><div class="kpi-label">Flaky ACs</div><div class="kpi-value">{m.get('flaky_ac_count', 0)}</div></div>
    <div class="kpi"><div class="kpi-label">Manual / Clarify</div><div class="kpi-value">{m.get('manual_intervention_count', 0)}</div></div>
  </div>

  {policy_html}

  <div class="section">
    <h2>Test Cases ({len(report.case_verdicts)})</h2>
    {cases_html}
  </div>
</div>
</body>
</html>
"""

    def _render_policy_issues(self, report: SuiteReport) -> str:
        if not report.policy_issues:
            return ""
        items = []
        for iss in report.policy_issues:
            items.append(
                f"<li><strong>[{html.escape(iss.severity.value.upper())}] "
                f"{html.escape(iss.code)}</strong>: {html.escape(iss.message)}</li>"
            )
        return f'<div class="section"><h2>Policy Gate Findings ({len(report.policy_issues)})</h2><ul>{"".join(items)}</ul></div>'

    def _render_case(self, cv: CaseVerdict, run_dir: Path) -> str:
        acs_html = "\n".join(self._render_ac(acv, run_dir) for acv in cv.ac_verdicts)
        src = f" · Source: {html.escape(cv.source_ref)}" if cv.source_ref else ""
        return f"""
    <details class="case-card" open>
      <summary>
        <div>
          <span class="case-title">{html.escape(cv.case_id)} — {html.escape(cv.title)}</span>
          <div class="muted">Module: {html.escape(cv.module)} · Priority: {html.escape(cv.priority)}{src}</div>
        </div>
        <div>{_badge(cv.status.value, cv.flaky)}</div>
      </summary>
      <div class="case-body">
        <div class="muted" style="margin-bottom:10px;"><strong>Verdict Reason:</strong> {html.escape(cv.reason)}</div>
        {acs_html}
      </div>
    </details>"""

    def _render_ac(self, acv: ACVerdict, run_dir: Path) -> str:
        warnings_html = "".join(
            f'<div class="warn">{html.escape(w)}</div>' for w in acv.warnings
        )
        attempts_html = ""
        for att in acv.attempts:
            ev_html = "".join(self._render_evidence(ev, run_dir) for ev in att.evidence)
            diff_html = ""
            if att.expected_value or att.actual_value:
                diff_html = (
                    f'<div class="muted">Expected: <code>{html.escape(att.expected_value or "-")}</code> | '
                    f'Actual: <code>{html.escape(att.actual_value or "-")}</code></div>'
                )
            attempts_html += f"""
        <div class="attempt">
          <div><strong>Attempt #{att.attempt_number}</strong> ({html.escape(att.adapter)}) — {_badge(att.raw_status.value)} · {att.duration_ms} ms</div>
          <div class="muted">{html.escape(att.summary)}</div>
          {diff_html}
          {ev_html}
        </div>"""

        return f"""
      <div class="ac-block">
        <div><strong>{html.escape(acv.ac_id)}</strong>: {html.escape(acv.description)} {_badge(acv.status.value, acv.flaky)}</div>
        <div class="muted">Mode: {html.escape(acv.automation_mode.value)} · Required: {acv.required} · Reason: {html.escape(acv.reason)}</div>
        {warnings_html}
        {attempts_html}
      </div>"""

    def _render_evidence(self, ev: EvidenceItem, run_dir: Path) -> str:
        path = Path(ev.path)
        full = path if path.is_absolute() else (run_dir / path)
        header = f'<div class="muted" style="margin-top:6px;">Evidence [{html.escape(ev.type.value)}]: <code>{html.escape(ev.path)}</code></div>'
        if not full.exists():
            return header + '<div class="warn">Evidence file missing on disk.</div>'

        if ev.type == EvidenceType.SCREENSHOT and full.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            b64 = base64.b64encode(full.read_bytes()).decode("ascii")
            mime = "image/png" if full.suffix.lower() == ".png" else "image/jpeg"
            return header + f'<img class="thumb" src="data:{mime};base64,{b64}" alt="{html.escape(ev.description or ev.path)}" />'

        if ev.type in {EvidenceType.LOG, EvidenceType.RAW_OUTPUT, EvidenceType.ASSERTION_DIFF}:
            text = full.read_text(encoding="utf-8", errors="replace")[:4000]
            return header + f"<pre>{html.escape(text)}</pre>"

        return header
