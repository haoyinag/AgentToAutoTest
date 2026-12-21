"""Zero-CDN, self-contained single-file HTML report generator with EN / zh-CN live switcher."""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path

from casetorun.core.models import (
    ACVerdict,
    CaseVerdict,
    EvidenceItem,
    EvidenceType,
    SuiteReport,
    TestStatus,
)
from casetorun.i18n import HTML_I18N, normalize_lang, translate_dynamic_message_zh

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
    key = f"status_{status}"
    default_label = HTML_I18N["en"].get(key, status)
    flaky_html = (
        ' <span class="badge" data-i18n="status_FLAKY" '
        'style="color:#92400e;background:#fef3c7;">FLAKY</span>'
        if flaky
        else ""
    )
    return (
        f'<span class="badge" data-i18n="{html.escape(key)}" '
        f'style="color:{fg};background:{bg};">{html.escape(default_label)}</span>{flaky_html}'
    )


def _reason_span(reason: str) -> str:
    zh = translate_dynamic_message_zh(reason)
    if zh:
        return (
            f'<span data-i18n-en="{html.escape(reason)}" '
            f'data-i18n-zh="{html.escape(zh)}">{html.escape(reason)}</span>'
        )
    return html.escape(reason)


class HtmlReporter:
    """Renders a traceable, self-contained single-file bilingual HTML report."""

    def render(
        self,
        report: SuiteReport,
        run_dir: Path,
        output_path: Path | None = None,
        lang: str = "auto",
    ) -> Path:
        out = output_path or (run_dir / "report.html")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self._build_html(report, run_dir, lang=normalize_lang(lang)), encoding="utf-8")
        return out

    def _build_html(self, report: SuiteReport, run_dir: Path, lang: str = "auto") -> str:
        m = report.metrics
        pct = lambda v: f"{float(v) * 100:.1f}%"

        cases_html = "\n".join(self._render_case(cv, run_dir) for cv in report.case_verdicts)
        policy_html = self._render_policy_issues(report)
        preflight_badge = _badge("PASS" if report.preflight.passed else "BLOCKED")
        i18n_json = json.dumps(HTML_I18N, ensure_ascii=False)
        initial_lang_json = json.dumps(lang)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>CaseToRun Report — {html.escape(report.suite_name)}</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --border: #e2e8f0;
    --text: #0f172a; --muted: #475569; --accent: #2563eb;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", Roboto, sans-serif;
    line-height: 1.55;
  }}
  .container {{ max-width: 1160px; margin: 0 auto; }}
  header {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 20px 24px; margin-bottom: 20px;
  }}
  .header-top {{
    display: flex; flex-wrap: wrap; justify-content: space-between;
    align-items: flex-start; gap: 12px; margin-bottom: 10px;
  }}
  h1 {{ margin: 0; font-size: 21px; line-height: 1.35; flex: 1 1 320px; }}
  .toolbar {{
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center; flex-shrink: 0;
  }}
  .lang-switch {{
    display: inline-flex; border: 1px solid var(--border); border-radius: 8px;
    overflow: hidden; background: #f1f5f9;
  }}
  .lang-btn, .tool-btn {{
    border: none; background: transparent; color: var(--muted); cursor: pointer;
    padding: 5px 11px; font-size: 12px; font-weight: 600; white-space: nowrap;
  }}
  .lang-btn.active {{
    background: var(--accent); color: #ffffff;
  }}
  .tool-btn {{
    border: 1px solid var(--border); border-radius: 8px; background: #ffffff;
  }}
  .tool-btn:hover {{ background: #f1f5f9; color: var(--text); }}
  .meta {{
    color: var(--muted); font-size: 13px; display: flex; flex-wrap: wrap; gap: 8px 18px;
  }}
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 12px; margin-bottom: 20px;
  }}
  .kpi {{
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 14px 16px; min-height: 78px;
  }}
  .kpi-label {{
    font-size: 12px; color: var(--muted); letter-spacing: .02em; word-break: break-word;
  }}
  .kpi-value {{ font-size: 22px; font-weight: 700; margin-top: 4px; }}
  .badge {{
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    font-size: 11px; font-weight: 700; letter-spacing: .02em;
    vertical-align: middle; white-space: nowrap;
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
    padding: 12px 16px; cursor: pointer; display: flex; flex-wrap: wrap;
    justify-content: space-between; align-items: center; gap: 10px 14px;
    background: #fcfcfd; list-style: none;
  }}
  details.case-card summary::-webkit-details-marker {{ display: none; }}
  .case-summary-main {{ flex: 1 1 320px; min-width: 0; }}
  .case-summary-badges {{ display: flex; flex-wrap: wrap; gap: 6px; flex-shrink: 0; }}
  .case-title {{ font-weight: 600; word-break: break-word; }}
  .case-body {{ padding: 14px 16px; border-top: 1px solid var(--border); }}
  .ac-block {{
    border-left: 3px solid #cbd5e1; padding: 8px 12px; margin-bottom: 12px; background: #f8fafc;
    border-radius: 0 8px 8px 0;
  }}
  .ac-header {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px;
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
    <div class="header-top">
      <h1><span data-i18n="report_title_prefix">CaseToRun Execution Report</span> — {html.escape(report.suite_name)}</h1>
      <div class="toolbar">
        <button class="tool-btn" type="button" onclick="toggleAllCases(true)" data-i18n="btn_expand_all">Expand All</button>
        <button class="tool-btn" type="button" onclick="toggleAllCases(false)" data-i18n="btn_collapse_all">Collapse All</button>
        <div class="lang-switch" role="group" aria-label="Language switcher">
          <button class="lang-btn" id="btn-lang-zh-CN" type="button" onclick="setLang('zh-CN')">中文</button>
          <button class="lang-btn" id="btn-lang-en" type="button" onclick="setLang('en')">EN</button>
        </div>
      </div>
    </div>
    <div class="meta">
      <span><strong data-i18n="meta_run_id">Run ID</strong>: {html.escape(report.run_id)}</span>
      <span><strong data-i18n="meta_adapter">Adapter</strong>: {html.escape(report.environment.adapter)}</span>
      <span><strong data-i18n="meta_preflight">Preflight</strong>: {preflight_badge}</span>
      <span><strong data-i18n="meta_os">OS</strong>: {html.escape(report.environment.os_name)}</span>
      <span><strong data-i18n="meta_duration">Duration</strong>: {report.duration_ms} ms</span>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_cases_pass">Cases (PASS / Total)</div><div class="kpi-value">{m.get('cases_by_status', {}).get('PASS', 0)} / {m.get('total_cases', 0)}</div></div>
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_acs_exec">ACs (Executed / Total)</div><div class="kpi-value">{m.get('executed_acs', 0)} / {m.get('total_acs', 0)}</div></div>
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_full_pass_rate">Full Case Pass Rate</div><div class="kpi-value">{pct(m.get('full_case_pass_rate', 0))}</div></div>
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_ac_coverage">Actual AC Coverage</div><div class="kpi-value">{pct(m.get('actual_ac_execution_coverage', 0))}</div></div>
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_flaky_acs">Flaky ACs</div><div class="kpi-value">{m.get('flaky_ac_count', 0)}</div></div>
    <div class="kpi"><div class="kpi-label" data-i18n="kpi_manual_clarify">Manual / Clarify</div><div class="kpi-value">{m.get('manual_intervention_count', 0)}</div></div>
  </div>

  {policy_html}

  <div class="section">
    <h2><span data-i18n="section_cases">Test Cases</span> ({len(report.case_verdicts)})</h2>
    {cases_html}
  </div>
</div>

<script>
const I18N = {i18n_json};
const INITIAL_LANG = {initial_lang_json};

function resolveInitialLang() {{
  try {{
    const saved = localStorage.getItem('casetorun_report_lang');
    if (saved && I18N[saved]) return saved;
  }} catch (e) {{}}
  if (INITIAL_LANG !== 'auto' && I18N[INITIAL_LANG]) return INITIAL_LANG;
  const nav = (navigator.language || 'en').toLowerCase();
  return nav.startsWith('zh') ? 'zh-CN' : 'en';
}}

function setLang(lang) {{
  const dict = I18N[lang] || I18N['en'];
  document.documentElement.lang = lang;
  document.querySelectorAll('[data-i18n]').forEach((el) => {{
    const key = el.getAttribute('data-i18n');
    if (dict[key] !== undefined) el.textContent = dict[key];
  }});
  document.querySelectorAll('[data-i18n-en]').forEach((el) => {{
    el.textContent = lang === 'zh-CN'
      ? (el.getAttribute('data-i18n-zh') || el.getAttribute('data-i18n-en'))
      : el.getAttribute('data-i18n-en');
  }});
  document.querySelectorAll('.lang-btn').forEach((btn) => btn.classList.remove('active'));
  const activeBtn = document.getElementById('btn-lang-' + lang);
  if (activeBtn) activeBtn.classList.add('active');
  try {{ localStorage.setItem('casetorun_report_lang', lang); }} catch (e) {{}}
}}

function toggleAllCases(open) {{
  document.querySelectorAll('details.case-card').forEach((d) => {{ d.open = open; }});
}}

setLang(resolveInitialLang());
</script>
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
        return (
            f'<div class="section"><h2><span data-i18n="section_policy">Policy Gate Findings</span> '
            f'({len(report.policy_issues)})</h2><ul>{"".join(items)}</ul></div>'
        )

    def _render_case(self, cv: CaseVerdict, run_dir: Path) -> str:
        acs_html = "\n".join(self._render_ac(acv, run_dir) for acv in cv.ac_verdicts)
        src = (
            f' · <span data-i18n="label_source">Source</span>: {html.escape(cv.source_ref)}'
            if cv.source_ref
            else ""
        )
        return f"""
    <details class="case-card" open>
      <summary>
        <div class="case-summary-main">
          <span class="case-title">{html.escape(cv.case_id)} — {html.escape(cv.title)}</span>
          <div class="muted"><span data-i18n="label_module">Module</span>: {html.escape(cv.module)} · <span data-i18n="label_priority">Priority</span>: {html.escape(cv.priority)}{src}</div>
        </div>
        <div class="case-summary-badges">{_badge(cv.status.value, cv.flaky)}</div>
      </summary>
      <div class="case-body">
        <div class="muted" style="margin-bottom:10px;"><strong data-i18n="label_verdict_reason">Verdict Reason</strong>: {_reason_span(cv.reason)}</div>
        {acs_html}
      </div>
    </details>"""

    def _render_ac(self, acv: ACVerdict, run_dir: Path) -> str:
        warnings_html = "".join(
            f'<div class="warn">{_reason_span(w)}</div>' for w in acv.warnings
        )
        mode_key = f"mode_{acv.automation_mode.value}"
        req_key = "bool_true" if acv.required else "bool_false"

        attempts_html = ""
        for att in acv.attempts:
            ev_html = "".join(self._render_evidence(ev, run_dir) for ev in att.evidence)
            diff_html = ""
            if att.expected_value or att.actual_value:
                diff_html = (
                    f'<div class="muted"><span data-i18n="label_expected">Expected</span>: '
                    f'<code>{html.escape(att.expected_value or "-")}</code> | '
                    f'<span data-i18n="label_actual">Actual</span>: '
                    f'<code>{html.escape(att.actual_value or "-")}</code></div>'
                )
            att_en = f"Attempt #{att.attempt_number}"
            att_zh = f"第 {att.attempt_number} 次尝试"
            attempts_html += f"""
        <div class="attempt">
          <div><strong data-i18n-en="{att_en}" data-i18n-zh="{att_zh}">{att_en}</strong> ({html.escape(att.adapter)}) — {_badge(att.raw_status.value)} · {att.duration_ms} ms</div>
          <div class="muted">{html.escape(att.summary)}</div>
          {diff_html}
          {ev_html}
        </div>"""

        return f"""
      <div class="ac-block">
        <div class="ac-header"><strong>{html.escape(acv.ac_id)}</strong>: <span>{html.escape(acv.description)}</span> {_badge(acv.status.value, acv.flaky)}</div>
        <div class="muted"><span data-i18n="label_mode">Mode</span>: <span data-i18n="{mode_key}">{html.escape(acv.automation_mode.value)}</span> · <span data-i18n="label_required">Required</span>: <span data-i18n="{req_key}">{acv.required}</span> · <span data-i18n="label_reason">Reason</span>: {_reason_span(acv.reason)}</div>
        {warnings_html}
        {attempts_html}
      </div>"""

    def _render_evidence(self, ev: EvidenceItem, run_dir: Path) -> str:
        path = Path(ev.path)
        full = path if path.is_absolute() else (run_dir / path)
        ev_key = f"ev_{ev.type.value}"
        header = (
            f'<div class="muted" style="margin-top:6px;">'
            f'<span data-i18n="label_evidence">Evidence</span> '
            f'[<span data-i18n="{ev_key}">{html.escape(ev.type.value)}</span>]: '
            f'<code>{html.escape(ev.path)}</code></div>'
        )
        if not full.exists():
            return header + '<div class="warn" data-i18n="label_evidence_missing">Evidence file missing on disk.</div>'

        if ev.type == EvidenceType.SCREENSHOT and full.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            b64 = base64.b64encode(full.read_bytes()).decode("ascii")
            mime = "image/png" if full.suffix.lower() == ".png" else "image/jpeg"
            return header + f'<img class="thumb" src="data:{mime};base64,{b64}" alt="{html.escape(ev.description or ev.path)}" />'

        if ev.type in {EvidenceType.LOG, EvidenceType.RAW_OUTPUT, EvidenceType.ASSERTION_DIFF}:
            text = full.read_text(encoding="utf-8", errors="replace")[:4000]
            return header + f"<pre>{html.escape(text)}</pre>"

        return header
