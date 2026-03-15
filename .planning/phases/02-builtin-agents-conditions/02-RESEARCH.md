# Phase 2: 内置 Agent + 条件分支 - Research

**Researched:** 2026-03-15
**Domain:** LLMAgent (OpenAI async client) + Jinja2 sandboxed templating + AST-based safe condition evaluator + asyncio DAG parallel execution + RuleAgent + NotifyAgent (httpx webhook)
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**LLM Agent 配置设计**
- Prompt 支持两种方式：内联 `prompt` 和外部文件 `prompt_file`（.j2），二选一
- 变量通过 Jinja2 模板注入，context 来自 SharedState
- 模型在每个 step 的 `params.model` 中指定，无全局默认（每步显式声明）
- 重试策略、fallback 模型、输出格式处理由 Claude 设计

**条件边表达式语法**
- 表达式风格、条件在 YAML 中的位置、条件不满足时的跳过语义由 Claude 设计
- **锁定决策：条件表达式评估出错（如引用不存在的字段）视为执行失败，触发 fail-fast**

**并行执行行为**
- **锁定决策：同层并行节点失败时，等待全部完成（wait-all），不立即取消其他节点**
- **锁定决策：支持可配置并发上限 `max_concurrency`，防止 API 过载**
- 同层全部完成后若有失败的后续层处理策略、结果写入 SharedState 方式由 Claude 设计

**RuleAgent + NotifyAgent 接口**
- 规则匹配语法、通知方式、无匹配默认行为、通知失败处理全部由 Claude 设计

### Claude's Discretion
- LLM 重试策略（次数、退避算法、fallback 模型链）
- LLM 输出格式处理（是否自动解析 JSON、清洗 think 标签等）
- 条件边表达式风格（Python-like vs 简化 DSL）
- 条件边在 YAML 中的位置（depends_on 级别 vs step 级别）
- 条件不满足时的跳过语义（仅当前节点 vs 整条分支）
- 并行失败后续层传播策略
- 并行结果写入 SharedState 方式
- RuleAgent 规则匹配语法（简单条件列表 vs 嵌套 AND/OR）
- RuleAgent 无匹配时默认行为
- NotifyAgent 通知方式（纯 Webhook vs 内置模板）
- NotifyAgent 失败处理策略
- 安全层实现细节（Jinja2 SandboxedEnvironment 配置、LLM 输出清洗管线）

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CORE-02 | 引擎按拓扑排序执行 DAG 节点，同层节点并行执行 | 当前 kahn_sort 已输出平铺顺序；需改为 layer-aware 分组，每层用 asyncio.gather + Semaphore 并发执行 |
| CORE-03 | 条件边支持安全表达式评估（AST 白名单，非 eval），跳过不满足条件的节点 | ast.parse(mode='eval') + 白名单节点类型 + dunder 属性阻断；safe_eval 用受限 namespace 执行；StepSchema 新增 condition 字段 |
| AGNT-02 | LLMAgent 支持 OpenAI 兼容 API（含 Zhipu、DeepSeek 等国内模型，通过 base_url 覆盖） | openai 2.17.0 AsyncOpenAI(base_url=..., api_key=...) 已验证；chat.completions.create 支持任意 base_url |
| AGNT-03 | LLMAgent 支持 Jinja2 模板渲染 prompt，变量从 AgentContext 注入 | jinja2 3.1.6 SandboxedEnvironment + FileSystemLoader；from_string 处理内联；get_template 处理 prompt_file |
| AGNT-04 | RuleAgent 支持 JSON 规则匹配引擎 | 纯 Python dict 操作；规则列表顺序匹配；条件用 safe_eval 共用同一评估器 |
| AGNT-05 | NotifyAgent 支持 Webhook 通知 | httpx 0.28.1 AsyncClient.post；超时配置；失败时 warning 不 fail-fast（可配置） |
| SEC-01 | Jinja2 使用 SandboxedEnvironment，防止 SSTI 注入 | 已验证：SandboxedEnvironment 阻断 `__class__` 等属性访问，抛出 SecurityError |
| SEC-02 | 条件表达式 AST 白名单评估器，只允许比较/逻辑/属性访问操作 | 已验证：白名单 + dunder 阻断 + Call 类型阻断；`__import__`、`open()` 均被拦截 |
| SEC-03 | LLM 输出统一清洗管线（JSON 解析、think 标签剥离、格式修复） | 已验证：re.sub 清除 `<think>...</think>`；markdown fence 剥离；json.loads 尝试解析 |
</phase_requirements>

---

## Summary

Phase 2 在 Phase 1 骨架基础上扩展三个维度：**Agent 能力**（LLM/Rule/Notify）、**执行模式**（串行 → 分层并行）、**安全层**（Jinja2 沙箱 + AST 白名单 + LLM 输出清洗）。

技术核心全部来自已安装依赖：openai 2.17.0（`AsyncOpenAI` 支持 `base_url` 覆盖 + 内置 `max_retries`）、jinja2 3.1.6（`SandboxedEnvironment` 阻断 SSTI）、httpx 0.28.1（`AsyncClient.post` 做 webhook）、Python stdlib 的 `ast` 和 `asyncio`（安全表达式 + 并发控制）。这意味着 **无需新增重量级依赖**，只需在 `pyproject.toml` 补充 `openai` 和 `jinja2`（httpx 已作为 openai 传递依赖存在）。

引擎改造的核心是将当前的 `for step in execution_order` 串行循环，重构为 `for layer in dag_layers` + `asyncio.gather(..., return_exceptions=True)` + `asyncio.Semaphore(max_concurrency)` 的分层并发模式。同层节点失败时 `return_exceptions=True` 保证 wait-all 语义（已锁定决策），失败后在层结果中检查，然后对后续层触发 fail-fast 传播。

**Primary recommendation:** 以 `DAGEngine.run()` 重构为核心，新增 `get_dag_layers()` 函数替代 `kahn_sort` 的平铺输出，三个 Agent 类独立文件注册，安全层工具函数单独封装在 `flowagent/core/security.py`。

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| openai | 2.17.0 (已安装) | LLMAgent 调用 OpenAI 兼容 API | AsyncOpenAI 原生 async，base_url 支持国内厂商，内置 max_retries |
| jinja2 | 3.1.6 (已安装) | Prompt 模板渲染 + SSTI 防护 | SandboxedEnvironment 是业界标准沙箱；FileSystemLoader 处理 .j2 文件 |
| httpx | 0.28.1 (已安装，openai 依赖) | NotifyAgent Webhook POST | 原生 AsyncClient，比 aiohttp 接口更简洁 |
| ast (stdlib) | Python 3.10+ | 条件表达式安全评估 | 无依赖，parse(mode='eval') + walk 白名单检查 |
| asyncio (stdlib) | Python 3.10+ | 分层并发执行 + Semaphore 限流 | gather(return_exceptions=True) 实现 wait-all |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| re (stdlib) | Python 3.10+ | LLM 输出清洗（think 标签、code fence） | SEC-03 清洗管线 |
| pydantic v2 | 2.12.5 (已安装) | StepSchema 新增 condition/prompt_file 字段扩展 | schema 变更时 |
| aiofiles | 23.x (已安装) | Trace 写入（Phase 1 已有，Phase 2 复用） | 异步 .j2 文件读取 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| stdlib ast | simpleeval / asteval | simpleeval 更简洁但需新增依赖；ast 已验证足够，零依赖优先 |
| stdlib ast | Jinja2 条件表达式 | Jinja2 test 语法复杂，与 state 点号访问不自然 |
| httpx | aiohttp | aiohttp 需单独安装；httpx 已作为 openai 传递依赖存在 |
| openai SDK 内置重试 | tenacity | tenacity 功能更强但需新增依赖；openai max_retries=3 已足够 Phase 2 |

**Installation（需补充到 pyproject.toml）:**
```bash
pip install "openai>=1.50" "jinja2>=3.1"
# httpx 已经由 openai 带入，无需显式声明
```

---

## Architecture Patterns

### Recommended Project Structure
```
flowagent/
├── agents/
│   ├── base.py          # AgentContext, AgentResult, BaseAgent（已有）
│   ├── llm.py           # LLMAgent（新增）
│   ├── rule.py          # RuleAgent（新增）
│   └── notify.py        # NotifyAgent（新增）
├── core/
│   ├── engine.py        # DAGEngine 重构（分层并行执行）
│   ├── schema.py        # StepSchema 扩展（condition, prompt_file 字段）
│   ├── state.py         # SharedState（Phase 1 已有，无需改动）
│   ├── registry.py      # AgentRegistry（Phase 1 已有，无需改动）
│   └── security.py      # 新增：is_safe_expr / safe_eval / clean_llm_output
├── observe/
│   └── trace.py         # TraceWriter（Phase 1 已有，无需改动）
└── __init__.py
```

### Pattern 1: DAG 分层并行执行（wait-all + fail-fast 传播）
**What:** 将 kahn_sort 平铺结果改为按拓扑层分组，每层用 asyncio.gather 并发，gather 完成后检查层内是否有失败，有则对后续层触发 fail-fast。
**When to use:** CORE-02，任何有同层并行节点的工作流。

```python
# Source: 已验证（asyncio.gather return_exceptions 模式）
async def _run_layer(
    layer: list[str],
    step_map: dict,
    state: SharedState,
    tracer: TraceWriter,
    workflow_dir: str,
    sem: asyncio.Semaphore,
    skipped: set[str],
) -> tuple[list[str], list[str]]:
    """运行一个 DAG 层，返回 (新失败节点, 新成功节点)。wait-all 语义。"""
    async def run_one(step_id: str) -> AgentResult:
        async with sem:
            step = step_map[step_id]
            agent_cls = registry.get(step.agent)
            ctx = AgentContext(
                step_id=step_id,
                config=step.config,
                state=state,
                workflow_dir=workflow_dir,
            )
            return await agent_cls().run(ctx)

    tasks = {step_id: run_one(step_id) for step_id in layer}
    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    # return_exceptions=True 保证 wait-all：所有任务完成后再检查

    failed_ids, succeeded_ids = [], []
    for step_id, result in zip(tasks.keys(), results):
        if isinstance(result, Exception):
            failed_ids.append(step_id)
        else:
            succeeded_ids.append(step_id)
            if result.output is not None:
                output = result.output if isinstance(result.output, dict) else {"output": result.output}
                await state.set(step_id, output)
    return failed_ids, succeeded_ids
```

```python
# get_dag_layers 替代 kahn_sort 平铺输出
def get_dag_layers(steps: list[StepSchema]) -> list[list[str]]:
    """返回按拓扑层分组的节点 ID 列表，同层可并发执行。"""
    in_degree = {s.id: 0 for s in steps}
    children = {s.id: [] for s in steps}
    for step in steps:
        for dep in step.depends_on:
            in_degree[step.id] += 1
            children[dep].append(step.id)

    layers = []
    ready = sorted(sid for sid, deg in in_degree.items() if deg == 0)
    while ready:
        layers.append(list(ready))
        next_ready = []
        for node in ready:
            for child in children[node]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    next_ready.append(child)
        ready = sorted(next_ready)
    return layers
```

### Pattern 2: AST 白名单安全表达式评估器
**What:** 解析表达式 AST，遍历所有节点类型，不在白名单内则拒绝；额外阻断 dunder 属性访问；用受限 namespace 执行。
**When to use:** CORE-03 / SEC-02，条件边评估 + RuleAgent 规则匹配（复用同一函数）。

```python
# Source: 已验证（本地运行确认）— flowagent/core/security.py
import ast
from typing import Any

_SAFE_AST_NODES = frozenset({
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.Not,
    ast.Compare,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot,
    ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div,
    ast.UnaryOp, ast.USub, ast.UAdd,
    ast.Attribute, ast.Name, ast.Load,
    ast.Constant,
    ast.List, ast.Tuple,
})

def is_safe_expr(expr: str) -> tuple[bool, str | None]:
    """检查表达式是否在 AST 白名单内。返回 (is_safe, reason)。"""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"
    for node in ast.walk(tree):
        if type(node) not in _SAFE_AST_NODES:
            return False, f"Blocked node type: {type(node).__name__}"
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return False, f"Blocked dunder attribute: {node.attr!r}"
    return True, None


def safe_eval(expr: str, context: dict[str, Any]) -> Any:
    """安全执行表达式。非法表达式抛出 ValueError（触发 fail-fast）。"""
    ok, reason = is_safe_expr(expr)
    if not ok:
        raise ValueError(f"Unsafe condition expression '{expr}': {reason}")
    compiled = compile(ast.parse(expr, mode="eval"), "<condition>", "eval")
    return eval(compiled, {"__builtins__": {}}, context)
```

### Pattern 3: LLMAgent 完整实现模式
**What:** AsyncOpenAI 客户端 + Jinja2 SandboxedEnvironment + LLM 输出清洗管线 + 重试（openai 内置）。
**When to use:** AGNT-02, AGNT-03, SEC-01, SEC-03。

```python
# Source: 已验证（openai 2.17.0 + jinja2 3.1.6 本地测试）
# flowagent/agents/llm.py
from __future__ import annotations
from pathlib import Path
from openai import AsyncOpenAI
from jinja2.sandbox import SandboxedEnvironment
from jinja2 import FileSystemLoader
from flowagent.core.registry import register_agent
from flowagent.core.security import clean_llm_output, try_parse_json
from flowagent.agents.base import BaseAgent, AgentContext, AgentResult

@register_agent("llm")
class LLMAgent(BaseAgent):
    async def run(self, ctx: AgentContext) -> AgentResult:
        cfg = ctx.config
        # 1. 构建 Jinja2 环境（安全沙箱）
        env = SandboxedEnvironment(
            loader=FileSystemLoader(ctx.workflow_dir),
            keep_trailing_newline=True,
        )
        # 2. 渲染 prompt
        if "prompt_file" in cfg:
            template = env.get_template(cfg["prompt_file"])
        elif "prompt" in cfg:
            template = env.from_string(cfg["prompt"])
        else:
            raise ValueError(f"Step '{ctx.step_id}' LLMAgent requires 'prompt' or 'prompt_file'")

        # 3. 注入 SharedState 作为模板变量
        rendered = template.render(state=ctx.state, **cfg.get("vars", {}))

        # 4. 调用 OpenAI 兼容 API
        client = AsyncOpenAI(
            api_key=cfg.get("api_key") or _env_api_key(cfg),
            base_url=cfg.get("base_url"),   # 支持 Zhipu/DeepSeek
            max_retries=cfg.get("max_retries", 3),
            timeout=cfg.get("timeout", 60.0),
        )
        response = await client.chat.completions.create(
            model=cfg["model"],             # 每步显式声明（已锁定）
            messages=[{"role": "user", "content": rendered}],
            temperature=cfg.get("temperature", 0.7),
        )
        raw_content = response.choices[0].message.content or ""

        # 5. 输出清洗（SEC-03）
        cleaned = clean_llm_output(raw_content)
        parsed, parse_err = try_parse_json(cleaned)
        output = parsed if parsed is not None else {"output": cleaned}

        return AgentResult(
            output=output,
            status="success",
            raw=raw_content,
            metadata={
                "model": cfg["model"],
                "usage": response.usage.model_dump() if response.usage else {},
            },
        )
```

### Pattern 4: Jinja2 SandboxedEnvironment SSTI 防护
**What:** 用 `SandboxedEnvironment` 替代默认 `Environment`，阻断 `__class__`、`__subclasses__` 等危险属性。
**When to use:** SEC-01，所有模板渲染场景。

```python
# Source: 已验证（本地 jinja2 3.1.6 运行确认）
from jinja2.sandbox import SandboxedEnvironment

# 危险：默认 Environment
# from jinja2 import Environment  # 不要用这个

# 安全：SandboxedEnvironment
env = SandboxedEnvironment(loader=FileSystemLoader(workflow_dir))

# 验证：以下攻击向量在 SandboxedEnvironment 中抛出 SecurityError
# "{{ ().__class__.__bases__[0].__subclasses__() }}"  -> SecurityError
# "{{ config.__class__ }}"                            -> SecurityError
```

### Pattern 5: LLM 输出清洗管线（SEC-03）
```python
# Source: 已验证（本地运行）— flowagent/core/security.py
import re
import json

def clean_llm_output(raw: str) -> str:
    """清洗 LLM 输出：剥离 think 标签和 markdown 代码围栏。"""
    # Step 1: 移除 DeepSeek R1 / 思维链 think 标签
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    # Step 2: 移除 markdown 代码围栏（```json ... ``` 等）
    cleaned = re.sub(r"^```[a-z]*\s*\n?", "", cleaned.strip(), flags=re.MULTILINE)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned.strip(), flags=re.MULTILINE)
    return cleaned.strip()

def try_parse_json(text: str) -> tuple[dict | None, str | None]:
    """尝试解析 JSON。返回 (parsed_dict, error_msg)。"""
    try:
        return json.loads(text), None
    except json.JSONDecodeError as e:
        return None, str(e)
```

### Pattern 6: RuleAgent 规则匹配引擎
**What:** 顺序遍历规则列表，用 safe_eval 评估每条规则的 condition，第一个匹配的规则执行其 action。
**When to use:** AGNT-04。

```python
# flowagent/agents/rule.py — 推荐设计
# YAML 配置示例：
# config:
#   rules:
#     - condition: "state.classify.output == 'high_priority'"
#       action: "escalate"
#       output: {"priority": "high", "route": "escalate"}
#     - condition: "state.classify.score < 0.5"
#       action: "reject"
#       output: {"priority": "low", "route": "reject"}
#   default_action: "normal"
#   default_output: {"priority": "normal", "route": "continue"}

from flowagent.core.security import safe_eval

@register_agent("rule")
class RuleAgent(BaseAgent):
    async def run(self, ctx: AgentContext) -> AgentResult:
        cfg = ctx.config
        rules = cfg.get("rules", [])
        eval_ctx = {"state": ctx.state}

        for rule in rules:
            condition = rule["condition"]
            matched = safe_eval(condition, eval_ctx)  # 失败 -> ValueError -> fail-fast
            if matched:
                return AgentResult(
                    output=rule.get("output", {"action": rule.get("action", "matched")}),
                    status="success",
                    metadata={"matched_condition": condition},
                )

        # 无匹配：使用 default（存在则返回，不存在则 output=None 表示无动作）
        default_output = cfg.get("default_output")
        return AgentResult(
            output=default_output,
            status="success",
            metadata={"matched_condition": None},
        )
```

### Pattern 7: NotifyAgent Webhook 通知
**What:** httpx AsyncClient POST，支持超时配置，失败时默认 warning（可配置为 fail-fast）。
**When to use:** AGNT-05。

```python
# flowagent/agents/notify.py
# YAML 配置示例：
# config:
#   url: "https://hooks.example.com/webhook"
#   payload:
#     text: "Workflow {{ state.step1.output }} completed"
#   headers:
#     Authorization: "Bearer token"
#   timeout: 10.0
#   on_failure: "warn"   # "warn" | "fail"

import httpx
from jinja2.sandbox import SandboxedEnvironment

@register_agent("notify")
class NotifyAgent(BaseAgent):
    async def run(self, ctx: AgentContext) -> AgentResult:
        cfg = ctx.config
        url = cfg["url"]
        on_failure = cfg.get("on_failure", "warn")  # 默认 warning 不 fail

        # 支持 payload 中的 Jinja2 模板（如 Slack message 模板）
        env = SandboxedEnvironment()
        raw_payload = cfg.get("payload", {})
        payload = _render_payload(env, raw_payload, ctx.state)

        try:
            async with httpx.AsyncClient(timeout=cfg.get("timeout", 10.0)) as client:
                resp = await client.post(
                    url,
                    json=payload,
                    headers=cfg.get("headers", {}),
                )
                resp.raise_for_status()
            return AgentResult(
                output={"status_code": resp.status_code, "url": url},
                status="success",
            )
        except Exception as e:
            if on_failure == "fail":
                raise  # 让引擎捕获，触发 fail-fast
            # on_failure == "warn"：返回 success 但记录错误
            return AgentResult(
                output={"error": str(e), "url": url},
                status="success",
                metadata={"webhook_failed": True, "error": str(e)},
            )
```

### Pattern 8: 条件边在 YAML 中的设计（推荐）
**What:** 在 step 级别添加 `condition` 字段（Python-like 表达式），对当前步骤的执行条件求值。条件 False -> 步骤 SKIPPED；评估错误 -> fail-fast（已锁定）。
**When to use:** CORE-03，所有需要条件路由的工作流。

```yaml
# 推荐 YAML 结构：step 级别 condition 字段
steps:
  - id: classify
    agent: llm
    config:
      model: "deepseek-chat"
      prompt: "Classify the input: {{ state.input.text }}"

  - id: escalate
    agent: notify
    depends_on: [classify]
    condition: "state.classify.output == 'high_priority'"  # 新增字段
    config:
      url: "https://hooks.example.com/alert"

  - id: normal_process
    agent: llm
    depends_on: [classify]
    condition: "state.classify.output != 'high_priority'"
    config:
      model: "deepseek-chat"
      prompt: "Process normally: {{ state.classify.output }}"
```

```python
# StepSchema 扩展（schema.py）
class StepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    agent: str
    depends_on: list[str] = Field(default_factory=list)
    condition: str | None = None      # 新增：条件表达式
    prompt: str | None = None         # Phase 1 已有（保留向后兼容）
    prompt_file: str | None = None    # 新增：外部 .j2 文件路径
    config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_prompt_exclusivity(self) -> "StepSchema":
        """prompt 和 prompt_file 互斥。"""
        if self.config.get("prompt") and self.config.get("prompt_file"):
            raise ValueError(
                f"Step '{self.id}': 'prompt' and 'prompt_file' are mutually exclusive"
            )
        return self
```

注意：`prompt` 和 `prompt_file` 目前在 `config` 字典中传递（LLMAgent 读 `ctx.config`），StepSchema 本身不需要在顶层暴露这两个字段——它们已经在 `config: dict` 内。只需要在 StepSchema 顶层新增 `condition: str | None = None`。

### Anti-Patterns to Avoid
- **直接用 `eval()` 评估条件：** 允许任意代码执行，必须用 AST 白名单替代。
- **用默认 `Environment` 渲染用户输入：** 缺少 SSTI 防护，必须用 `SandboxedEnvironment`。
- **`asyncio.gather` 不加 `return_exceptions=True`：** 任一任务失败会立即取消其他任务，违反 wait-all 锁定决策。
- **在 LLMAgent 内直接 `eval(response.choices[0].message.content)`：** LLM 输出不可信，必须过清洗管线后 `json.loads`。
- **同步创建 `httpx.Client`（非 AsyncClient）：** 在 async 上下文中阻塞事件循环。
- **每次 LLM 调用都重建 `AsyncOpenAI` 客户端：** 不复用 HTTP 连接池，应在 Agent 实例或工厂函数级别缓存。
- **引擎 `get_dag_layers` 替换 `kahn_sort` 时丢弃环检测：** `get_dag_layers` 同样需要在最后验证所有节点均已分层（否则说明存在环）。

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| LLM API 重试 | 自定义 try/except 循环 | openai AsyncOpenAI(max_retries=3) | 内置指数退避 + jitter，处理 429/502/503 |
| Jinja2 SSTI 防护 | 手动过滤 `__` 字符串 | SandboxedEnvironment | 过滤容易绕过，沙箱在 AST 级别拦截 |
| HTTP 并发连接管理 | 手动 asyncio.Queue | httpx AsyncClient（连接池内置） | AsyncClient 自动管理连接池和复用 |
| OpenAI token 计数 | 手写 tiktoken 调用 | response.usage（API 返回） | API 返回准确值，无需客户端计算 |
| 条件表达式解析器 | 自定义 DSL parser | stdlib ast.parse(mode='eval') + 白名单 | ast 已充分测试；自定义 parser 边界情况极多 |

**Key insight:** openai SDK 和 jinja2 都包含大量安全/重试逻辑，复现这些逻辑的手工实现会遗漏边界情况（网络 timeout、SSL 错误、jinja2 attribute 访问链）。

---

## Common Pitfalls

### Pitfall 1: asyncio.gather 不加 return_exceptions=True（wait-all 失效）
**What goes wrong:** 默认 `asyncio.gather(*tasks)` 在第一个 task 抛出异常时立即取消其他 tasks，变成 cancel-first 而非 wait-all。
**Why it happens:** asyncio 默认行为如此；开发者容易忽略 `return_exceptions` 参数。
**How to avoid:** 始终使用 `asyncio.gather(*tasks, return_exceptions=True)`，然后手动检查结果列表中的 Exception 实例。
**Warning signs:** 测试时发现部分并行节点没有 trace 记录（被取消了）。

### Pitfall 2: Semaphore 跨层泄漏（max_concurrency 失效）
**What goes wrong:** 在层间复用同一个 Semaphore 实例，但 Semaphore 在某层异常时未正确释放，导致后续层永久阻塞。
**Why it happens:** `async with sem` 正常情况会释放，但若 gather 内部 task 被取消（而非正常 raise），释放可能跳过。
**How to avoid:** 用 `return_exceptions=True`（防止取消传播）；Semaphore 在每次 `run()` 调用时创建，不跨 run 复用。
**Warning signs:** 工作流在第二层挂起，日志显示 gather 未返回。

### Pitfall 3: Jinja2 模板变量注入顺序错误
**What goes wrong:** `template.render(state=ctx.state)` 渲染成功，但模板中 `{{ state.step1.output }}` 在 step1 尚未写入 SharedState 时被访问，导致 AttributeError。
**Why it happens:** DAG 层级设计正确但 state 写入时序与 Jinja2 渲染时序不同步。
**How to avoid:** LLMAgent 在 `run()` 时，state 中已有所有 `depends_on` 的结果（引擎保证）；模板渲染在 `run()` 内部，不提前渲染。
**Warning signs:** AttributeError: `No result for step 'step1'`。

### Pitfall 4: AST 白名单漏掉 List/Tuple 导致 `in` 运算符报错
**What goes wrong:** `"status in ['ok', 'done']"` 是合法条件表达式，但 `ast.List` 不在白名单内被拒绝。
**Why it happens:** 白名单建立时只考虑比较/逻辑操作，遗漏了 `In` 操作数的容器类型。
**How to avoid:** 白名单必须包含 `ast.List` 和 `ast.Tuple`（已验证在研究中）。
**Warning signs:** 合法条件表达式被 `is_safe_expr` 拒绝，reason 为 `Blocked node type: List`。

### Pitfall 5: 条件评估错误与条件为 False 混淆
**What goes wrong:** 开发者将 `safe_eval` 的 `ValueError` 捕获为 False（跳过），实际上这是一个配置错误，应该 fail-fast。
**Why it happens:** 错误处理逻辑不区分"表达式合法但结果为 False"和"表达式本身非法/引用不存在字段"。
**How to avoid:** 引擎层不捕获 `safe_eval` 抛出的 `ValueError`（让它传播到 step 级别 try/except → fail-fast）；只有 `safe_eval` 返回 `False` 时才 SKIP。已锁定决策：条件表达式评估出错 = 执行失败。
**Warning signs:** 工作流静默跳过了本应失败的步骤。

### Pitfall 6: openai AsyncOpenAI 客户端在 async 上下文外创建
**What goes wrong:** 在模块级或 `__init__` 中创建 `AsyncOpenAI` 实例，后续在不同 event loop 中使用时出现 `RuntimeError: Event loop is closed`。
**Why it happens:** httpx AsyncClient 在创建时绑定当前 event loop。
**How to avoid:** 在 `async def run()` 内创建客户端（或使用 async context manager）；或每个 Agent 实例在首次 `run()` 时 lazy 初始化。
**Warning signs:** `RuntimeError: Event loop is closed` 或 `asyncio.exceptions.CancelledError`。

### Pitfall 7: StepSchema extra='forbid' 阻止新 YAML 字段
**What goes wrong:** 在 workflow.yaml 中添加 `condition:` 字段后，加载时 Pydantic 抛出 `ValidationError: Extra inputs are not permitted`。
**Why it happens:** Phase 1 决策 `extra='forbid'`（正确）—— 任何未在 schema 声明的字段都会被拒绝。
**How to avoid:** 在 `StepSchema` 中显式添加 `condition: str | None = None`（不要把它放进 config 字典绕过 schema）。
**Warning signs:** 升级后所有使用 `condition:` 的工作流立即报 ValidationError。

---

## Code Examples

### LLM 输出清洗（完整管线）
```python
# Source: 已验证 /tmp/test_clean.py 运行结果
import re, json

def clean_llm_output(raw: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    cleaned = re.sub(r"^```[a-z]*\s*\n?", "", cleaned.strip(), flags=re.MULTILINE)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned.strip(), flags=re.MULTILINE)
    return cleaned.strip()

# 验证结果：
# '<think>...</think>\n{"result": "ok"}' -> '{"result": "ok"}'  (json=True)
# '```json\n{"score": 0.9}\n```'         -> '{"score": 0.9}'    (json=True)
# 'Plain text response'                  -> 'Plain text response' (json=False)
```

### AsyncOpenAI 带 base_url（国内厂商兼容）
```python
# Source: 已验证 openai 2.17.0 本地运行
from openai import AsyncOpenAI

# DeepSeek
client = AsyncOpenAI(
    api_key="sk-...",
    base_url="https://api.deepseek.com",
    max_retries=3,
    timeout=60.0,
)

# Zhipu GLM
client = AsyncOpenAI(
    api_key="...",
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    max_retries=3,
)

# 调用（通用）
response = await client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": rendered_prompt}],
    temperature=0.7,
)
content = response.choices[0].message.content
```

### Semaphore + asyncio.gather 并发控制
```python
# Source: 已验证 asyncio 本地运行 + WebSearch 确认标准模式
import asyncio

sem = asyncio.Semaphore(max_concurrency)  # e.g., 5

async def bounded(step_id: str) -> AgentResult:
    async with sem:
        return await run_step(step_id)

results = await asyncio.gather(
    *[bounded(sid) for sid in layer],
    return_exceptions=True,   # wait-all 语义
)

failed_ids = [
    sid for sid, r in zip(layer, results)
    if isinstance(r, Exception)
]
```

### Jinja2 SandboxedEnvironment SSTI 防护确认
```python
# Source: 已验证 jinja2 3.1.6 本地运行
from jinja2.sandbox import SandboxedEnvironment
from jinja2 import FileSystemLoader

env = SandboxedEnvironment(loader=FileSystemLoader(workflow_dir))

# 安全渲染
t = env.from_string("Result: {{ state.step1.output }}")
rendered = t.render(state=ctx.state)

# 攻击向量被阻断（抛出 SecurityError，不执行代码）
# env.from_string("{{ ().__class__.__bases__[0].__subclasses__() }}")
# -> SecurityError: access to attribute '__class__' of 'tuple' is unsafe
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| openai<1.0 同步 client | openai>=1.0 AsyncOpenAI | 2023-11 | 原生 async，base_url 支持任意端点 |
| jinja2 Environment（默认） | jinja2 SandboxedEnvironment | jinja2 2.x | SSTI 防护，生产环境必须用 |
| eval() 执行条件 | ast.parse + 白名单 | 安全实践 | 阻断代码注入 |
| asyncio.gather 不加参数 | gather(return_exceptions=True) | asyncio 3.8+ | wait-all 而非 cancel-first |
| requests（同步） | httpx AsyncClient | 2021+ | 原生 async，连接池复用 |

**Deprecated/outdated:**
- `openai.ChatCompletion.create()`（同步，openai<1.0）：已在 openai 1.0 移除，用 `AsyncOpenAI().chat.completions.create()`
- `from jinja2 import Environment`（无沙箱）：用户输入场景中不安全，用 `SandboxedEnvironment`

---

## Design Decisions for Claude's Discretion Areas

以下是针对 CONTEXT.md 中 "Claude's Discretion" 项目的研究建议，供 Planner 直接采纳：

### LLM 重试策略
**推荐：** openai SDK 内置 `max_retries=3`（默认指数退避），Phase 2 不引入 tenacity（避免新依赖）。Fallback 模型链作为 `config.fallback_models: [...]` 列表，在 `max_retries` 耗尽后 `APIError` 时顺序尝试。

### 条件边表达式风格
**推荐：** Python-like 表达式（`state.step1.output == "ok"`），利用 AST 白名单求值。比自定义 DSL 学习成本低，与 SharedState 点号访问天然契合。

### 条件边位置
**推荐：** step 级别 `condition:` 字段（不修改 `depends_on` 格式）。原因：`depends_on` 已有固定含义（声明依赖关系），混入条件会破坏语义；step 级别 condition 更直观，schema 改动最小。

### 条件不满足时的跳过语义
**推荐：** 仅当前节点 SKIPPED（不传播到下游）。原因：下游节点可能有来自其他分支的依赖，或自己有 condition 判断；强制传播会导致复杂的分支合并逻辑。引擎只需在执行前检查当前节点的 condition，False 则记录 SKIPPED 并继续（下游节点如果 depends_on 一个 SKIPPED 节点，则下游也 SKIP，已有 Phase 1 逻辑支持）。

### 并行失败后续层传播策略
**推荐：** 层内有任何失败节点，则该层标记失败，后续所有层全部 SKIP（与 Phase 1 fail-fast 策略一致）。差异：Phase 1 是逐节点检查，Phase 2 是逐层检查。

### 并行结果写入 SharedState
**推荐：** gather 完成后，顺序写入各成功节点的结果（`await state.set(step_id, output)` 在 gather 返回后的 for 循环中执行，不在并发 task 内部写入）。注意：SharedState 已有 asyncio.Lock 保护，并发写入安全；但为简化代码，gather 后顺序写入更清晰。

### RuleAgent 规则匹配语法
**推荐：** 简单条件列表，顺序匹配第一个满足条件的规则（短路语义）。不支持嵌套 AND/OR（complex 场景用多个 step 组合）。无匹配时返回 `default_output`（存在则用，不存在则 output=None）。

### NotifyAgent 失败处理
**推荐：** 默认 `on_failure: "warn"`（记录警告，不 fail workflow）；可配置为 `"fail"` 让 webhook 失败触发 fail-fast。Webhook 超时 10 秒（可配置）。

---

## Open Questions

1. **LLM fallback 模型链的 API key 管理**
   - What we know: 不同厂商的 base_url 和 api_key 不同；config 中 api_key 明文存放
   - What's unclear: Phase 2 是否需要支持从环境变量读取 api_key（`OPENAI_API_KEY`、`DEEPSEEK_API_KEY` 等）
   - Recommendation: 优先读 `config.api_key`，回退到 `os.environ.get("OPENAI_API_KEY")`；openai SDK 已支持自动读取 `OPENAI_API_KEY`，可直接利用

2. **WorkflowSchema 新增 `max_concurrency` 字段的位置**
   - What we know: CONTEXT.md 提到 `config.max_concurrency: 5` 风格
   - What's unclear: 应放在 `WorkflowSchema` 顶层（全局设置）还是 `config` 字典中
   - Recommendation: 放在 `WorkflowSchema` 顶层作为 `max_concurrency: int = 10`（全局并发上限），schema 更清晰；`extra='forbid'` 要求显式声明

3. **条件表达式中对 SharedState 值的类型**
   - What we know: SharedState._StepResult 用 `__getattr__` 返回值或嵌套 _StepResult
   - What's unclear: `safe_eval` 的 context 中 state 是 SharedState 实例，但 `__builtins__: {}` 是否影响 `_StepResult.__getattr__` 正常工作
   - Recommendation: 在测试中验证 `safe_eval("state.step1.output == 'ok'", {"state": state_instance})` 的正常工作；`__builtins__: {}` 只影响 builtin 函数（如 `len`、`print`），不影响对象方法/属性

---

## Sources

### Primary (HIGH confidence)
- openai 2.17.0 本地验证 — AsyncOpenAI params: api_key, base_url, max_retries, timeout
- jinja2 3.1.6 本地验证 — SandboxedEnvironment SSTI 阻断确认（SecurityError）
- Python stdlib ast 本地验证 — is_safe_expr + safe_eval 白名单逻辑验证
- asyncio 本地验证 — gather(return_exceptions=True) wait-all 语义确认
- httpx 0.28.1 本地验证 — AsyncClient 可用性确认
- Phase 1 代码库验证 — DAGEngine, SharedState, AgentContext, StepSchema 现状

### Secondary (MEDIUM confidence)
- [WebSearch: asyncio semaphore pattern 2025](https://superfastpython.com/asyncio-gather-limit-concurrency/) — Semaphore + gather 是 2025 年标准模式，多源验证
- [WebSearch: openai retry exponential backoff](https://platform.openai.com/docs/guides/rate-limits/retrying-with-exponential-backoff) — OpenAI 官方文档确认内置重试
- [WebSearch: httpx async webhook 2025](https://www.python-httpx.org/async/) — AsyncClient.post 模式，官方文档

### Tertiary (LOW confidence)
- notifyAgent `on_failure: "warn"` 设计：基于常见 webhook agent 实践推导，无直接文档来源

---

## Metadata

**Confidence breakdown:**
- Standard Stack: HIGH — 所有依赖已本地安装并验证版本和 API
- Architecture: HIGH — 基于 Phase 1 现有代码扩展，改动点清晰
- Security patterns: HIGH — SandboxedEnvironment 和 AST 白名单均本地验证
- Pitfalls: HIGH — 大多数来自代码验证中发现的实际边界情况
- Design decisions for discretion areas: MEDIUM — 基于合理推导，未有用户确认

**Research date:** 2026-03-15
**Valid until:** 2026-04-15（openai/jinja2 API 稳定，30 天内有效）
