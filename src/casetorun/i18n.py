"""Lightweight bilingual (en / zh-CN) i18n catalog for CaseToRun user-facing outputs."""

from __future__ import annotations

import locale
import os

SUPPORTED_LANGS = ("en", "zh-CN")


def normalize_lang(lang: str | None) -> str:
    """Normalize user language input to 'en', 'zh-CN', or 'auto'."""
    if not lang:
        return "auto"
    low = lang.strip().lower().replace("_", "-")
    if low == "auto":
        return "auto"
    if low.startswith("zh"):
        return "zh-CN"
    return "en"


def detect_system_lang() -> str:
    """Detect whether the local terminal/OS prefers Chinese."""
    for env_key in ("CASETORUN_LANG", "LC_ALL", "LANG"):
        val = os.environ.get(env_key, "")
        if val.lower().startswith("zh"):
            return "zh-CN"
    loc = locale.getlocale()[0] or ""
    if "zh" in loc.lower() or "chinese" in loc.lower():
        return "zh-CN"
    return "en"


def resolve_lang(lang: str | None) -> str:
    norm = normalize_lang(lang)
    return detect_system_lang() if norm == "auto" else norm


HTML_I18N: dict[str, dict[str, str]] = {
    "en": {
        "report_title_prefix": "CaseToRun Execution Report",
        "meta_run_id": "Run ID",
        "meta_adapter": "Adapter",
        "meta_preflight": "Preflight",
        "meta_os": "OS",
        "meta_duration": "Duration",
        "kpi_cases_pass": "Cases (PASS / Total)",
        "kpi_acs_exec": "ACs (Executed / Total)",
        "kpi_full_pass_rate": "Full Case Pass Rate",
        "kpi_ac_coverage": "Actual AC Coverage",
        "kpi_flaky_acs": "Flaky ACs",
        "kpi_manual_clarify": "Manual / Clarify",
        "section_policy": "Policy Gate Findings",
        "section_cases": "Test Cases",
        "label_module": "Module",
        "label_priority": "Priority",
        "label_source": "Source",
        "label_verdict_reason": "Verdict Reason",
        "label_mode": "Mode",
        "label_required": "Required",
        "label_reason": "Reason",
        "label_attempt": "Attempt",
        "label_expected": "Expected",
        "label_actual": "Actual",
        "label_evidence": "Evidence",
        "label_evidence_missing": "Evidence file missing on disk.",
        "bool_true": "Yes",
        "bool_false": "No",
        "mode_automated": "Automated",
        "mode_manual": "Manual",
        "mode_needs_clarification": "Needs Clarification",
        "status_PASS": "PASS",
        "status_FAIL": "FAIL",
        "status_ERROR": "ERROR",
        "status_BLOCKED": "BLOCKED",
        "status_PARTIAL": "PARTIAL",
        "status_MANUAL": "MANUAL",
        "status_NEEDS_CLARIFICATION": "NEEDS CLARIFICATION",
        "status_NOT_RUN": "NOT RUN",
        "status_FLAKY": "FLAKY",
        "ev_log": "Log",
        "ev_screenshot": "Screenshot",
        "ev_video": "Video",
        "ev_raw_output": "Raw Output",
        "ev_assertion_diff": "Assertion Diff",
        "ev_environment": "Environment",
        "btn_expand_all": "Expand All",
        "btn_collapse_all": "Collapse All",
    },
    "zh-CN": {
        "report_title_prefix": "CaseToRun 测试执行报告",
        "meta_run_id": "运行编号",
        "meta_adapter": "执行适配器",
        "meta_preflight": "环境预检",
        "meta_os": "运行系统",
        "meta_duration": "总耗时",
        "kpi_cases_pass": "用例通过 / 总数",
        "kpi_acs_exec": "验收点已执行 / 总数",
        "kpi_full_pass_rate": "完整用例通过率",
        "kpi_ac_coverage": "实际验收点覆盖率",
        "kpi_flaky_acs": "不稳定验收点 (Flaky)",
        "kpi_manual_clarify": "待人工 / 待澄清",
        "section_policy": "策略门禁检查 (Policy Gate)",
        "section_cases": "测试用例明细",
        "label_module": "所属模块",
        "label_priority": "优先级",
        "label_source": "来源定位",
        "label_verdict_reason": "判定说明",
        "label_mode": "执行方式",
        "label_required": "必需验收点",
        "label_reason": "说明",
        "label_attempt": "第",
        "label_attempt_suffix": "次尝试",
        "label_expected": "预期结果",
        "label_actual": "实际结果",
        "label_evidence": "执行证据",
        "label_evidence_missing": "证据文件在磁盘上不存在。",
        "bool_true": "是",
        "bool_false": "否",
        "mode_automated": "自动化",
        "mode_manual": "人工验证",
        "mode_needs_clarification": "需澄清需求",
        "status_PASS": "PASS 通过",
        "status_FAIL": "FAIL 失败",
        "status_ERROR": "ERROR 异常",
        "status_BLOCKED": "BLOCKED 阻塞",
        "status_PARTIAL": "PARTIAL 部分通过",
        "status_MANUAL": "MANUAL 人工",
        "status_NEEDS_CLARIFICATION": "NEEDS CLARIFICATION 待澄清",
        "status_NOT_RUN": "NOT RUN 未执行",
        "status_FLAKY": "FLAKY 不稳定",
        "ev_log": "运行日志",
        "ev_screenshot": "屏幕截图",
        "ev_video": "录屏视频",
        "ev_raw_output": "原始输出",
        "ev_assertion_diff": "断言差异",
        "ev_environment": "环境信息",
        "btn_expand_all": "全部展开",
        "btn_collapse_all": "全部折叠",
    },
}

# Standard deterministic VerdictEngine reason translations (EN -> zh-CN)
REASON_ZH_MAP: dict[str, str] = {
    "All required acceptance criteria passed with verified evidence.": "所有必需验收点均已通过，且关键执行证据完整。",
    "One or more required acceptance criteria failed.": "存在必需验收点断言失败（业务缺陷）。",
    "One or more required acceptance criteria encountered script/tooling errors.": "存在必需验收点发生脚本或工具异常（非明确业务缺陷）。",
    "Execution blocked by environment or precondition failure.": "受环境或前置条件阻塞，无法完成执行。",
    "One or more required acceptance criteria need requirement clarification.": "存在需求或预期结果不明确的验收点，等待人工确认。",
    "Some required acceptance criteria passed; others remain manual or not run.": "部分必需验收点已通过，其余仍需人工验证或尚未执行。",
    "All required acceptance criteria require manual verification.": "所有必需验收点均需人工验证。",
    "Required acceptance criteria have not been executed.": "必需验收点尚未执行。",
    "TestCase has zero acceptance criteria defined.": "该测试用例尚未定义任何验收点。",
    "Requires manual verification.": "需要人工验证。",
    "No execution attempt recorded.": "尚未记录执行尝试。",
    "Requirement or expected outcome is ambiguous.": "需求或预期结果存在歧义。",
}


def translate_dynamic_message_zh(text: str) -> str | None:
    """Translate known framework-generated dynamic verdict reasons and warnings to zh-CN."""
    if text in REASON_ZH_MAP:
        return REASON_ZH_MAP[text]
    if text.startswith("MISSING_REQUIRED_EVIDENCE:"):
        missing_part = ""
        if "(" in text and ")" in text:
            missing_part = text[text.find("(") + 1 : text.find(")")]
        return (
            f"缺少必需执行证据：原始结果上报为 PASS，但必需证据缺失或为空"
            f"（{missing_part}），反幻觉门禁已强制降级为 ERROR。"
        )
    if text.startswith("FLAKY_RETRY_PASS:"):
        return f"不稳定重试通过：{text.split(':', 1)[1].strip()}（已保留首次失败记录）"
    if text.startswith("UNAPPROVED_SCRIPT:"):
        return "未审核脚本警告：当前执行的脚本仍处于 draft（草稿）状态。"
    return None

CLI_I18N: dict[str, dict[str, str]] = {
    "en": {
        "run_header": "Run ID: {run_id} | Suite: {suite_name}",
        "cases_line": (
            "Cases: {total} (PASS={PASS}, FAIL={FAIL}, PARTIAL={PARTIAL}, "
            "BLOCKED={BLOCKED}, ERROR={ERROR}, NEEDS_CLARIFICATION={NEEDS_CLARIFICATION})"
        ),
        "acs_line": "ACs: {executed}/{total} executed | Flaky ACs: {flaky}",
        "json_report": "JSON Report: {path}",
        "html_report": "HTML Report: {path}",
        "rendered_html": "Rendered HTML report: {path}",
    },
    "zh-CN": {
        "run_header": "运行编号: {run_id} | 测试套件: {suite_name}",
        "cases_line": (
            "用例统计: 共 {total} 条（通过={PASS}, 失败={FAIL}, 部分通过={PARTIAL}, "
            "阻塞={BLOCKED}, 异常={ERROR}, 待澄清={NEEDS_CLARIFICATION}）"
        ),
        "acs_line": "验收点统计: 已执行 {executed}/{total} | 不稳定 (Flaky): {flaky}",
        "json_report": "JSON 报告: {path}",
        "html_report": "HTML 报告: {path}",
        "rendered_html": "已生成 HTML 报告: {path}",
    },
}


def cli_t(lang: str, key: str, **kwargs: object) -> str:
    resolved = resolve_lang(lang)
    table = CLI_I18N.get(resolved, CLI_I18N["en"])
    template = table.get(key, CLI_I18N["en"][key])
    return template.format(**kwargs)
