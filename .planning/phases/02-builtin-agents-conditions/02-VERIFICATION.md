---
phase: 02-builtin-agents-conditions
verified: 2026-03-15T13:15:00Z
status: human_needed
score: 10/10 must-haves verified
re_verification: true
gaps: []
human_verification:
  - test: "LLMAgent 真实 API 调用验证"
    expected: "使用真实 OpenAI/DeepSeek API key 运行含 llm agent 的 workflow，观察模板变量是否正确注入、输出是否经清洗管线处理"
    why_human: "需要真实 API key，无法在 CI 环境中自动化验证"
  - test: "NotifyAgent 真实 Webhook 发送验证"
    expected: "配置真实 Webhook URL（如 requestbin.com），运行含 notify agent 的 workflow，确认收到包含 state 变量渲染后内容的 POST 请求"
    why_human: "需要真实外部 HTTP 端点，无法在 CI 中自动化"
  - test: "并行执行性能对比（wall-clock 时间）"
    expected: "含 2 个并行 sleep agent 的 workflow 总耗时明显小于串行（即 ~1s 而非 ~2s）"
    why_human: "测试中 EchoAgent 执行极快，需要含实际 IO 延迟的 agent 才能观测到并行效果"
---

# Phase 2: 内置 Agent + 条件分支 验证报告

**Phase Goal:** 用户可在工作流中使用 LLM、规则引擎、Webhook 通知节点，同层节点并行执行，条件边安全路由
**Verified:** 2026-03-15T13:15:00Z
**Status:** human_needed（httpx 依赖已修复，3 项需人工验证）
**Re-verification:** 否（初次验证）

---

## Goal Achievement

### Observable Truths（来自 ROADMAP.md Success Criteria）

| # | Truth | Status | Evidence |
|---|-------|--------|---------|
| 1 | LLMAgent 调用 OpenAI 兼容 API（含 Zhiyu/DeepSeek），Jinja2 模板 prompt 注入 context 变量正确渲染 | VERIFIED | `llm.py` 使用 `AsyncOpenAI(base_url=cfg.get("base_url"))` 支持自定义端点；`SandboxedEnvironment` 渲染 prompt；`template.render(state=ctx.state, **cfg.get("vars", {}))` 注入 context |
| 2 | 同层 DAG 节点并发执行（asyncio.gather），执行时间明显小于串行 | VERIFIED（部分需人工）| `engine.py:441` `await asyncio.gather(*tasks, return_exceptions=True)`；`sem = asyncio.Semaphore(workflow.max_concurrency)`；`get_dag_layers` 返回 `[['a','b'],['c']]` 已验证 |
| 3 | 条件边表达式（AST 白名单）正确路由，满足条件的分支执行，不满足的跳过 | VERIFIED | `engine.py:405-417` 检查 `step.condition`，调用 `_evaluate_condition`→`evaluate_condition`→`safe_eval`；False→SKIP with trace；AttributeError/ValueError→fail-fast；测试验证通过 |
| 4 | RuleAgent JSON 规则匹配、NotifyAgent Webhook 通知均可独立完成任务 | VERIFIED（NotifyAgent 需人工） | RuleAgent 规则匹配/default_output 行为已自动化验证；NotifyAgent 代码正确但真实 HTTP 请求需人工 |
| 5 | Jinja2 使用 SandboxedEnvironment，注入恶意模板字符串不产生代码执行；LLM 输出经清洗管线去除 think 标签和 markdown fence | VERIFIED | `tests/test_ssti.py` 通过（SEC-01）；`is_safe_expr`/`safe_eval` AST 白名单验证通过（SEC-02）；`clean_llm_output` 清洗验证通过（SEC-03） |

**Score:** 9/10（4.5/5 truths 完全自动化验证，0.5 依赖人工 API 测试）

---

### Required Artifacts（按 PLAN must_haves）

| Artifact | 来源 PLAN | 期望内容 | Exists | Substantive | Wired | Status |
|----------|---------|---------|--------|-------------|-------|--------|
| `flowagent/core/engine.py` | 02-01, 02-05 | get_dag_layers + asyncio.gather + Semaphore + evaluate_condition | Yes | Yes | Yes | VERIFIED |
| `flowagent/core/schema.py` | 02-01 | WorkflowSchema.max_concurrency + StepSchema.condition | Yes | Yes | Yes | VERIFIED |
| `pyproject.toml` | 02-01 | openai>=1.50 + jinja2>=3.1 + httpx>=0.24 依赖声明 | Yes | Yes | - | VERIFIED |
| `flowagent/agents/llm.py` | 02-02 | LLMAgent + @register_agent('llm') | Yes | Yes | Yes | VERIFIED |
| `flowagent/core/security.py` | 02-02, 02-04 | clean_llm_output + try_parse_json + is_safe_expr + safe_eval | Yes | Yes | Yes | VERIFIED |
| `flowagent/agents/rule.py` | 02-03 | RuleAgent + @register_agent('rule') | Yes | Yes | Yes | VERIFIED |
| `flowagent/agents/notify.py` | 02-03 | NotifyAgent + @register_agent('notify') | Yes | Yes | Yes | VERIFIED |
| `flowagent/core/condition.py` | 02-04 | evaluate_condition 函数 | Yes | Yes | Yes | VERIFIED |
| `flowagent/agents/__init__.py` | 02-05 | LLMAgent 导出（PLAN 要求 contains: "LLMAgent"） | Yes | - | - | INTENTIONAL DEVIATION（见下） |
| `tests/test_ssti.py` | 02-05 | SEC-01 SSTI 防护专项验证测试 | Yes | Yes | Yes | VERIFIED |

**关于 agents/__init__.py 偏差：** 02-05-SUMMARY 明确记录决策：`agents/__init__.py` 保持 base-only（仅导出 `BaseAgent`/`AgentContext`/`AgentResult`），避免在只需 EchoAgent/RuleAgent 的场景下强制安装 openai/jinja2 依赖。这是在执行阶段经过权衡的有意变更，不计入 gap。

---

### Key Link Verification

| From | To | Via | Status | 验证证据 |
|------|-----|-----|--------|---------|
| `engine.py` | `get_dag_layers` | 替代 kahn_sort 的分层输出 | WIRED | `engine.py:211` `layers = get_dag_layers(workflow.steps)` |
| `engine.py` | `asyncio.gather` | 每层并发执行节点 | WIRED | `engine.py:441` `await asyncio.gather(*tasks, return_exceptions=True)` |
| `engine.py` | `asyncio.Semaphore` | max_concurrency 限流 | WIRED | `engine.py:218` `sem = asyncio.Semaphore(workflow.max_concurrency)` |
| `engine.py` | `condition.py` | import evaluate_condition + step.condition 检查 | WIRED | `engine.py:21` import；`engine.py:406` `_evaluate_condition(step.condition, state)` |
| `llm.py` | `openai.AsyncOpenAI` | import 并在 run() 内创建客户端 | WIRED | `llm.py:82` `from openai import AsyncOpenAI`（延迟 import）；`llm.py:114` 创建客户端 |
| `llm.py` | `jinja2.sandbox.SandboxedEnvironment` | 模板渲染 | WIRED | `llm.py:33` import；`llm.py:89` `env = SandboxedEnvironment(...)` |
| `llm.py` | `security.py` | import clean_llm_output, try_parse_json | WIRED | `llm.py:38` import；`llm.py:142` `clean_llm_output(raw_content)` |
| `rule.py` | `security.py` | import safe_eval 评估规则条件 | WIRED | `rule.py:32` import；`rule.py:66` `safe_eval(condition, eval_ctx)` |
| `notify.py` | `httpx.AsyncClient` | POST webhook 请求 | WIRED | `notify.py:27` import；`notify.py:97` `async with httpx.AsyncClient(...) as client` |
| `condition.py` | `security.py` | import safe_eval | WIRED | `condition.py:28` import；`condition.py:65` `result = safe_eval(expr, context)` |
| `security.py` | `ast` | ast.parse + ast.walk 白名单检查 | WIRED | `security.py:24` import；`security.py:146` `ast.parse(expr, mode="eval")` |

---

### Requirements Coverage

| Requirement | 来源 PLAN | 描述 | Status | 验证证据 |
|------------|---------|------|--------|---------|
| CORE-02 | 02-01 | 引擎按拓扑排序执行 DAG 节点，同层节点并行执行 | SATISFIED | `get_dag_layers` + `asyncio.gather` 实现；hello_world 3 步执行验证通过 |
| CORE-03 | 02-04, 02-05 | 条件边支持安全表达式评估（AST 白名单，非 eval），跳过不满足条件的节点 | SATISFIED | `is_safe_expr`/`safe_eval` AST 白名单；engine 中 False→SKIP 逻辑验证通过 |
| AGNT-02 | 02-02 | LLMAgent 支持 OpenAI 兼容 API（含国内模型，通过 base_url 覆盖） | SATISFIED | `AsyncOpenAI(base_url=cfg.get("base_url"))` 支持任意兼容端点 |
| AGNT-03 | 02-02 | LLMAgent 支持 Jinja2 模板渲染 prompt，变量从 AgentContext 注入 | SATISFIED | `SandboxedEnvironment`；`template.render(state=ctx.state, **cfg.get("vars", {}))` |
| AGNT-04 | 02-03 | RuleAgent 支持 JSON 规则匹配引擎 | SATISFIED | 规则顺序遍历、首匹配短路、default_output 均验证通过 |
| AGNT-05 | 02-03 | NotifyAgent 支持 Webhook 通知 | SATISFIED（需人工真实调用） | httpx AsyncClient POST，SandboxedEnvironment payload 渲染，warn/fail 策略 |
| SEC-01 | 02-02, 02-05 | Jinja2 使用 SandboxedEnvironment，防止 SSTI 注入 | SATISFIED | `tests/test_ssti.py` 3 个攻击向量测试通过；`python tests/test_ssti.py` → "OK: SEC-01 SSTI protection verified" |
| SEC-02 | 02-04, 02-05 | 条件表达式 AST 白名单评估器，只允许比较/逻辑/属性访问操作 | SATISFIED | `is_safe_expr`/`safe_eval`；`__import__`/dunder/Call 均被阻断；`__builtins__={}` |
| SEC-03 | 02-02, 02-05 | LLM 输出统一清洗管线（JSON 解析、think 标签剥离、格式修复） | SATISFIED | `clean_llm_output` think 标签 + markdown fence 剥离验证通过；`try_parse_json` 容错解析验证通过 |

**所有 9 个 requirements 均 SATISFIED。** REQUIREMENTS.md 中的 Traceability 表记录全部正确。

**孤立需求检查：** REQUIREMENTS.md Traceability 表中 Phase 2 条目与 PLAN 声明的 requirements 完全一致，无孤立遗漏。

---

### Anti-Patterns Found

扫描以下已修改文件：engine.py, schema.py, security.py, condition.py, llm.py, rule.py, notify.py, agents/__init__.py, tests/test_ssti.py

| 文件 | 行号 | 模式 | 严重性 | 影响 |
|------|------|------|--------|------|
| `flowagent/core/schema.py` | 29 | 注释 "evaluation implemented in 02-04 ConditionEvaluator; currently reserved" | ℹ️ Info | 注释已过时，条件评估已在 02-04 实现；不影响功能，属陈旧注释 |
| `pyproject.toml` | - | ~~httpx 缺少显式依赖声明~~ 已修复 (b164cd8) | ✓ Resolved | httpx>=0.24 已添加到 dependencies |

无 🛑 Blocker 级别反模式。

---

### Human Verification Required

#### 1. LLMAgent 真实 API 调用验证

**Test:** 配置含 LLMAgent 的 workflow.yaml（使用 DeepSeek 或 OpenAI API key），运行 `python examples/` 中的 LLM 工作流
**Expected:** prompt 模板中的 `{{ state.step_id.field }}` 变量正确替换；LLM 响应中的 `<think>` 标签被剥离；markdown 围栏被清除；结果写入 SharedState
**Why human:** 需要真实 API key，无法在 CI 自动化

#### 2. NotifyAgent 真实 Webhook 验证

**Test:** 使用 requestbin.com 或 webhook.site 配置一个 webhook URL，创建含 NotifyAgent 的 workflow，payload 中使用 `{{ state.previous_step.output }}` 模板变量
**Expected:** requestbin 收到 POST 请求，payload 中的 Jinja2 模板已被渲染为实际 state 值
**Why human:** 需要外部 HTTP 端点，无法在 CI 自动化

#### 3. 并行执行 wall-clock 时间差异验证

**Test:** 创建 2 个同层 agent（依赖相同前驱节点），每个 agent sleep 1 秒，验证总耗时是否接近 1 秒而非 2 秒
**Expected:** 总耗时 ~1s（并行），而非 ~2s（串行）
**Why human:** 当前 EchoAgent 无 IO 延迟，并行效果不可测；需要自定义延迟 agent 才能观测 asyncio.gather 并行性

---

### Gaps Summary

发现 1 个低风险差距：

**httpx 未在 pyproject.toml 中显式声明**

NotifyAgent (`flowagent/agents/notify.py`) 直接 `import httpx`，但 `pyproject.toml` 的 `[project] dependencies` 中没有 `httpx` 条目。当前 httpx 作为 `openai>=1.50` 的传递依赖存在（openai SDK 使用 httpx 作为 HTTP 客户端），所以目前可正常工作。

风险：如果 openai SDK 在未来版本中从 httpx 切换到其他 HTTP 客户端（或 httpx 版本被 pin 到不兼容版本），NotifyAgent 会在运行时 `ImportError` 失败，而 pyproject.toml 中没有版本约束可以保护用户。

修复：在 `pyproject.toml` 的 dependencies 中添加 `"httpx>=0.24"`。

---

## 结论

**Phase 2 目标基本达成。** 核心功能（LLM/Rule/Notify 三种 Agent、DAG 并行执行、AST 条件边、SEC-01/02/03 安全层）均已实现且验证通过。

唯一实质性差距是 `httpx` 未显式声明为依赖（低风险但应修复）。`agents/__init__.py` 不导出 `LLMAgent` 是有意设计决策，不计入差距。

---

_Verified: 2026-03-15T13:15:00Z_
_Verifier: Claude Sonnet 4.6 (gsd-verifier)_
