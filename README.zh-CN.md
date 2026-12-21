# CaseToRun

**From test cases to executable workflows.（从测试用例到可执行工作流）**

[English](README.md) | [简体中文](README.zh-CN.md)

CaseToRun 是一个开源的、AI 辅助、测试用例驱动、**以执行证据为基础**的自动化测试工作流框架。它将测试人员编写的自然语言测试用例（XMind、JSON，后续支持 Excel/Markdown）转化为可执行、可重复、可追溯的自动化测试工作流，并输出可信的测试报告。

## 核心特点

1. **AI 与确定性运行时严格分离**：AI 负责用例审查、验收点（AC）拆解、脚本生成与失败归因；脚本生成并审核后，`casetorun run` 支持 **100% 脱离 AI 独立、确定性地重复执行**。
2. **证据优先与反幻觉判定引擎**：
   - 未执行或缺少必需证据的测试，**禁止**标记为 `PASS`；
   - 部分验收点通过仅判 `PARTIAL`，绝不向上伪造为 `PASS`；
   - 严格区分业务断言失败（`FAIL`）、环境阻塞（`BLOCKED`）、脚本异常（`ERROR`）与需求歧义（`NEEDS_CLARIFICATION`）；
   - 重试记录采用追加模式，**绝不覆盖首次失败**，并独立标记 `FLAKY`。
3. **BYO-Agent 零额外 API 成本**：通过 `casetorun init-agent` 一键生成 Claude Code / Codex 原生 Skill 与规范文件，直接复用你已有的 Coding Agent，无需额外购买大模型 API。

## 5 分钟快速体验（无需真机）

```bash
# 1. 创建虚拟环境并安装
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # macOS/Linux: source .venv/bin/activate
pip install -e .

# 2. 初始化工作区
casetorun init

# 3. 使用内置 FakeAdapter 运行完整的 8 大场景中文验证套件
casetorun run --cases examples/sample-cases-zh/sample_cases.json --bindings examples/sample-cases-zh/sample_bindings.json --adapter fake --retries 1 --lang zh-CN
```

运行完成后，可在 `.casetorun/runs/<run_id>/` 查看 `report.json` 与单文件自包含的 `report.html`。

## 常用 CLI 命令

```bash
casetorun init                            # 初始化项目配置
casetorun import cases.xmind              # 导入 XMind / JSON 用例为标准 IR
casetorun check                           # 静态检查 IR、脚本绑定与 Policy Gate 门禁
casetorun preflight --adapter maestro     # 预检 Android / Maestro 环境
casetorun run --adapter maestro           # 执行测试、收集证据并生成报告
casetorun retry --run-id <id> --failed    # 重跑失败项（追加记录，保留首次失败）
casetorun report --run-id <id>            # 重新生成 JSON / HTML 报告
casetorun init-agent --target all         # 生成 Claude Code / Codex Skill 模板
casetorun schema                          # 导出标准 JSON Schema 供 Agent 校验
```

## 文档索引

- [架构设计 (docs/architecture.md)](docs/architecture.md)
- [状态判定与反作弊规范 (docs/verdict-spec.md)](docs/verdict-spec.md)
- [Android + Maestro 接入指南 (docs/maestro-android-guide.md)](docs/maestro-android-guide.md)
- [贡献指南 (CONTRIBUTING.md)](CONTRIBUTING.md)
- [变更日志 (CHANGELOG.md)](CHANGELOG.md)

## 开源协议

本项目基于 [Apache-2.0](LICENSE) 协议开源。
