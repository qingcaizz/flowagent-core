# Phase 3: 心跳 + 记忆 + 自反思 - Research

**Researched:** 2026-03-15
**Domain:** asyncio 超时监控 / 文件记忆存储 / LLM 自反思 Agent
**Confidence:** HIGH（核心 asyncio 模式）/ MEDIUM（BM25 检索选择）/ HIGH（原子文件写入）

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### 超时策略
- 超时行为在 workflow.yaml 中 per-workflow 配置：`on_timeout: abort | skip | continue`
  - `abort` — 触发 fail-fast，后续节点全部 skipped（与 Phase 1 失败策略一致）
  - `skip` — 超时节点标记为 timeout，依赖该节点的后续节点 skipped，其余继续
  - `continue` — 超时节点标记为 timeout，工作流不中断
- 超时阈值：全局默认值 + 节点级覆盖（类似 max_concurrency 设计，Claude 选择合理默认）
- 告警方式：stderr 输出告警信息 + 写入 run.jsonl（type='heartbeat_timeout'）

#### 记忆隔离与检索
- 隔离粒度：按 workflow name 分目录 — `.memory/<workflow_name>/`
- 记忆内容格式：不限制，由写入方（Agent 或用户代码）决定内容结构
- 关键词检索实现：Claude 决定（简单字符串匹配或 BM25，视依赖复杂度）
- 过期机制：Claude 决定（Phase 3 不强制要求 TTL）

#### capabilities.md 设计
- 内容来源：ReflectorAgent 自动生成全部内容，无需手动预定义模板
- 触发时机：每次工作流执行完成后自动运行 ReflectorAgent
- 更新策略：按主题分区域，原子写入 — ReflectorAgent 匹配现有区域并追加/更新对应区域
- 存储位置：Claude 决定（项目根目录或 .flowagent/ 均可，保持可读性优先）

#### 心跳 API 与集成
- 查询方式：Python API（`monitor.get_status(run_id)`）+ CLI 命令占位符（Phase 4 完整实现）
- get_status() 返回两层结构：
  - 第一层：run 汇总（run_id, started_at, completed, failed, running, timed_out）
  - 第二层：各节点详情（step_id → {status, elapsed, last_heartbeat}）
- 心跳事件持久化：写入 run.jsonl（type='heartbeat'），与现有 step/summary 共用同一 JSONL 文件
- 心跳数据是否额外持久化：Claude 决定（run.jsonl 写入已足够，视实现复杂度判断）

### Claude's Discretion
- 超时阈值全局默认值（如 30s）
- 关键词检索实现方式（简单 grep vs BM25）
- 记忆过期/清理策略
- capabilities.md 存储位置
- 心跳轮询间隔（asyncio 协程检测频率）
- 心跳数据是否在 run.jsonl 之外额外持久化

### Deferred Ideas (OUT OF SCOPE)
- flowagent heartbeat CLI 命令完整实现 — Phase 4（CLI 体系统一实现）
- 记忆 TTL / 过期清理策略 — 可在后续 Phase 补充
- capabilities.md 的向量检索 / 语义搜索 — 超出当前阶段范围
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| BEAT-01 | asyncio 协程心跳监控，定时检测 Agent 存活状态 | asyncio 周期任务模式：`asyncio.create_task()` + `while True: await asyncio.sleep(interval)` 循环，配合 `Task.cancel()` 清理 |
| BEAT-02 | Agent 超时自动触发回调（日志告警 + 可配置的超时处理策略） | `asyncio.wait_for()` 包裹 agent.run()，捕获 `TimeoutError` 后按 on_timeout 策略分支处理；写 run.jsonl type='heartbeat_timeout' |
| BEAT-03 | 心跳状态可通过 API 查询（用于 CLI 展示） | `HeartbeatMonitor` 类维护内存字典 `_node_status`，`get_status(run_id)` 方法返回两层结构 |
| MEM-01 | FileMemoryStore 提供长期记忆的读写和搜索能力 | JSONL 文件存储（每条记忆一行），简单字符串匹配检索（无额外依赖，符合项目简洁原则） |
| MEM-02 | capabilities.md 管理器支持读取、更新和按关键词检索 | 区域标记（`## Section`）定位 + 原子写入（tempfile + `os.replace()`） |
| MEM-03 | 记忆系统按 workflow 实例隔离，不同运行互不干扰 | 目录结构 `.memory/<workflow_name>/` 天然隔离，无需额外逻辑 |
| AGNT-06 | ReflectorAgent 读取执行链路 → LLM 分析 → 更新 capabilities.md | 注册为 "reflector" Agent，作为后置钩子被 DAGEngine 在 write_summary 之后调用 |
</phase_requirements>

---

## Summary

Phase 3 为 FlowAgent 运行时添加三个相互独立但协作的能力子系统。核心挑战在于将心跳监控无缝嵌入现有 `_run_one()` 执行路径，同时保持 DAGEngine 的 wait-all 语义不变。

**心跳监控**的实现机制是：用 `asyncio.wait_for()` 包裹每个 `agent.run()` 调用（Python 3.13 支持，向下兼容，不需要 3.11 的 `asyncio.timeout()`），超时触发 `asyncio.TimeoutError`，在异常处理分支中按 `on_timeout` 策略（abort/skip/continue）处理节点状态，写入 run.jsonl `type='heartbeat_timeout'` 记录。不需要独立的心跳协程 — 超时本身就是"死亡探测"。

**记忆存储**使用 JSONL 文件，按 `.memory/<workflow_name>/memory.jsonl` 路径隔离，检索用简单字符串匹配（`in` 操作符），无需引入 BM25 依赖。原因：记忆条目通常是结构化数据，关键词检索的语料规模不会触发 BM25 的性能优势阈值（千条以下），且零依赖符合项目当前阶段的简洁原则。

**自反思**通过 `ReflectorAgent`（注册为 "reflector"）实现，作为 DAGEngine 的后置钩子自动运行。它读取本次 run.jsonl，构造分析 prompt，调用 LLM，将结果原子写入 `.flowagent/capabilities.md` 的对应区域。原子写入使用 `tempfile.NamedTemporaryFile` + `os.replace()` 保证不产生半写文件。

**Primary recommendation:** 使用 `asyncio.wait_for()` 实现超时（不需要独立心跳协程），使用 JSONL + 字符串匹配实现记忆，使用 tempfile+os.replace 实现 capabilities.md 原子更新。

---

## Standard Stack

### Core（全部已在 pyproject.toml 中）
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| asyncio | stdlib (Python 3.13) | 心跳超时、任务监控 | 内置，wait_for() 精确超时控制 |
| aiofiles | >=23.0 | 异步文件读写（记忆 JSONL） | 已引入，与 TraceWriter 一致 |
| pydantic | >=2.0 | HeartbeatMonitor 状态模型、MemoryRecord schema | 已引入，类型验证 |
| json | stdlib | JSONL 序列化/反序列化 | 内置，与 TraceWriter 格式一致 |
| os / tempfile | stdlib | 原子文件写入（capabilities.md） | 内置，os.replace() 原子性 |

### Supporting（已引入）
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| openai (AsyncOpenAI) | >=1.50 | ReflectorAgent LLM 调用 | AGNT-06 的 LLM 分析 |
| jinja2 SandboxedEnvironment | >=3.1 | ReflectorAgent prompt 渲染 | 与 LLMAgent 一致，避免 SSTI |
| rich | >=13.0 | 超时告警 stderr 输出 | 已有 console 实例 |

### 不引入新依赖
| 考虑过的库 | 决定 | 原因 |
|-----------|------|------|
| rank-bm25 | 不引入 | 记忆条目规模小，字符串匹配够用，零依赖更简洁 |
| bm25s | 不引入 | 同上，numpy/scipy 依赖超出当前阶段需求 |
| atomicwrites | 不引入 | `tempfile + os.replace()` stdlib 方案完全等价 |

**Installation:** 无需安装新依赖，全部使用现有 pyproject.toml 依赖。

---

## Architecture Patterns

### 推荐目录结构
```
flowagent/
├── core/
│   └── heartbeat.py          # HeartbeatMonitor — 超时监控 + get_status() API
├── memory/
│   ├── __init__.py
│   ├── store.py              # FileMemoryStore — JSONL 读写搜索
│   └── capabilities.py       # CapabilitiesManager — capabilities.md 原子读写
├── agents/
│   └── reflector.py          # ReflectorAgent — 注册为 "reflector"
│
# 运行时数据目录（不在源码中，运行时生成）
.memory/
└── <workflow_name>/
    └── memory.jsonl           # 长期记忆存储（每条一行 JSON）

.flowagent/
├── traces/<workflow_name>/<timestamp_hex>/
│   ├── step0.json
│   ├── run.jsonl              # 含 type='heartbeat' / 'heartbeat_timeout' 记录
│   └── summary.json
└── capabilities.md            # 工作流能力摘要（ReflectorAgent 维护）
```

### Pattern 1: asyncio.wait_for() 超时 + 策略分支

**What:** 用 `asyncio.wait_for(coro, timeout=N)` 替换裸 `await agent.run(ctx)`，捕获 `asyncio.TimeoutError` 后按策略处理。

**When to use:** _run_one() 中，每个 Agent 执行位置。

**关键实现点:**
```python
# Source: https://docs.python.org/3/library/asyncio-task.html#asyncio.wait_for
# flowagent/core/engine.py — _run_one() 内部

timeout_secs = step.config.get("timeout") or workflow.default_timeout  # 节点覆盖 > 全局默认

try:
    result: AgentResult = await asyncio.wait_for(
        agent.run(ctx),
        timeout=timeout_secs,
    )
    elapsed = time.perf_counter() - t0
    return step_id, result, elapsed

except asyncio.TimeoutError:
    elapsed = time.perf_counter() - t0
    # 写 heartbeat_timeout 记录到 run.jsonl（由调用方或此处写入）
    timeout_result = AgentResult(
        output=None,
        status="timeout",
        error=f"Step '{step_id}' timed out after {timeout_secs}s",
        metadata={"timeout_seconds": timeout_secs},
    )
    return step_id, timeout_result, elapsed
```

**on_timeout 策略在 engine.run() 处理结果时实现:**
```python
# 处理 timeout 状态的 AgentResult
if agent_result.status == "timeout":
    on_timeout = workflow.on_timeout  # "abort" | "skip" | "continue"
    # 写 stderr 告警
    console.print(
        f"[bold red]TIMEOUT [/bold red] {step_id}  "
        f"[dim]({elapsed:.3f}s, policy={on_timeout})[/dim]",
        file=sys.stderr,
    )
    # 写 run.jsonl heartbeat_timeout 记录
    await tracer.write_heartbeat_timeout(step_id, elapsed, timeout_secs)

    if on_timeout == "abort":
        layer_has_failure = True  # 触发 fail-fast
        failed_nodes.add(step_id)
        failed += 1
    elif on_timeout == "skip":
        skipped_nodes.add(step_id)  # 依赖此节点的后续节点会 skip
        timed_out_count += 1
    else:  # "continue"
        timed_out_count += 1
        # 不加入 skipped_nodes，后续节点正常执行
```

### Pattern 2: HeartbeatMonitor — 内存状态注册表

**What:** 轻量级内存字典，跟踪本次 run 中各节点的实时状态，供 `get_status()` 查询。

**When to use:** 整个 DAGEngine.run() 生命周期内。

```python
# flowagent/core/heartbeat.py

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

@dataclass
class NodeStatus:
    status: str          # "pending" | "running" | "success" | "failed" | "skipped" | "timeout"
    started_at: float | None = None
    elapsed: float | None = None
    last_heartbeat: float = field(default_factory=time.time)

class HeartbeatMonitor:
    """本次 run 的存活状态注册表。无独立协程，状态由 engine 推送更新。"""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.started_at = time.time()
        self._nodes: dict[str, NodeStatus] = {}
        self._lock = asyncio.Lock()

    async def on_start(self, step_id: str) -> None:
        async with self._lock:
            self._nodes[step_id] = NodeStatus(
                status="running", started_at=time.time(), last_heartbeat=time.time()
            )

    async def on_complete(self, step_id: str, status: str, elapsed: float) -> None:
        async with self._lock:
            if step_id in self._nodes:
                node = self._nodes[step_id]
                node.status = status
                node.elapsed = elapsed
                node.last_heartbeat = time.time()
            else:
                self._nodes[step_id] = NodeStatus(status=status, elapsed=elapsed)

    def get_status(self) -> dict[str, Any]:
        """返回两层结构：run 汇总 + 各节点详情。"""
        nodes_detail = {
            step_id: {
                "status": ns.status,
                "elapsed": ns.elapsed,
                "last_heartbeat": ns.last_heartbeat,
            }
            for step_id, ns in self._nodes.items()
        }
        completed = sum(1 for ns in self._nodes.values() if ns.status == "success")
        failed = sum(1 for ns in self._nodes.values() if ns.status == "failed")
        running = sum(1 for ns in self._nodes.values() if ns.status == "running")
        timed_out = sum(1 for ns in self._nodes.values() if ns.status == "timeout")
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "completed": completed,
            "failed": failed,
            "running": running,
            "timed_out": timed_out,
            "nodes": nodes_detail,
        }
```

### Pattern 3: FileMemoryStore — JSONL 文件记忆

**What:** 每条记忆是一行 JSON，append 写入，按关键词字符串匹配检索。

**When to use:** Agent 需要跨运行读写历史信息时。

```python
# flowagent/memory/store.py

import json
import time
from pathlib import Path
import aiofiles

class FileMemoryStore:
    """按 workflow_name 隔离的文件记忆存储。"""

    def __init__(self, workflow_name: str, base_dir: str = ".") -> None:
        self._path = Path(base_dir) / ".memory" / workflow_name / "memory.jsonl"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    async def write(self, content: str, tags: list[str] | None = None) -> None:
        """追加写入一条记忆。"""
        record = {
            "content": content,
            "tags": tags or [],
            "timestamp": time.time(),
        }
        async with aiofiles.open(self._path, "a", encoding="utf-8") as fh:
            await fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    async def search(self, keyword: str, limit: int = 10) -> list[dict]:
        """简单字符串匹配检索。keyword 匹配 content 或 tags。"""
        if not self._path.exists():
            return []
        results = []
        async with aiofiles.open(self._path, "r", encoding="utf-8") as fh:
            async for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    kw_lower = keyword.lower()
                    content_match = kw_lower in record.get("content", "").lower()
                    tags_match = any(kw_lower in t.lower() for t in record.get("tags", []))
                    if content_match or tags_match:
                        results.append(record)
                except json.JSONDecodeError:
                    continue
        # 按时间倒序，取最近 limit 条
        results.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
        return results[:limit]

    async def read_all(self) -> list[dict]:
        """读取全部记忆（供 ReflectorAgent 使用）。"""
        if not self._path.exists():
            return []
        records = []
        async with aiofiles.open(self._path, "r", encoding="utf-8") as fh:
            async for line in fh:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return records
```

### Pattern 4: CapabilitiesManager — 原子分区写入

**What:** 读取 capabilities.md，按 `## Section` 标记定位区域，更新后用 tempfile+os.replace 原子写回。

**When to use:** ReflectorAgent 写入分析结果时。

```python
# flowagent/memory/capabilities.py
# Source: https://python.plainenglish.io/simple-safe-atomic-writes-in-python3-44b98830a013
# 原子写入：tempfile + os.replace()

import os
import tempfile
from pathlib import Path

class CapabilitiesManager:
    """管理 .flowagent/capabilities.md 的分区读写。"""

    def __init__(self, base_dir: str = ".") -> None:
        self._path = Path(base_dir) / ".flowagent" / "capabilities.md"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def read(self) -> str:
        if not self._path.exists():
            return ""
        return self._path.read_text(encoding="utf-8")

    def update_section(self, section_title: str, new_content: str) -> None:
        """原子更新或创建一个 ## Section 区域。"""
        current = self.read()
        marker = f"## {section_title}"

        if marker in current:
            # 找到区域，替换到下一个 ## 或文件末尾
            start = current.index(marker)
            # 找下一个 ## 的位置（从 start+1 搜索）
            next_section = current.find("\n## ", start + 1)
            if next_section == -1:
                # 是最后一个 section，替换到末尾
                new_text = current[:start] + f"{marker}\n\n{new_content}\n"
            else:
                new_text = current[:start] + f"{marker}\n\n{new_content}\n\n" + current[next_section + 1:]
        else:
            # 追加新区域
            separator = "\n\n" if current and not current.endswith("\n\n") else ""
            new_text = current + separator + f"{marker}\n\n{new_content}\n"

        # 原子写入：写临时文件 → os.replace
        tmp_dir = self._path.parent
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=tmp_dir,
            delete=False,
            suffix=".tmp",
        ) as tmp:
            tmp.write(new_text)
            tmp_path = tmp.name

        os.replace(tmp_path, self._path)  # 原子替换，POSIX rename(2) 语义

    def search(self, keyword: str) -> list[str]:
        """按关键词返回匹配的行列表。"""
        content = self.read()
        kw_lower = keyword.lower()
        return [
            line for line in content.splitlines()
            if kw_lower in line.lower()
        ]
```

### Pattern 5: ReflectorAgent — 后置钩子

**What:** 注册为 "reflector" Agent，由 DAGEngine 在 `write_summary` 之后自动调用（不需要用户在 YAML 中声明）。

**When to use:** 每次工作流执行完成后。

```python
# flowagent/agents/reflector.py

@register_agent("reflector")
class ReflectorAgent(BaseAgent):
    """读取执行链路 → LLM 分析 → 更新 capabilities.md。

    由 DAGEngine 在 write_summary 之后自动调用，无需用户显式声明。
    config 键：
      model       (str, required)  — LLM 模型名
      api_key     (str, optional)  — 同 LLMAgent
      base_url    (str, optional)  — 同 LLMAgent
      run_jsonl   (str)            — 由 engine 注入，本次 run.jsonl 路径
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        # 1. 读取本次执行链路（run.jsonl）
        run_jsonl_path = ctx.config.get("run_jsonl")
        # ... 读取并构造 execution_summary

        # 2. 调用 LLM 分析
        # prompt 要求 LLM 输出结构化的分区内容

        # 3. 原子更新 capabilities.md
        caps = CapabilitiesManager(ctx.workflow_dir)
        caps.update_section("Workflow Patterns", llm_analysis_result)

        return AgentResult(output={"updated_sections": [...]}, status="success")
```

**DAGEngine 后置钩子调用方式（在 `write_summary` 之后）：**
```python
# engine.py — run() 末尾，write_summary 之后
if workflow.reflect:  # workflow.yaml 中 reflect: true 时自动触发
    await self._run_reflector(workflow, run_dir, state)
```

### Schema 扩展（WorkflowSchema）

```python
class WorkflowSchema(BaseModel):
    # 现有字段...
    name: str
    max_concurrency: int = 10

    # Phase 3 新增
    default_timeout: float | None = 30.0   # 全局超时默认值（秒），None=不超时
    on_timeout: str = "continue"           # "abort" | "skip" | "continue"
    reflect: bool = False                  # True = 执行后自动运行 ReflectorAgent

class StepSchema(BaseModel):
    # 现有字段...
    # config 中可包含 timeout: float 覆盖全局默认值（无需新字段，用 config dict 传递）
```

**workflow.yaml 示例：**
```yaml
name: my_workflow
default_timeout: 30
on_timeout: skip
reflect: true
steps:
  - id: slow_step
    agent: llm
    config:
      timeout: 60      # 节点级覆盖，60s
      model: gpt-4o
      prompt: "..."
  - id: fast_step
    agent: rule
    config:
      timeout: 5       # 节点级覆盖，5s
```

### Anti-Patterns to Avoid

- **独立心跳协程轮询：** 不要用 `while True: await asyncio.sleep(5); check_alive()` 的独立协程来检测存活。`asyncio.wait_for()` 的超时就是最精确的"死亡检测"，独立协程只会增加复杂度和竞态风险。
- **同步文件写入记忆：** 不要在 async 上下文中用 `open()` + `write()` 写 memory.jsonl，会阻塞事件循环。用 `aiofiles`（已在项目中）。
- **capabilities.md 直接覆盖写入：** 不要直接 `open(path, 'w')` 写，进程中断会产生空文件。必须用 tempfile + os.replace 原子写。
- **ReflectorAgent 作为普通步骤：** 不要让用户在 workflow.yaml 中声明 reflector 步骤。它是后置钩子，不参与 DAG 拓扑，用 `workflow.reflect: true` 控制。
- **超时时遗漏 run.jsonl 记录：** 超时节点必须写入 `type='heartbeat_timeout'` 记录，否则 `get_status()` 无法从持久化数据重建状态。

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| 原子文件写入 | 直接 open/write + 错误检查 | `tempfile.NamedTemporaryFile` + `os.replace()` | os.replace 是 POSIX rename(2)，进程中断不会产生半写文件 |
| asyncio 任务超时 | 自定义 watchdog 协程 | `asyncio.wait_for(coro, timeout=N)` | 内置，精确，正确处理 CancelledError |
| JSONL 序列化 | 自定义格式 | `json.dumps` + `\n` 行分隔 | 与现有 TraceWriter 格式一致，工具链可直接消费 |
| 关键词搜索（小规模）| BM25 索引 | `keyword.lower() in content.lower()` | Phase 3 记忆规模不触发 BM25 优势，零依赖更简洁 |
| LLM 调用（ReflectorAgent）| 新的 HTTP 客户端 | 复用 `AsyncOpenAI`（已在 LLMAgent 中） | 避免重复，配置一致 |

**Key insight:** Phase 3 的所有需求都能用 stdlib + 已有依赖满足，不需要引入新库。保持依赖最小化是这个阶段的首要原则。

---

## Common Pitfalls

### Pitfall 1: TimeoutError 与 CancelledError 混淆
**What goes wrong:** 在 `agent.run()` 内部捕获了 `asyncio.CancelledError` 而不重新抛出，导致 `asyncio.wait_for()` 无法检测到超时。
**Why it happens:** 开发者为了"安全"捕获所有异常，写了 `except Exception` 或 `except BaseException`。
**How to avoid:** `asyncio.CancelledError` 继承自 `BaseException`（Python 3.8+），`except Exception` 不会捕获它。但如果 agent 代码显式捕获 `BaseException` 或 `CancelledError`，必须重新抛出：
```python
try:
    await some_io()
except asyncio.CancelledError:
    await cleanup()
    raise  # 必须重新抛出
```
**Warning signs:** 超时后 `wait_for` 挂起不返回。

### Pitfall 2: on_timeout='abort' 与 layer_failed 语义对齐
**What goes wrong:** `on_timeout='abort'` 时，超时节点加入 `failed_nodes` 触发 fail-fast，但后续层级的 skip 日志显示 "FAILED" 而不是 "TIMEOUT"，混淆用户。
**Why it happens:** 现有 engine 只有 `failed` / `skipped` 两个状态，超时是第三种状态。
**How to avoid:** 在 `AgentResult.status` 中新增 `"timeout"` 状态值。TraceWriter 的 `write_step` 中正确记录该状态。

### Pitfall 3: JSONL 文件的并发写入竞态
**What goes wrong:** 多个并发步骤同时向 `memory.jsonl` 写入，产生行交错。
**Why it happens:** `aiofiles` 的 `open("a")` 在多个协程并发写时，`await fh.write()` 之间可能交错。
**How to avoid:** `FileMemoryStore` 内部维护一个 `asyncio.Lock()`，写操作加锁。与 `SharedState` 的设计一致。

### Pitfall 4: capabilities.md 区域匹配跨平台换行符
**What goes wrong:** 在 Windows 上，`\r\n` 换行导致 `"\n## "` 搜索失败，区域永远"找不到"，每次都追加新区域。
**Why it happens:** `tempfile` 在 Windows 上默认文本模式写入 `\r\n`，但搜索用 `"\n## "`。
**How to avoid:** `CapabilitiesManager.read()` 统一用 `str.replace('\r\n', '\n')` 规范化，写入时显式指定 `newline='\n'`（或在 `NamedTemporaryFile` 中设置）。

### Pitfall 5: WorkflowSchema `extra="forbid"` 阻止新字段
**What goes wrong:** 给 WorkflowSchema 添加 `default_timeout`, `on_timeout`, `reflect` 字段后，旧的 workflow.yaml（没有这些字段）会报 ValidationError。
**Why it happens:** `extra="forbid"` 只禁止 YAML 中出现未知字段，给 Schema 加字段有默认值时向下兼容没问题。但如果有测试 fixture 没有这些字段，需要确保所有字段都有默认值。
**How to avoid:** 所有新字段必须有合理默认值（`default_timeout=30.0`, `on_timeout="continue"`, `reflect=False`），确保不修改现有 workflow.yaml 仍能运行。

### Pitfall 6: ReflectorAgent 与 DAGEngine 的循环依赖
**What goes wrong:** `engine.py` 导入 `reflector.py`，`reflector.py` 导入 `engine.py` 或 trace 相关模块，形成循环。
**Why it happens:** ReflectorAgent 需要读 run.jsonl，而 run_dir 在 engine 运行时才确定。
**How to avoid:** engine 通过 `ctx.config["run_jsonl"]` 注入 run.jsonl 路径（字符串），而不是直接传递 TraceWriter 对象。ReflectorAgent 不导入 engine 模块。

---

## Code Examples

### 完整超时 + on_timeout 处理（_run_one 修改）
```python
# Source: asyncio 官方文档 https://docs.python.org/3/library/asyncio-task.html
# engine.py _run_one() 中，替换原有的 await agent.run(ctx)

timeout_secs = step.config.get("timeout") or workflow.default_timeout

t0 = time.perf_counter()
try:
    if timeout_secs is not None:
        result = await asyncio.wait_for(agent.run(ctx), timeout=timeout_secs)
    else:
        result = await agent.run(ctx)
    elapsed = time.perf_counter() - t0
    return step_id, result, elapsed

except asyncio.TimeoutError:
    elapsed = time.perf_counter() - t0
    timeout_result = AgentResult(
        output=None,
        status="timeout",
        error=f"Step '{step_id}' timed out after {timeout_secs}s",
        metadata={"timeout_seconds": timeout_secs},
    )
    return step_id, timeout_result, elapsed
```

### run.jsonl heartbeat_timeout 记录格式
```json
{"type": "heartbeat_timeout", "step_id": "slow_step", "timeout_seconds": 30.0, "elapsed_seconds": 30.001, "timestamp": 1710000000.0, "on_timeout": "skip"}
```

### FileMemoryStore 并发安全写入
```python
# 关键：asyncio.Lock 保护 JSONL append
class FileMemoryStore:
    def __init__(self, ...):
        self._write_lock = asyncio.Lock()

    async def write(self, content: str, tags=None):
        record = {"content": content, "tags": tags or [], "timestamp": time.time()}
        async with self._write_lock:  # 防止并发行交错
            async with aiofiles.open(self._path, "a", encoding="utf-8") as fh:
                await fh.write(json.dumps(record, ensure_ascii=False) + "\n")
```

### 原子写入（tempfile + os.replace）
```python
# Source: https://python.plainenglish.io/simple-safe-atomic-writes-in-python3-44b98830a013
import os, tempfile

with tempfile.NamedTemporaryFile(
    mode="w", encoding="utf-8", newline="\n",  # 强制 LF，跨平台一致
    dir=target_path.parent,  # 必须同目录，确保 rename 原子性
    delete=False, suffix=".tmp"
) as tmp:
    tmp.write(new_content)
    tmp_name = tmp.name

os.replace(tmp_name, target_path)  # POSIX: rename(2)，原子
```

---

## State of the Art

| 旧方式 | 当前推荐方式 | 适用场景 | 影响 |
|--------|-------------|----------|------|
| `asyncio.wait_for()` | `asyncio.timeout()` (Python 3.11+) | 多个 await 的复合超时 | 本项目用 wait_for 即可，单个 agent.run() 调用 |
| 独立 watchdog 协程 | `asyncio.wait_for()` 直接超时 | Agent 存活检测 | 简化实现，无需额外协程 |
| 直接 open/write 原子性 | `tempfile + os.replace()` | 文件原子更新 | 防止半写文件，stdlib 实现 |
| BM25 全文检索 | 简单 `in` 字符串匹配 | 小规模记忆检索（< 10K 条） | 零依赖，够用 |

**注意（Python 3.13 环境）:** `asyncio.timeout()` 在 Python 3.11+ 可用（当前环境 Python 3.13 支持）。但由于 Phase 3 每个 agent 只有单个 `await agent.run(ctx)` 调用，`asyncio.wait_for()` 更简洁，不需要 context manager 的多 await 包裹能力。

---

## Claude's Discretion Recommendations

基于研究，以下是"Claude 决定"事项的推荐值：

| 事项 | 推荐值 | 理由 |
|------|--------|------|
| 全局超时默认值 | `default_timeout: 30.0`（秒） | 对话式 LLM 调用一般 < 30s，超时提示明显 |
| 心跳轮询间隔 | 无独立协程 | 用 `wait_for()` 超时即等价于存活检测，无需轮询 |
| 关键词检索实现 | 简单字符串 `in` 匹配 | 记忆条目规模小，无需 BM25；零依赖 |
| 记忆过期/清理 | Phase 3 不实现 | 已在 Deferred，JSONL append 累积即可 |
| capabilities.md 位置 | `.flowagent/capabilities.md` | 与 traces 目录同父，已存在该目录；可读性高 |
| 心跳额外持久化 | 不需要额外持久化 | run.jsonl 中的 `type='heartbeat_timeout'` 已足够；`HeartbeatMonitor` 内存结构是本次 run 的临时视图 |

---

## Open Questions

1. **WorkflowSchema `on_timeout` 字段的验证范围**
   - What we know: Pydantic v2 支持 `Literal["abort", "skip", "continue"]` 类型验证
   - What's unclear: 是否用 `Literal` 强类型约束，还是 `str` + `@model_validator` 检查
   - Recommendation: 用 `Literal["abort", "skip", "continue"]` — 类型明确，Pydantic 自动验证错误值

2. **ReflectorAgent prompt 模板**
   - What we know: LLMAgent 使用 SandboxedEnvironment 渲染 Jinja2 模板
   - What's unclear: ReflectorAgent 的 prompt 是硬编码在代码中，还是允许用户通过 config 覆盖
   - Recommendation: 提供内置默认 prompt（硬编码），同时支持 `config.prompt` 覆盖，与 LLMAgent 一致

3. **`reflect: true` 需要 ReflectorAgent 的 LLM 配置**
   - What we know: ReflectorAgent 需要 model/api_key 等 LLM 配置
   - What's unclear: 这些配置从哪里获取——workflow 级别的全局 config？还是要求用户在 steps 中声明？
   - Recommendation: 在 workflow.yaml 中增加 `reflect_config` 字段（与 WorkflowSchema 其他全局配置一致），允许用户指定 model/api_key/base_url

---

## Sources

### Primary (HIGH confidence)
- Python 官方文档 `asyncio.wait_for()` / `asyncio.timeout()` — https://docs.python.org/3/library/asyncio-task.html
- Python `os.replace()` 原子性 — stdlib 文档（POSIX rename(2) 语义，无需额外 source）
- `tempfile.NamedTemporaryFile` + 原子写入模式 — stdlib 文档

### Secondary (MEDIUM confidence)
- asyncio 周期任务模式（`while True: sleep + task`）— https://superfastpython.com/asyncio-periodic-task/
- 原子文件写入实践 — https://python.plainenglish.io/simple-safe-atomic-writes-in-python3-44b98830a013
- asyncio.timeout() vs wait_for() 对比 — https://www.dataleadsfuture.com/why-taskgroup-and-timeout-are-so-crucial-in-python-3-11-asyncio/

### Tertiary (LOW confidence)
- BM25S 性能对比（"500x faster than rank-bm25"）— https://bm25s.github.io/ （未深入验证，但不影响决策：我们不用 BM25）

---

## Metadata

**Confidence breakdown:**
- 心跳超时实现（asyncio.wait_for）: HIGH — 官方 Python 文档直接验证
- HeartbeatMonitor 状态注册表设计: HIGH — 基于现有 SharedState 模式，无新依赖
- FileMemoryStore JSONL + 字符串匹配: HIGH — 简单模式，无外部依赖
- CapabilitiesManager 原子写入: HIGH — tempfile+os.replace 是 stdlib 标准原子写入模式
- ReflectorAgent 后置钩子集成: MEDIUM — 需要在 engine.py 中添加后置钩子逻辑，集成点需要设计谨慎
- WorkflowSchema 扩展向后兼容: HIGH — Pydantic 带默认值字段完全向后兼容

**Research date:** 2026-03-15
**Valid until:** 2026-04-15（asyncio stdlib 稳定，30 天有效）
