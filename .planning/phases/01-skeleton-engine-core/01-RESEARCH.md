# Phase 1: 骨架与引擎核心 - Research

**Researched:** 2026-03-15
**Domain:** Python workflow engine — Pydantic v2 schema, asyncio DAG execution, agent registry, observability trace
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**YAML Schema 设计**
- 扁平声明式结构：所有节点在 steps 列表中平铺，通过 depends_on 声明依赖（类 GitHub Actions 风格）
- Prompt 模板通过相对路径引用外部文件（相对于 workflow.yaml 所在目录），如 `prompt: prompts/classify.txt`
- 每个节点支持 `config` 字段进行内联自定义配置（model、temperature 等参数直接写在 YAML 中）

**开发者注册 API**
- 同时支持装饰器注册和显式注册两种方式
- 装饰器为主要推荐方式：`@register_agent('name')` 装饰类自动注册到全局注册表
- 显式注册为补充：`registry.register('name', AgentClass)` 适用于动态注册场景

**执行反馈体验**
- 节点失败时内联展示完整错误信息：错误类型、输入数据摘要、Traceback 路径（不需要用户去翻日志文件）
- 失败策略：fail-fast — 一个节点失败立即停止整个工作流，下游节点标记为 skipped

### Claude's Discretion
- Agent 类型字段命名方式（简短别名 vs 完整类名）
- 校验策略（严格模式 vs 智能默认值）
- 模块发现机制（约定目录 vs 配置指定）
- BaseAgent run() 接口签名设计
- 日志输出风格（结构化 vs Rich 富文本）
- 执行完成后是否展示总结报告
- Trace 文件存储位置和组织方式
- stepN.json 中 LLM 原始返回内容的处理策略

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CORE-01 | 用户可通过 workflow.yaml 定义完整的多 Agent 工作流（agents、nodes、edges、settings） | PyYAML + Pydantic v2 BaseModel schema 验证，扁平 steps 列表 + depends_on 结构 |
| CORE-04 | SharedState 提供点号路径访问（state.step1.data），Agent 间通过 state 共享数据 | Python __getattr__/__setattr__ 实现点号动态访问，asyncio.Lock 保护并发写入 |
| CORE-05 | Pydantic v2 Schema 验证 workflow.yaml，非法配置给出清晰错误信息 | Pydantic v2 ValidationError.errors() 提供结构化错误位置和消息，loc_to_dot_sep 转换为用户友好格式 |
| CORE-06 | Agent 注册表支持装饰器注册和 importlib 动态加载 | 装饰器 @register_agent 模式 + importlib.import_module 动态加载，pkgutil.iter_modules 发现约定目录 |
| AGNT-01 | BaseAgent 抽象类定义统一的 run(ctx) → AgentResult 接口 | Python abc.ABC + @abstractmethod 定义强制接口，dataclass 定义 AgentContext 和 AgentResult |
| OBS-01 | 每步执行后写入 stepN.json（含输入、输出、耗时、状态） | json.dumps + aiofiles 异步写入，time.perf_counter 测量耗时 |
| OBS-02 | 整个工作流运行记录写入 JSONL 格式日志 | aiofiles append 模式逐行写入 JSON，每行独立 JSON 对象 |
</phase_requirements>

---

## Summary

Phase 1 的核心技术域是 **Python 原生 asyncio + Pydantic v2**，不依赖任何重量级框架。整个骨架由五个模块组成：YAML schema 验证（Pydantic v2）、状态管理（asyncio.Lock + 自定义 __getattr__）、Agent 注册表（装饰器 + importlib）、DAG 顺序执行引擎（Kahn 算法 + asyncio）、Trace 可观测性（JSON/JSONL + aiofiles）。

Pydantic v2（当前版本 2.12.5）相较 v1 在性能上有 5-50x 提升，且 API 已稳定。`field_validator`、`model_validator`、`ValidationError.errors()` 这三个 API 能够满足 CORE-05 的全部需求。Rich 库（14.1.0）的 `Console.print_exception(show_locals=True)` 可直接实现 CONTEXT.md 中要求的内联错误展示风格。aiofiles 是 asyncio 应用中文件 I/O 的标准选择，适合 JSONL 追加写入。

DAG 执行引擎使用 Kahn 拓扑排序（BFS 变体），时间复杂度 O(V+E)，内置环检测（若处理节点数少于总节点数则存在环）。Phase 1 只需顺序执行（即使同层节点也顺序处理），并行执行延至 Phase 2。asyncio.Lock 对单线程 asyncio 环境足够安全，但注意 await 之间仍可能有竞态，因此 SharedState 的写操作必须在 `async with lock:` 内完成。

**Primary recommendation:** 使用 Pydantic v2 + PyYAML + aiofiles + Rich，纯 Python 标准库 asyncio 实现 DAG 引擎，不引入任何第三方工作流框架。

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pydantic | 2.12.5 | workflow.yaml Schema 验证，清晰 ValidationError | Rust 核心，比 v1 快 5-50x，API 已稳定，生态广泛 |
| PyYAML | 6.x | 解析 workflow.yaml 为 Python dict | 最广泛使用的 Python YAML 库，API 简单 |
| rich | 14.1.0 | 终端彩色输出、Traceback 展示、Progress 指示 | Textualize 官方库，终端 UI 事实标准 |
| aiofiles | 24.x | 异步文件 I/O（JSONL Trace 写入） | asyncio 应用文件 I/O 的标准选择 |
| Python stdlib asyncio | 3.10+ | DAG 执行、asyncio.Lock 并发控制 | 内置，无需额外依赖 |
| Python stdlib abc | 3.10+ | BaseAgent 抽象类定义 | 内置，强制子类实现接口 |
| Python stdlib importlib | 3.10+ | 动态模块加载（Agent 注册表） | 内置，官方插件系统推荐 |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| python-dotenv | 1.x | 加载 .env 中的 API Key | 本地开发时从 .env 读取配置 |
| typing_extensions | 4.x | Self 类型注解 (model_validator 返回值) | Python <3.11 需要 |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| PyYAML | ruamel.yaml | ruamel.yaml 支持保留注释和 YAML 1.2，但 API 更复杂；FlowAgent 只需读取不写回，PyYAML 足够 |
| aiofiles | asyncio.to_thread + open() | 语义等价，aiofiles 语法更清晰 |
| Rich | structlog / loguru | structlog 结构化日志更适合生产，但 Rich 的可读性对开发者调试场景更好；Phase 1 用 Rich |
| asyncio.Lock | threading.Lock | asyncio.Lock 不是 thread-safe 但在单线程 asyncio 环境中足够；Phase 1 是顺序执行，无需 threading |

**Installation:**
```bash
pip install pydantic pyyaml rich aiofiles
```

---

## Architecture Patterns

### Recommended Project Structure

```
flowagent/
├── core/
│   ├── schema.py        # Pydantic v2 workflow schema — WorkflowSchema, StepSchema
│   ├── state.py         # SharedState — 点号路径访问 + asyncio.Lock
│   ├── registry.py      # AgentRegistry — @register_agent 装饰器 + importlib 动态加载
│   └── engine.py        # DAGEngine — Kahn 拓扑排序 + 顺序执行
├── agents/
│   └── base.py          # BaseAgent ABC + AgentContext + AgentResult dataclass
├── observe/
│   └── trace.py         # TraceWriter — stepN.json + JSONL 写入
└── __init__.py

tests/
├── test_schema.py
├── test_state.py
├── test_registry.py
├── test_engine.py
└── test_trace.py

examples/
└── hello_world/
    ├── workflow.yaml
    └── agents.py
```

### Pattern 1: Pydantic v2 Schema 定义

**What:** 用 Pydantic BaseModel 定义 workflow.yaml 结构，层叠嵌套 Model（WorkflowSchema → StepSchema）。

**When to use:** 解析并验证 workflow.yaml 时，在引擎入口调用一次。

**Example:**
```python
# Source: https://docs.pydantic.dev/latest/concepts/models/
from pydantic import BaseModel, Field, model_validator
from typing import Any

class StepSchema(BaseModel):
    id: str
    agent: str
    depends_on: list[str] = Field(default_factory=list)
    prompt: str | None = None          # 相对路径，可选
    config: dict[str, Any] = Field(default_factory=dict)

class WorkflowSchema(BaseModel):
    name: str
    version: str = "1.0"
    steps: list[StepSchema]

    @model_validator(mode='after')
    def validate_depends_on_references(self) -> 'WorkflowSchema':
        """校验 depends_on 引用的 step id 必须存在"""
        step_ids = {s.id for s in self.steps}
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in step_ids:
                    raise ValueError(
                        f"Step '{step.id}' depends_on unknown step '{dep}'"
                    )
        return self
```

### Pattern 2: Pydantic ValidationError 用户友好格式化

**What:** 将 Pydantic 内部 ValidationError 转为人类可读的错误消息。

**When to use:** 加载 workflow.yaml 失败时，展示给开发者。

**Example:**
```python
# Source: https://docs.pydantic.dev/latest/errors/errors/
from pydantic import ValidationError

def format_validation_error(e: ValidationError) -> str:
    """将 ValidationError 转为用户友好的字符串"""
    lines = [f"workflow.yaml 配置错误（共 {e.error_count()} 处）："]
    for err in e.errors():
        loc = ".".join(str(x) for x in err["loc"])
        lines.append(f"  - {loc}: {err['msg']} (收到: {err['input']!r})")
    return "\n".join(lines)

# 用法
try:
    schema = WorkflowSchema.model_validate(yaml_data)
except ValidationError as e:
    console.print(f"[red]{format_validation_error(e)}[/red]")
    raise SystemExit(1)
```

### Pattern 3: SharedState 点号路径访问

**What:** 实现 `state.step1.data` 风格的动态属性访问，内部用 dict 存储，asyncio.Lock 保护写操作。

**When to use:** Agent 间传递中间结果时。

**Example:**
```python
# Source: Python docs asyncio-sync + stdlib dataclasses
import asyncio
from typing import Any

class _StepResult:
    """步骤结果的代理对象，支持点号访问"""
    def __init__(self, data: dict):
        object.__setattr__(self, '_data', data)

    def __getattr__(self, name: str) -> Any:
        data = object.__getattribute__(self, '_data')
        if name not in data:
            raise AttributeError(f"Step result has no attribute '{name}'")
        return data[name]

class SharedState:
    def __init__(self):
        self._store: dict[str, dict] = {}
        self._lock = asyncio.Lock()

    def __getattr__(self, step_id: str) -> _StepResult:
        if step_id.startswith('_'):
            return object.__getattribute__(self, step_id)
        if step_id not in self._store:
            raise AttributeError(f"No result for step '{step_id}'")
        return _StepResult(self._store[step_id])

    async def set(self, step_id: str, data: dict) -> None:
        async with self._lock:
            self._store[step_id] = data
```

### Pattern 4: Agent 注册表（装饰器 + importlib）

**What:** 全局注册表，支持 `@register_agent('name')` 装饰器和 `registry.register(name, cls)` 显式注册，importlib 动态加载模块。

**When to use:** 引擎查找 step 对应 Agent 类时。

**Example:**
```python
# Source: https://packaging.python.org/guides/creating-and-discovering-plugins/
import importlib
import pkgutil
from typing import Type

class AgentRegistry:
    def __init__(self):
        self._agents: dict[str, Type['BaseAgent']] = {}

    def register(self, name: str, cls: Type['BaseAgent']) -> None:
        if name in self._agents:
            raise ValueError(f"Agent '{name}' is already registered")
        self._agents[name] = cls

    def get(self, name: str) -> Type['BaseAgent']:
        if name not in self._agents:
            raise KeyError(f"Unknown agent type: '{name}'. Registered: {list(self._agents)}")
        return self._agents[name]

    def discover(self, package_path: str) -> None:
        """从约定目录自动发现并加载 Agent 模块"""
        import sys
        import os
        sys.path.insert(0, os.path.dirname(package_path))
        for finder, name, ispkg in pkgutil.iter_modules([package_path]):
            importlib.import_module(name)

# 全局注册表单例
registry = AgentRegistry()

def register_agent(name: str):
    """装饰器：@register_agent('my_agent')"""
    def decorator(cls):
        registry.register(name, cls)
        return cls
    return decorator
```

### Pattern 5: Kahn 拓扑排序 DAG 引擎

**What:** 用 Kahn 算法（BFS）从 depends_on 依赖关系推导执行顺序，内置环检测。Phase 1 顺序执行同层节点。

**When to use:** 引擎启动时构建执行计划。

**Example:**
```python
# Source: Kahn's algorithm O(V+E), verified via multiple sources
from collections import deque

def kahn_sort(steps: list[StepSchema]) -> list[str]:
    """
    返回拓扑排序后的 step id 列表。
    如果存在环，抛出 ValueError。
    """
    in_degree = {s.id: 0 for s in steps}
    adjacency: dict[str, list[str]] = {s.id: [] for s in steps}

    for step in steps:
        for dep in step.depends_on:
            adjacency[dep].append(step.id)
            in_degree[step.id] += 1

    queue = deque(sid for sid, deg in in_degree.items() if deg == 0)
    order = []

    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor in adjacency[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if len(order) != len(steps):
        visited = set(order)
        cycle_nodes = [s.id for s in steps if s.id not in visited]
        raise ValueError(f"workflow.yaml 存在循环依赖: {cycle_nodes}")

    return order
```

### Pattern 6: BaseAgent ABC 接口

**What:** 用 Python abc.ABC 强制所有 Agent 实现 `run(ctx)` 接口，AgentContext 和 AgentResult 用 dataclass 定义。

**When to use:** 定义 BaseAgent，所有内置和自定义 Agent 继承。

**Example:**
```python
# Source: Python docs abc module
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

@dataclass
class AgentContext:
    step_id: str
    config: dict[str, Any]
    state: 'SharedState'
    workflow_dir: str            # workflow.yaml 所在目录（用于解析 prompt 相对路径）

@dataclass
class AgentResult:
    output: Any
    status: str                  # "success" | "failed" | "skipped"
    error: str | None = None
    raw: Any = None              # 原始 LLM 返回（Phase 2 使用）
    metadata: dict = field(default_factory=dict)

class BaseAgent(ABC):
    @abstractmethod
    async def run(self, ctx: AgentContext) -> AgentResult:
        """执行 Agent 逻辑，返回结构化结果"""
        ...
```

### Pattern 7: stepN.json + JSONL Trace 写入

**What:** 每步执行后写入独立 stepN.json，同时将摘要追加到 JSONL 运行日志。

**When to use:** 引擎每个步骤执行完成后调用。

**Example:**
```python
# Source: https://www.twilio.com/en-us/blog/developers/tutorials/building-blocks/working-with-files-asynchronously-in-python-using-aiofiles-and-asyncio
import aiofiles
import json
import time
from pathlib import Path

class TraceWriter:
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = run_dir / "run.jsonl"

    async def write_step(
        self,
        step_index: int,
        step_id: str,
        input_data: dict,
        result: 'AgentResult',
        elapsed_seconds: float,
    ) -> None:
        record = {
            "step_index": step_index,
            "step_id": step_id,
            "status": result.status,
            "input": input_data,
            "output": result.output,
            "error": result.error,
            "elapsed_seconds": round(elapsed_seconds, 4),
            "timestamp": time.time(),
        }
        # 写入 stepN.json
        step_file = self.run_dir / f"step{step_index}.json"
        async with aiofiles.open(step_file, "w", encoding="utf-8") as f:
            await f.write(json.dumps(record, ensure_ascii=False, indent=2))

        # 追加到 JSONL
        async with aiofiles.open(self.jsonl_path, "a", encoding="utf-8") as f:
            await f.write(json.dumps(record, ensure_ascii=False) + "\n")
```

### Anti-Patterns to Avoid

- **直接用 eval() 执行 YAML 中的表达式：** 安全风险，Phase 1 不涉及表达式，Phase 2 的条件边用 AST 白名单。
- **在 Agent.run() 外部直接修改 SharedState._store：** 绕过锁，应始终通过 `await state.set(...)` 写入。
- **在循环里同步写文件（open/write 不用 aiofiles）：** 会阻塞 asyncio 事件循环，用 aiofiles。
- **一个大 model_validator 处理所有校验逻辑：** 拆分为多个 field_validator + 一个 model_validator 做跨字段校验，错误定位更清晰。
- **注册表用可变全局 dict 而不封装为类：** 难以测试（无法 mock），用 AgentRegistry 类封装。
- **StepSchema 中 depends_on 用字符串而非 list：** 扁平 depends_on 应为 list[str]，单个依赖也写 `["step1"]`，保持类型一致。

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| YAML Schema 验证 | 手写 if/isinstance 检查 | Pydantic v2 BaseModel | ValidationError 自动携带路径、类型、输入值；手写难以给出同等质量错误信息 |
| 终端彩色输出 | ANSI 转义码字符串 | Rich Console | 不同终端/OS 的 ANSI 支持不一，Rich 自动降级；Traceback 展示需要 Rich 的语法高亮 |
| 异步文件写入 | asyncio.to_thread(open, ...) | aiofiles | 语法更清晰，上下文管理器自动关闭文件 |
| DAG 拓扑排序 | 自定义 DFS/BFS | Kahn 算法（手写即可，5 行） | Kahn 算法简单、内置环检测，无需第三方库；networkx 对 Phase 1 是 overkill |
| JSON 序列化 | 自定义 to_dict() | json.dumps / Pydantic .model_dump() | json.dumps 处理基础类型；model_dump() 处理 Pydantic 嵌套模型 |

**Key insight:** Phase 1 的核心复杂度在"正确性"而非"功能量"。Pydantic v2 的 ValidationError 质量远超手写校验；Rich 的 Traceback 展示解决了"不让用户翻日志"的核心需求。

---

## Common Pitfalls

### Pitfall 1: Pydantic v2 与 v1 API 混用
**What goes wrong:** 使用 `@validator`（v1 API）而非 `@field_validator`（v2 API），或使用 `@root_validator` 而非 `@model_validator`，导致 DeprecationWarning 或静默失效。
**Why it happens:** 搜索结果、AI 代码生成经常混入 Pydantic v1 示例。
**How to avoid:** 安装时指定 `pydantic>=2.0`；使用 `@field_validator(..., mode='after')` 和 `@model_validator(mode='after')`；model_config 用 `ConfigDict(...)` 而非 class Config。
**Warning signs:** `from pydantic import validator` 的导入语句（v1 API）出现在代码中。

### Pitfall 2: asyncio.Lock 在非 async 函数中使用
**What goes wrong:** 在同步函数中调用 `lock.acquire()` 而不是 `async with lock`，导致死锁或运行时错误。
**Why it happens:** asyncio.Lock 不是线程锁，必须在 async 上下文中使用。
**How to avoid:** SharedState 的所有修改方法声明为 `async def`，使用 `async with self._lock`。
**Warning signs:** `lock.acquire()` 调用（同步版本）出现在代码里。

### Pitfall 3: Kahn 算法未正确处理孤立节点
**What goes wrong:** 没有任何依赖的独立节点（in_degree=0）在入队时被遗漏，导致部分节点永远不执行。
**Why it happens:** in_degree 初始化只计算有入边的节点，忘记初始化无入边节点为 0。
**How to avoid:** `in_degree = {s.id: 0 for s in steps}` 先初始化所有节点为 0，再累加。
**Warning signs:** 执行完成后 `len(order) < len(steps)` 但没有抛出环检测错误。

### Pitfall 4: stepN.json 路径冲突（多次运行）
**What goes wrong:** 每次运行都写到同一目录，step1.json 被覆盖，失去历史 Trace。
**Why it happens:** run_dir 没有包含运行时间戳。
**How to avoid:** `run_dir = traces/{workflow_name}/{timestamp}/`，每次运行独立目录。
**Warning signs:** 运行两次工作流后只有一份 Trace 文件。

### Pitfall 5: 模块发现时 sys.path 污染
**What goes wrong:** `importlib` 加载用户自定义 Agent 时将用户目录加入 sys.path，可能导致与内置模块命名冲突。
**Why it happens:** `sys.path.insert(0, user_dir)` 优先级最高，会覆盖标准库。
**How to avoid:** 用 `importlib.util.spec_from_file_location` 直接从绝对路径加载，不修改 sys.path。
**Warning signs:** 加载后 import 其他标准库模块行为异常。

### Pitfall 6: Rich 与 Python logging 模块冲突
**What goes wrong:** 同时使用 `logging.basicConfig` 和 Rich Console，输出重复或格式混乱。
**Why it happens:** logging 默认 handler 和 Rich handler 同时处理同一条记录。
**How to avoid:** Phase 1 选择其一：用 Rich Console.log() 直接输出，不用 Python logging；或用 Rich 的 RichHandler 替换 logging 的默认 handler。
**Warning signs:** 每条日志出现两次。

---

## Code Examples

### 完整 workflow.yaml 示例（GitHub Actions 风格）
```yaml
# Source: 锁定决策 — 扁平 steps + depends_on
name: my_workflow
version: "1.0"

steps:
  - id: step1_classify
    agent: classifier
    prompt: prompts/classify.txt
    config:
      model: deepseek-v3
      temperature: 0.7
      max_tokens: 2000

  - id: step2_process
    agent: processor
    depends_on: [step1_classify]
    config:
      threshold: 0.8
```

### 加载并验证 workflow.yaml
```python
# Source: PyYAML + Pydantic v2 docs
import yaml
from pydantic import ValidationError
from pathlib import Path

def load_workflow(yaml_path: str) -> WorkflowSchema:
    path = Path(yaml_path)
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    try:
        return WorkflowSchema.model_validate(raw)
    except ValidationError as e:
        raise ValueError(format_validation_error(e)) from e
```

### fail-fast 执行引擎骨架
```python
# Source: asyncio docs + 锁定决策（fail-fast）
import asyncio
import time
from rich.console import Console

console = Console()

async def run_workflow(schema: WorkflowSchema, workflow_dir: str) -> None:
    state = SharedState()
    tracer = TraceWriter(Path(f"traces/{schema.name}/{int(time.time())}"))
    order = kahn_sort(schema.steps)
    step_map = {s.id: s for s in schema.steps}
    skipped: set[str] = set()

    for i, step_id in enumerate(order):
        step = step_map[step_id]

        # 如果任何依赖被跳过，本节点也跳过
        if any(dep in skipped for dep in step.depends_on):
            skipped.add(step_id)
            console.print(f"[yellow]SKIPPED[/yellow] {step_id}")
            continue

        agent_cls = registry.get(step.agent)
        agent = agent_cls()
        ctx = AgentContext(
            step_id=step_id,
            config=step.config,
            state=state,
            workflow_dir=workflow_dir,
        )

        start = time.perf_counter()
        try:
            result = await agent.run(ctx)
        except Exception as exc:
            elapsed = time.perf_counter() - start
            console.print(f"[red]FAILED[/red] {step_id}")
            console.print_exception(show_locals=False)
            result = AgentResult(output=None, status="failed", error=str(exc))
            await tracer.write_step(i, step_id, {}, result, elapsed)
            # fail-fast: 标记所有后续节点为 skipped
            skipped.update(order[i + 1:])
            break

        elapsed = time.perf_counter() - start
        await state.set(step_id, {"output": result.output, **(result.metadata or {})})
        await tracer.write_step(i, step_id, {}, result, elapsed)
        console.print(f"[green]OK[/green] {step_id} ({elapsed:.2f}s)")
```

### importlib 安全加载用户 Agent 模块（不污染 sys.path）
```python
# Source: Python docs importlib.util
import importlib.util

def load_agent_module(file_path: str, module_name: str) -> None:
    """从绝对路径加载模块，触发 @register_agent 装饰器"""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # 不修改 sys.path，模块加载后装饰器已执行，Agent 已注册
```

---

## Discretion Recommendations

以下是 Claude's Discretion 领域的具体建议：

### Agent 类型字段命名
**推荐：简短别名**（如 `classifier`、`llm`）而非完整类名（`agents.llm_agent.LLMAgent`）。
理由：YAML 可读性更好；用户定义 agent 时写 `agent: my_agent` 比写全限定类名更自然；注册表提供了名称到类的映射层。

### 校验策略
**推荐：智能默认值 + extra='forbid'**。
理由：`extra='forbid'` 防止 YAML 中写错字段名而静默忽略（常见的配置错误来源）；对必填字段没有默认值（强制用户显式写），对可选字段（如 depends_on、config）给合理默认值（空 list、空 dict）。

### 模块发现机制
**推荐：配置指定路径**（在 workflow.yaml 或 CLI 参数中指定 agents 目录），而非约定目录（假设 `./agents/` 总存在）。
理由：用户项目结构多样，约定目录会造成混乱；明确指定路径在错误时给出清晰提示。

### BaseAgent run() 接口签名
**推荐：`async def run(self, ctx: AgentContext) -> AgentResult`**（单一 ctx 参数）。
理由：单一上下文对象易于扩展（加字段不改接口签名）；AgentContext 包含 state、config、workflow_dir，避免参数列表爆炸。

### 日志输出风格
**推荐：Rich 富文本**（彩色 step 状态行 + 失败时 Traceback）。
理由：Phase 1 面向本地开发者调试，Rich 的视觉反馈更好；结构化日志（structlog）适合生产部署，留至 Phase 6。

### 执行完成后总结报告
**推荐：展示简短总结**（总耗时、成功/失败/跳过节点数量）。
理由：一行摘要让开发者快速知晓运行状态；不强制每次都看 stepN.json。

### Trace 文件存储位置
**推荐：`{workflow_dir}/.flowagent/traces/{run_timestamp}/`**。
理由：与 workflow.yaml 同目录，便于关联；`.flowagent/` 目录可加入 .gitignore；时间戳子目录保留历史。

### stepN.json 中原始内容处理
**推荐：Phase 1 的 AgentResult.raw 字段保留 None，Phase 2 的 LLMAgent 填入 raw LLM response。**
理由：Phase 1 只有 mock agent，无 LLM 原始返回；字段预留但不强制，trace schema 向后兼容。

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Pydantic v1 @validator | Pydantic v2 @field_validator(mode='after') | Pydantic 2.0 (2023) | API 更清晰，必须加 @classmethod |
| Pydantic v1 @root_validator | Pydantic v2 @model_validator(mode='after') | Pydantic 2.0 (2023) | 返回 Self 而非 dict |
| Pydantic v1 class Config | Pydantic v2 model_config = ConfigDict(...) | Pydantic 2.0 (2023) | 类型安全配置，无魔法字符串 |
| importlib.metadata.entry_points() (old) | entry_points(group='...')（关键字参数） | Python 3.12 | 旧 API 返回 dict，新 API 更统一 |
| 同步 open() 写文件 | aiofiles 异步写入 | asyncio 生态成熟后 | 不阻塞事件循环 |

**Deprecated/outdated:**
- `from pydantic import validator`：Pydantic v1 API，已废弃，用 `@field_validator`
- `from pydantic import root_validator`：Pydantic v1 API，已废弃，用 `@model_validator`
- PyYAML 的 `yaml.load()`（不带 Loader）：安全漏洞，必须用 `yaml.safe_load()`

---

## Open Questions

1. **asyncio.Lock 对 Phase 1 顺序执行是否必要**
   - What we know: Phase 1 是顺序执行（不并发），SharedState 写操作不会有真正的竞态
   - What's unclear: 是否值得为 Phase 1 加锁（增加代码复杂度），还是等 Phase 2 并行时再加
   - Recommendation: 现在就加 asyncio.Lock —— Phase 2 升级为并行时不需要修改 SharedState 代码；锁的开销在顺序执行下可忽略

2. **Trace 目录命名：时间戳 vs UUID**
   - What we know: 时间戳（int(time.time())）人类可读，UUID 全局唯一
   - What's unclear: 同一秒内多次运行会碰撞（时间戳）
   - Recommendation: 用 `datetime.now().strftime('%Y%m%d_%H%M%S')` + 随机后缀，兼顾可读性和唯一性

3. **自定义 Agent 模块的加载时机**
   - What we know: importlib.util.spec_from_file_location 可在运行时加载
   - What's unclear: 应在引擎启动前统一加载，还是按需加载（首次使用时）
   - Recommendation: 引擎启动时统一加载（在 DAG 解析后、执行前），尽早暴露"找不到 agent 类"错误，避免运行到一半才报错

---

## Sources

### Primary (HIGH confidence)
- https://docs.pydantic.dev/latest/concepts/models/ — BaseModel 定义、model_config、ValidationError
- https://docs.pydantic.dev/latest/concepts/validators/ — field_validator、model_validator API 及代码示例
- https://docs.pydantic.dev/latest/errors/errors/ — ValidationError.errors() 结构、自定义格式化
- https://rich.readthedocs.io/en/stable/traceback.html — Console.print_exception、install() 安装、show_locals
- https://packaging.python.org/guides/creating-and-discovering-plugins/ — importlib 插件发现推荐模式
- https://pypi.org/project/aiofiles/ — 版本确认、async 文件 I/O API
- https://docs.python.org/3/library/asyncio-sync.html — asyncio.Lock 语义和用法

### Secondary (MEDIUM confidence)
- https://www.twilio.com/en-us/blog/developers/tutorials/building-blocks/working-with-files-asynchronously-in-python-using-aiofiles-and-asyncio — aiofiles append 模式 JSONL 写入模式（多源一致）
- https://codeanddebug.in/blog/topo-sort-kahns-algorithm/ — Kahn 算法 O(V+E) 复杂度及环检测行为
- https://medium.com/top-python-libraries/why-ruamel-yaml-should-be-your-python-yaml-library-of-choice — PyYAML vs ruamel.yaml 对比（验证了 PyYAML 简单场景足够）

### Tertiary (LOW confidence)
- WebSearch 关于 Python asyncio DAG 引擎设计模式 — 仅用于确认 Kahn 算法是标准选择，具体实现代码为原创

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — Pydantic 2.12.5 版本通过官方 PyPI 确认；Rich 14.1.0 通过官方文档确认；aiofiles 通过 PyPI 确认
- Architecture patterns: HIGH — Pydantic v2 API 代码示例来自官方文档；asyncio.Lock 模式来自 Python 官方文档；Kahn 算法是经典算法（多源一致）
- Pitfalls: MEDIUM — 部分来自文档（v1 vs v2 API 混用），部分来自推理（路径冲突、sys.path 污染）

**Research date:** 2026-03-15
**Valid until:** 2026-04-15（Pydantic v2 和 Rich 均为稳定库，30 天内不太可能有破坏性变更）
