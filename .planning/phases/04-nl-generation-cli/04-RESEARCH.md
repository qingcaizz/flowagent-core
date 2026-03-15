# Phase 4: 自然语言生成 + CLI - Research

**Researched:** 2026-03-15
**Domain:** LLM 结构化输出生成 + Python CLI（Typer + Rich）
**Confidence:** HIGH

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| GEN-01 | 用户用自然语言描述业务场景，LLM 自动生成合法的 workflow.yaml | LLM few-shot + system prompt + YAML 后处理管线 |
| GEN-02 | 生成器使用 few-shot 示例 + Pydantic Schema 描述引导 LLM 输出 | WorkflowSchema.model_json_schema() + 内嵌 few-shot 示例块 |
| GEN-03 | 生成的 YAML 必须通过 Schema 验证，不合法时自动重试修复 | validate → error → error-feedback retry 模式（最多 3 次） |
| GEN-04 | 同时生成 prompt 模板文件和 config 配置 | 脚手架目录结构：workflow.yaml + prompts/*.j2 + config.yaml |
| CLI-01 | `flowagent new` 通过 Rich 交互引导创建工作流项目 | typer.prompt() + Rich.Confirm + 步骤向导 |
| CLI-02 | `flowagent run <workflow.yaml>` 执行工作流 | Typer argument + asyncio.run(DAGEngine.run()) |
| CLI-03 | `flowagent validate <workflow.yaml>` 校验配置合法性 | load_workflow() 包装 + Rich 错误面板输出 |
</phase_requirements>

---

## Summary

Phase 4 需要完成两个正交子系统：**自然语言 → YAML 生成器**（GEN-01~04）和 **CLI 命令接口**（CLI-01~03）。两者通过 `flowagent new` 命令在用户层面衔接——`new` 向导完成交互收集后，调用生成器生成项目骨架，最终用户用 `run`/`validate` 操作这些文件。

生成器的核心设计已由技术栈决策固定：AsyncOpenAI + Jinja2 SandboxedEnvironment（与 LLMAgent 完全一致）。关键难点在于**引导 LLM 输出合法 YAML**，以及**不合法时如何修复重试**。已有生产验证的模式是：system prompt 嵌入 `WorkflowSchema.model_json_schema()` + few-shot 示例 + 错误反馈重试（把上次的 YAML 和 ValidationError 一起喂给 LLM 让它自我修正）。

CLI 子系统基于项目决策（Typer + Rich），版本已锁定（Typer 0.24.1，Rich 14.3.3）。Typer 0.12+ 内置 Rich 依赖，两者深度集成：`typer.prompt()` / `typer.confirm()` 处理基础交互，`rich.console.Console` / `rich.progress.Progress` 处理执行过程展示，`rich.panel.Panel` / `rich.table.Table` 处理结果展示。

**Primary recommendation:** 生成器实现为独立的 `flowagent/generator/` 模块，CLI 实现为 `flowagent/cli/` 入口；生成器使用"schema injection + few-shot + error-feedback retry"三层策略，CLI 命令使用 `@app.command()` + `typer.prompt()` + `rich.console.Console` 组合模式。

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Typer | 0.24.1 (已安装) | CLI 框架，@app.command() 注册命令，type hint 驱动参数解析 | 项目决策锁定；与 FastAPI 同作者，风格一致；自动包含 Rich 依赖 |
| Rich | 14.3.3 (已安装) | 终端 UI：Console、Panel、Table、Progress、Prompt | 项目决策锁定；Typer 内置依赖，已存在于 engine.py |
| AsyncOpenAI | openai 2.17.0 (已安装) | LLM API 调用（生成器复用 LLMAgent 相同客户端） | 与现有 LLMAgent 实现保持一致 |
| Pydantic v2 | 2.12.5 (已安装) | WorkflowSchema.model_json_schema() 导出 schema 注入 prompt | 现有 schema 层已稳定，直接复用 |
| ruamel.yaml | 已在 pyproject.toml 列出 | YAML 输出写入，保留注释，格式友好 | 项目决策锁定（替代 PyYAML） |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pathlib.Path | stdlib | 项目骨架文件路径操作 | `flowagent new` 创建目录结构 |
| asyncio | stdlib | DAGEngine.run() 异步执行入口 | `flowagent run` 调用时 asyncio.run() 包装 |
| json | stdlib | model_json_schema() 序列化为字符串注入 prompt | GEN-02 schema 描述生成 |
| re | stdlib | clean_llm_output() 已有实现（剥离 think/fence） | GEN-01 LLM 输出清洗（复用 security.py） |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Typer | Click | Click 更低级，无 type hint 驱动；Typer 已锁定 |
| Typer | argparse | 标准库但代码冗长；不用 |
| AsyncOpenAI 直调 | Instructor 库 | Instructor 支持 Pydantic response_model 自动重试，但引入新依赖；YAML 输出本质是字符串不是 JSON，需自定义处理，手写重试更简洁 |
| ruamel.yaml | PyYAML | PyYAML 丢失注释；项目已决策用 ruamel.yaml |

**Installation:**
```bash
# 所有依赖已在 pyproject.toml 中，无需新增
pip install -e ".[dev]"
# 如 ruamel.yaml 未安装：
pip install ruamel.yaml
```

---

## Architecture Patterns

### Recommended Project Structure

```
flowagent/
├── cli/
│   ├── __init__.py
│   └── main.py          # Typer app + 三个命令: new / run / validate
├── generator/
│   ├── __init__.py
│   ├── generator.py     # WorkflowGenerator 类（LLM 调用 + 重试）
│   ├── prompts.py       # system prompt 模板 + few-shot 示例字符串
│   └── scaffold.py      # 项目骨架文件生成（目录 + prompts/ + config.yaml）
```

生成的项目骨架结构（`flowagent new` 产物）：

```
<project_name>/
├── workflow.yaml          # LLM 生成的主配置（通过 Schema 验证）
├── prompts/
│   └── step_<n>.j2        # 每个 LLM 步骤的 Jinja2 prompt 模板
└── config.yaml            # 全局 LLM 配置（model、api_key、base_url）
```

### Pattern 1: Schema Injection + Few-Shot System Prompt

**What:** 将 `WorkflowSchema.model_json_schema()` 序列化后嵌入 system prompt，附带 2~3 个完整的 few-shot 示例，指导 LLM 输出符合 schema 的 YAML 字符串。

**When to use:** GEN-01 / GEN-02 实现时

```python
# Source: Pydantic v2 docs + project schema.py 已有实现
import json
from flowagent.core.schema import WorkflowSchema

def build_system_prompt() -> str:
    schema_json = json.dumps(WorkflowSchema.model_json_schema(), indent=2, ensure_ascii=False)
    return f"""你是一个工作流配置生成专家。
根据用户的自然语言描述，生成合法的 workflow.yaml 配置文件内容。

## 输出要求
- 只输出 YAML 内容，不加任何解释文字
- 必须符合以下 JSON Schema（字段名、类型、必填项均须遵守）：

```json
{schema_json}
```

## 示例

### 示例 1：文章摘要工作流
```yaml
name: article_summarizer
version: "1.0"
steps:
  - id: fetch
    agent: llm
    config:
      model: gpt-4o
      prompt: "请从以下 URL 获取文章内容：{{{{ url }}}}"
  - id: summarize
    agent: llm
    depends_on: [fetch]
    config:
      model: gpt-4o
      prompt: "请对以下内容进行摘要：\\n{{{{ state.fetch.output }}}}"
```
"""
```

### Pattern 2: Error-Feedback Retry 重试修复

**What:** 第一次生成失败后，把原始 YAML + ValidationError 错误信息追加进对话，让 LLM 自我修正。最多重试 MAX_RETRIES 次（推荐 3 次）。

**When to use:** GEN-03 实现时

```python
# Source: 参考 apxml.com 错误反馈重试模式 + 项目现有 clean_llm_output 实现
from flowagent.core.security import clean_llm_output
from flowagent.core.schema import WorkflowSchema, format_validation_error
from pydantic import ValidationError
import yaml

MAX_RETRIES = 3

async def generate_with_retry(client, user_description: str, system_prompt: str) -> WorkflowSchema:
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_description},
    ]
    last_error = None
    for attempt in range(MAX_RETRIES):
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            temperature=0.2,  # 低温度提升结构稳定性
        )
        raw = response.choices[0].message.content or ""
        cleaned = clean_llm_output(raw)  # 复用 security.py 已有实现

        try:
            data = yaml.safe_load(cleaned)
            return WorkflowSchema.model_validate(data)
        except (yaml.YAMLError, ValidationError) as e:
            last_error = format_validation_error(e) if isinstance(e, ValidationError) else str(e)
            # 错误反馈：把失败的输出 + 错误信息追加到对话
            messages.append({"role": "assistant", "content": raw})
            messages.append({
                "role": "user",
                "content": f"上面的 YAML 有以下错误，请修正：\n{last_error}\n只输出修正后的 YAML，不加说明。",
            })

    raise ValueError(f"经过 {MAX_RETRIES} 次重试仍无法生成合法配置。最后一次错误：\n{last_error}")
```

### Pattern 3: Typer 命令结构

**What:** 三个子命令（new / run / validate）注册在同一个 Typer app，使用 `@app.command()` 装饰器。

**When to use:** CLI-01 / CLI-02 / CLI-03 实现时

```python
# Source: Typer 官方文档 commands/ + options/prompt/
import typer
from rich.console import Console
from rich.panel import Panel

app = typer.Typer(help="FlowAgent — YAML-driven multi-agent workflow engine")
console = Console()

@app.command()
def new():
    """交互引导创建工作流项目"""
    name = typer.prompt("项目名称")
    description = typer.prompt("用自然语言描述你的工作流")
    model = typer.prompt("使用的模型", default="gpt-4o")
    confirmed = typer.confirm(f"确认生成项目 '{name}'？", default=True)
    if not confirmed:
        raise typer.Abort()
    # ... 调用 generator + scaffold

@app.command()
def run(workflow: str = typer.Argument(..., help="workflow.yaml 路径")):
    """执行工作流"""
    ...

@app.command()
def validate(workflow: str = typer.Argument(..., help="workflow.yaml 路径")):
    """校验 workflow.yaml 合法性"""
    ...
```

### Pattern 4: Rich 进度展示与结果展示

**What:** `flowagent run` 执行时使用 `console.status()` 显示 spinner；验证结果使用 `Panel` 展示。

```python
# Source: Rich 官方文档 + engine.py 已有 Console 实例
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

# 执行时 spinner
with console.status("[bold green]正在执行工作流..."):
    result = asyncio.run(engine.run(workflow))

# 验证成功
console.print(Panel("[green]✓ workflow.yaml 验证通过", title="validate"))

# 验证失败
console.print(Panel(f"[red]{error_msg}", title="[red]validate 失败", border_style="red"))
```

### Anti-Patterns to Avoid

- **不要让 LLM 直接输出 JSON 再转 YAML:** YAML 比 JSON 更适合作为 LLM 输出目标，multi-line string 处理更自然；让 LLM 直接输出 YAML 字符串，再用 yaml.safe_load 解析。
- **不要在 system prompt 里提供超过 3 个 few-shot 示例:** 示例过多会接近 context limit，且模式重复会让 LLM 过拟合到示例格式，泛化性降低。
- **不要用 print() 替代 Rich Console:** engine.py 已有 `console = Console()` 实例，CLI 复用同一实例或在 cli/main.py 中创建独立实例，不要混用 print()。
- **不要用 asyncio.get_event_loop().run_until_complete():** Python 3.10+ 已废弃，统一用 `asyncio.run()`。
- **不要在 `flowagent new` 向导里用 Annotated + Option(prompt=True) 替代 typer.prompt():** 向导场景需要动态控制提示顺序和条件分支，typer.prompt() 更灵活。

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| CLI 参数解析 | 手写 sys.argv 解析 | Typer @app.command() | 类型校验、帮助文档、--help 自动生成 |
| LLM 输出清洗（剥离 think/fence）| 重新实现 | `flowagent.core.security.clean_llm_output` | 已有实现，经过测试 |
| Pydantic 错误格式化 | 手动拼 error string | `flowagent.core.schema.format_validation_error` | 已有实现，输出中文友好格式 |
| YAML 反序列化 + Schema 验证 | 手写 yaml + dict 检查 | `load_workflow()` | 已有实现，包含完整 ValidationError 处理 |
| 终端进度展示 | time.sleep + print | `rich.console.Console.status()` | 原生 spinner，无竞态问题 |
| YAML 写入（保留注释） | 手写字符串拼接 | ruamel.yaml CommentedMap | 格式对齐、注释、缩进完全自动化 |

**Key insight:** Phase 4 的大部分基础设施已在 Phase 1-3 中实现（schema、security、engine）。生成器本质上是一个特殊的 LLM 调用流程，与 LLMAgent 使用相同的 AsyncOpenAI + clean_llm_output 模式，主要新增逻辑是 schema 注入和错误重试。

---

## Common Pitfalls

### Pitfall 1: LLM 输出 YAML 时混入 markdown fence 或 think 标签
**What goes wrong:** LLM 在 YAML 前后加 ` ```yaml ` 代码块或 `<think>` 标签，导致 yaml.safe_load 解析失败
**Why it happens:** 大多数模型被训练成在 code block 里输出代码
**How to avoid:** system prompt 明确写"只输出 YAML 内容，不加任何解释文字和代码块标记"；调用 `clean_llm_output()` 剥离（已有实现）
**Warning signs:** yaml.YAMLError 出现在第 1 行，内容以 ` ``` ` 开头

### Pitfall 2: 重试时未带上历史对话上下文
**What goes wrong:** 每次重试都发新的 user message，LLM 不知道之前的错误，容易重复犯同样错误
**Why it happens:** 误把重试实现为"重新调用"而非"继续对话"
**How to avoid:** 用 messages list 追加 assistant 上次输出 + user 错误反馈，保持对话连续性（见 Pattern 2）
**Warning signs:** 三次重试的输出几乎相同，都犯同一个 schema 错误

### Pitfall 3: `flowagent run` 在 Windows 上 asyncio.run() 失败
**What goes wrong:** Windows 默认的 ProactorEventLoop 与 AsyncOpenAI 有兼容性问题
**Why it happens:** Python 3.8+ Windows 上默认 event loop 是 ProactorEventLoop
**How to avoid:** 在 CLI 入口处设置 `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` 或用 `asyncio.run()` + Python 3.12+（已修复大部分问题）
**Warning signs:** `NotImplementedError` 或 `RuntimeError: Event loop is closed`

### Pitfall 4: LLM 生成的 YAML 中 Jinja2 模板变量双括号被 YAML 解析器误处理
**What goes wrong:** 生成的 prompt 模板文件中 `{{ state.step1.output }}` 里的 `{` 被 YAML 解析为映射起始符
**Why it happens:** YAML flow mapping 语法与 Jinja2 模板语法冲突
**How to avoid:** 在 YAML 中对 prompt 字段使用 block scalar（`|` 或 `>`），避免 flow mapping 解析歧义；在 few-shot 示例里展示正确用法
**Warning signs:** yaml.scanner.ScannerError 指向包含 `{{` 的行

### Pitfall 5: `flowagent new` 向导生成文件时路径冲突（项目目录已存在）
**What goes wrong:** 项目目录已存在时覆盖写入导致数据丢失
**Why it happens:** 生成器未检查目标目录
**How to avoid:** scaffold.py 在创建前检查目录是否存在，若存在则询问用户（typer.confirm）是否覆盖
**Warning signs:** 用户报告文件被意外覆盖

### Pitfall 6: Pydantic model_json_schema() 输出过大超过 LLM context
**What goes wrong:** schema_json 字符串过长，加上 few-shot 示例后超过 LLM 上下文窗口限制（8k/16k）
**Why it happens:** Pydantic schema 包含大量 $defs 和 description 字段
**How to avoid:** 只注入关键字段描述而非完整 JSON Schema；或使用精简的自然语言描述替代 JSON Schema，附带完整 few-shot 示例让 LLM 归纳规律
**Warning signs:** LLM 返回截断响应或 token limit exceeded 错误

---

## Code Examples

Verified patterns from official sources:

### WorkflowSchema JSON Schema 导出（用于 prompt 注入）

```python
# Source: Pydantic v2 docs - https://docs.pydantic.dev/latest/concepts/json_schema/
import json
from flowagent.core.schema import WorkflowSchema

schema = WorkflowSchema.model_json_schema()
schema_str = json.dumps(schema, indent=2, ensure_ascii=False)
# schema_str 直接嵌入 system prompt 字符串
```

### Typer 命令注册（支持三个子命令）

```python
# Source: Typer 官方文档 https://typer.tiangolo.com/tutorial/commands/
import typer
app = typer.Typer()

@app.command()
def new(): ...

@app.command()
def run(workflow: str = typer.Argument(...)): ...

@app.command()
def validate(workflow: str = typer.Argument(...)): ...

if __name__ == "__main__":
    app()
```

### Rich Console Status Spinner

```python
# Source: Rich 已在 engine.py 中使用 (Console import)
from rich.console import Console
import asyncio

console = Console()

with console.status("[bold green]正在生成工作流配置..."):
    result = asyncio.run(some_async_function())
```

### ruamel.yaml 写出带注释的 YAML

```python
# Source: ruamel.yaml 官方文档 + deepwiki.com/commx/ruamel-yaml comment handling
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

yaml = YAML()
yaml.default_flow_style = False
yaml.indent(mapping=2, sequence=4, offset=2)

data = CommentedMap({
    "name": "my_workflow",
    "version": "1.0",
    "steps": []
})
data.yaml_add_eol_comment("工作流名称", "name")

with open("workflow.yaml", "w", encoding="utf-8") as f:
    yaml.dump(data, f)
```

### typer.prompt + typer.confirm 向导

```python
# Source: Typer 官方文档 https://typer.tiangolo.com/tutorial/prompt/ (verified via WebSearch)
import typer

name = typer.prompt("项目名称")
description = typer.prompt("工作流描述（自然语言）")
model = typer.prompt("LLM 模型", default="gpt-4o")
confirmed = typer.confirm(f"确认创建项目 '{name}'？", default=True)
if not confirmed:
    raise typer.Abort()
```

### validate 命令（复用 load_workflow）

```python
# Source: 基于 flowagent/core/schema.py load_workflow 已有实现
import typer
from rich.console import Console
from rich.panel import Panel
from flowagent.core.schema import load_workflow

console = Console()

@app.command()
def validate(workflow: str = typer.Argument(..., help="workflow.yaml 路径")):
    """校验 workflow.yaml 合法性"""
    try:
        schema = load_workflow(workflow)
        step_count = len(schema.steps)
        console.print(Panel(
            f"[green]验证通过[/green]\n步骤数：{step_count}",
            title="flowagent validate",
        ))
    except (FileNotFoundError, ValueError) as e:
        console.print(Panel(str(e), title="[red]验证失败", border_style="red"))
        raise typer.Exit(code=1)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| argparse 手写 CLI | Typer type hint 驱动 | 2019-2022 | 大幅减少 boilerplate，自动 --help |
| print() 彩色输出 | Rich Console | 2020+ | 原生 markup、Panel、Table，无需手动 ANSI |
| LLM 输出 JSON 再转 YAML | 直接让 LLM 输出 YAML | 2023+ | YAML 对 multi-line string 更友好，减少转义问题 |
| 不验证 LLM 输出直接使用 | Pydantic schema 验证 + 重试 | 2024+ | 可靠性从"有时能用"到"几乎总能用" |
| PyYAML 读写 | ruamel.yaml 保留注释 | 项目决策 | 热加载场景注释不丢失，生成的 config 更可读 |

**Deprecated/outdated:**
- `asyncio.get_event_loop().run_until_complete()`: Python 3.10+ 已废弃，用 `asyncio.run()`
- `click.prompt()` 直接使用: 项目已选 Typer，用 `typer.prompt()` 保持一致性

---

## Open Questions

1. **GEN-01 温度参数如何设置**
   - What we know: 低温度（0.1~0.3）提升结构稳定性，但降低创意多样性
   - What's unclear: 对于 workflow.yaml 生成，用户更在意"正确"还是"多样"
   - Recommendation: 默认 temperature=0.2，允许通过 config.yaml 覆盖

2. **`flowagent run` 是否需要显示实时步骤进度**
   - What we know: DAGEngine 目前通过 Rich Console 打印执行日志（engine.py 中已有 console = Console()）
   - What's unclear: CLI run 命令是否需要在 engine 外额外封装进度条，还是复用 engine 内部的 console 输出
   - Recommendation: Phase 4 复用 engine 现有输出，不额外包装进度条（避免重复实现）

3. **GEN-04 同时生成 prompt 模板文件的粒度**
   - What we know: 需要为每个 llm agent 步骤生成 .j2 文件
   - What's unclear: 是为所有 agent 类型生成模板，还是只为 agent=llm 的步骤生成
   - Recommendation: 只为 agent="llm" 的步骤生成 prompts/{step_id}.j2，rule/notify 步骤无需模板文件

---

## Sources

### Primary (HIGH confidence)
- `flowagent/core/schema.py` — WorkflowSchema、StepSchema、load_workflow、format_validation_error 已有实现
- `flowagent/core/security.py` — clean_llm_output、try_parse_json 已有实现（直接复用）
- `flowagent/agents/llm.py` — AsyncOpenAI + Jinja2 SandboxedEnvironment 模式（生成器复用相同模式）
- `flowagent/core/engine.py` — Rich Console 已有实例，run 命令复用模式
- `pyproject.toml` — 确认 Typer 0.24.1、Rich 14.3.3、openai 2.17.0、pydantic 2.12.5 已安装

### Secondary (MEDIUM confidence)
- [Pydantic docs - JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/) — model_json_schema() API 确认
- [Pydantic - How to Use Pydantic for LLMs](https://pydantic.dev/articles/llm-intro) — schema 注入 LLM prompt 模式
- [Typer docs - Commands](https://typer.tiangolo.com/tutorial/commands/) — @app.command() 子命令注册
- [Typer docs - Options Prompt](https://typer.tiangolo.com/tutorial/options/prompt/) — typer.prompt() / typer.confirm() API
- [ruamel.yaml DeepWiki - Comment Handling](https://deepwiki.com/commx/ruamel-yaml/2.3-comment-handling) — yaml_add_eol_comment 用法

### Tertiary (LOW confidence)
- [apxml.com - Handling Parsing Errors](https://apxml.com/courses/prompt-engineering-llm-application-development/chapter-7-output-parsing-validation-reliability/handling-parsing-errors) — 错误反馈重试策略（未直接验证代码，但与多源一致）
- [OpenAI Structured Outputs Guide 2026](https://www.digitalapplied.com/blog/openai-structured-outputs-complete-guide) — temperature=0.2 低温度提升结构稳定性（社区共识）

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — 所有库版本通过 pip show 实测确认，schema/security/engine 代码直接读取
- Architecture: HIGH — 生成器模式复用现有 LLMAgent 相同结构，无新技术引入
- Pitfalls: MEDIUM — Pitfall 1~3 来自多源交叉验证，Pitfall 4~6 基于对现有代码的分析推断

**Research date:** 2026-03-15
**Valid until:** 2026-04-15（Typer/Rich 为稳定库，30 天内不会有破坏性变更）
