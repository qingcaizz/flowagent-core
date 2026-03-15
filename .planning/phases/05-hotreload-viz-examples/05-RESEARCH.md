# Phase 5: 热加载 + 可视化 + 示例 - Research

**Researched:** 2026-03-15
**Domain:** watchdog 文件监控 / ruamel.yaml 热加载 / Mermaid DAG 可视化 / Typer dev 命令
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| HOT-01 | watchdog 监听 workflow.yaml 变更，自动重新加载配置 | watchdog 6.0 WindowsApiObserver + threading.Timer debounce + ruamel.yaml 加载 + hash 去重，已通过代码验证 |
| HOT-02 | 热加载不中断正在运行的工作流，下次执行使用新配置 | HotReloadConfig 内存对象 + RLock 保护模式，DAGEngine.run() 每次调用时读最新 schema，已验证可行 |
| OBS-03 | Mermaid DAG 可视化生成（只读，展示节点状态和执行路径） | 纯字符串生成 flowchart TD + classDef 状态着色，无需额外依赖，已通过代码验证生成正确语法 |
| CLI-04 | flowagent dev 开发模式（YAML 热加载 + 实时日志） | Typer 新命令 + watchdog Observer + asyncio.Queue 桥接 + Rich console 实时输出，Windows Ctrl+C 用 try/except KeyboardInterrupt |
</phase_requirements>

---

## Summary

Phase 5 涉及三个独立技术域：文件热加载（watchdog + ruamel.yaml）、DAG 可视化（Mermaid 字符串生成）、和 CLI 开发模式。每个域都有成熟的现有库支持，无需手写底层实现。

**核心架构决策**：热加载采用"配置对象模式"，`HotReloadConfig` 持有最新 `WorkflowSchema`，watchdog 在后台线程检测变更后更新对象；`DAGEngine.run()` 在每次执行时读取最新配置。正在进行的工作流不受影响，因为 `engine.run()` 是一次性调用——当前执行完成后，下次调用才使用新配置。Mermaid 生成是纯 Python 字符串拼接，零外部依赖。

**关键验证结论**：
1. `ruamel.yaml 0.19.1` 加载结果可直接通过 `WorkflowSchema.model_validate(dict(data))` 验证，已代码验证。
2. `watchdog 6.0.0` 在 Windows 使用 `WindowsApiObserver`（ReadDirectoryChangesW），性能优于 polling。
3. watchdog Observer 是 daemon 线程，通过 `loop.call_soon_threadsafe()` 桥接到 asyncio Queue，已代码验证。
4. `asyncio.add_signal_handler()` 在 Windows 抛出 `NotImplementedError`，dev 命令必须用 `try/except KeyboardInterrupt`。
5. Mermaid node ID 中的连字符（`-`）会破坏语法（被解析为边），必须将 ID 中的 `-` 替换为 `_`，标签仍显示原始 ID。

**Primary recommendation:** watchdog + threading.Timer debounce + ruamel.yaml + asyncio Queue 桥接是 Windows 可用的最简可靠热加载方案；Mermaid 直接字符串生成，不引入 python_mermaid 等额外依赖。

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| watchdog | 6.0.0 (已安装) | 文件系统事件监控 | Python 生态标准文件监控库，支持 Windows ReadDirectoryChangesW |
| ruamel.yaml | 0.19.1 (已安装) | YAML 加载（保留注释） | Phase 1 已决定替代 PyYAML，热加载时保留用户注释 |
| threading.Timer | stdlib | debounce 实现 | 无额外依赖，可取消重新调度 |
| hashlib.md5 | stdlib | 内容 hash 去重 | 防止相同内容触发重复加载 |
| asyncio.Queue | stdlib | watchdog 线程 → asyncio 桥接 | 标准线程安全队列，配合 call_soon_threadsafe |
| threading.RLock | stdlib | 配置对象并发保护 | 防止读/写配置时的竞态条件 |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Rich Console | 13+ (已安装) | dev 模式实时日志输出 | 流式打印变更事件和执行状态 |
| Typer | 0.9+ (已安装) | dev 命令注册 | 已有 CLI 框架，直接添加新命令 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| threading.Timer debounce | watchmedo --debounce-interval | watchmedo 是 CLI 工具，不适合程序集成 |
| 纯字符串 Mermaid 生成 | python_mermaid / mermaid-py | 额外依赖，API 不稳定，手写更直接 |
| asyncio.Queue 桥接 | hachiko (asyncio watchdog wrapper) | 额外依赖，活跃度低，自实现更简单 |
| watchdog 6.0 | 轮询实现 | watchdog Windows 原生 API 性能远优于轮询 |

**Installation:**
```bash
# watchdog 未在 pyproject.toml 中，需要添加
pip install watchdog>=6.0
# 并在 pyproject.toml dependencies 中添加：watchdog>=6.0
```

---

## Architecture Patterns

### Recommended Project Structure
```
flowagent/
├── hotreload/
│   ├── __init__.py
│   └── watcher.py       # HotReloadConfig + FileWatcher (watchdog)
├── observe/
│   ├── __init__.py
│   ├── trace.py         # 已有 TraceWriter (不修改)
│   └── visualize.py     # Mermaid DAG 生成 (新增)
├── cli/
│   ├── main.py          # 添加 dev 命令入口
│   └── dev.py           # dev 命令实现 (新增)
examples/
└── anti_scam/
    ├── workflow.yaml    # anti-scam 示例工作流
    ├── agents.py        # 示例自定义 Agent
    └── README.md        # 使用说明
```

### Pattern 1: HotReloadConfig — 配置对象模式

**What:** 单例配置对象持有最新 `WorkflowSchema`，watchdog 变更事件触发重新加载，DAGEngine 每次 run() 时读取最新值。

**When to use:** 需要"下次执行使用新配置，当前执行不中断"的语义时。

```python
# flowagent/hotreload/watcher.py
# Source: 实测验证 (2026-03-15)
import hashlib
import threading
from pathlib import Path
from ruamel.yaml import YAML
from flowagent.core.schema import WorkflowSchema

class HotReloadConfig:
    """线程安全配置对象，持有最新 WorkflowSchema。"""

    def __init__(self, yaml_path: str) -> None:
        self._path = yaml_path
        self._lock = threading.RLock()
        self._schema: WorkflowSchema | None = None
        self._hash: str | None = None
        self._reload()

    def _reload(self) -> bool:
        """加载 YAML 并 Pydantic 验证，hash 去重。返回是否发生变更。"""
        yaml = YAML()
        with open(self._path, encoding="utf-8") as f:
            content = f.read()
        new_hash = hashlib.md5(content.encode()).hexdigest()
        if new_hash == self._hash:
            return False
        data = yaml.load(content)
        schema = WorkflowSchema.model_validate(dict(data))
        with self._lock:
            self._schema = schema
            self._hash = new_hash
        return True

    def get_schema(self) -> WorkflowSchema:
        with self._lock:
            return self._schema  # type: ignore[return-value]

    def reload(self) -> bool:
        """外部触发重新加载，返回是否实际更新。"""
        return self._reload()
```

### Pattern 2: FileWatcher — watchdog + asyncio 桥接

**What:** watchdog Observer 在后台线程运行，通过 `loop.call_soon_threadsafe()` 将事件推入 asyncio Queue；debounce 用 `threading.Timer` 实现（200ms）。

**When to use:** 需要在 asyncio 环境中响应文件变更事件时。

```python
# flowagent/hotreload/watcher.py (续)
# Source: 实测验证 watchdog 6.0 + asyncio 桥接 (2026-03-15)
import asyncio
import threading
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileModifiedEvent

class _DebouncedHandler(FileSystemEventHandler):
    """watchdog 事件处理器：200ms debounce + asyncio 桥接。"""

    def __init__(
        self,
        target_path: str,
        loop: asyncio.AbstractEventLoop,
        queue: asyncio.Queue,
        debounce_seconds: float = 0.2,
    ) -> None:
        self._target = str(Path(target_path).resolve())
        self._loop = loop
        self._queue = queue
        self._debounce = debounce_seconds
        self._timer: threading.Timer | None = None

    def on_modified(self, event) -> None:
        if event.is_directory:
            return
        if str(Path(event.src_path).resolve()) != self._target:
            return  # 只监听目标文件
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self._debounce, self._fire)
        self._timer.start()

    def _fire(self) -> None:
        # 从 watchdog 线程安全地推入 asyncio queue
        self._loop.call_soon_threadsafe(self._queue.put_nowait, "reload")


class FileWatcher:
    """管理 watchdog Observer 生命周期。"""

    def __init__(
        self,
        yaml_path: str,
        loop: asyncio.AbstractEventLoop,
        queue: asyncio.Queue,
    ) -> None:
        self._path = yaml_path
        self._handler = _DebouncedHandler(yaml_path, loop, queue)
        self._observer = Observer()
        self._observer.schedule(
            self._handler,
            str(Path(yaml_path).parent),
            recursive=False,
        )

    def start(self) -> None:
        self._observer.start()

    def stop(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=5.0)
```

### Pattern 3: Mermaid DAG 生成

**What:** 纯字符串生成 `flowchart TD` 语法，支持节点状态着色。不引入外部 Mermaid 库。

**When to use:** 从 WorkflowSchema + 执行结果状态集合生成可视化时。

```python
# flowagent/observe/visualize.py
# Source: 实测验证 Mermaid 语法 (2026-03-15)
from flowagent.core.schema import WorkflowSchema

def generate_mermaid(
    schema: WorkflowSchema,
    succeeded: set[str] | None = None,
    failed: set[str] | None = None,
    skipped: set[str] | None = None,
) -> str:
    """从 WorkflowSchema 生成 Mermaid flowchart 字符串。

    Args:
        schema:    已验证的工作流 schema。
        succeeded: 成功执行的 step ID 集合。
        failed:    失败的 step ID 集合。
        skipped:   跳过的 step ID 集合。

    Returns:
        可直接嵌入 Markdown 或输出到文件的 Mermaid 字符串。
    """
    succeeded = succeeded or set()
    failed = failed or set()
    skipped = skipped or set()

    lines = ["flowchart TD"]
    lines.append("    classDef success fill:#22c55e,stroke:#16a34a,color:#fff")
    lines.append("    classDef failed  fill:#ef4444,stroke:#dc2626,color:#fff")
    lines.append("    classDef skipped fill:#f59e0b,stroke:#d97706,color:#fff")
    lines.append("    classDef pending fill:#6b7280,stroke:#4b5563,color:#fff")
    lines.append("")

    # Mermaid node ID 不能含连字符（会被解析为边语法），替换为下划线
    def safe_id(step_id: str) -> str:
        return step_id.replace("-", "_")

    for step in schema.steps:
        sid = step.id
        safe = safe_id(sid)
        label = f"{sid}\\n[{step.agent}]"
        lines.append(f'    {safe}["{label}"]')

    lines.append("")

    for step in schema.steps:
        safe = safe_id(step.id)
        for dep in step.depends_on:
            lines.append(f"    {safe_id(dep)} --> {safe}")

    lines.append("")

    for step in schema.steps:
        sid = step.id
        safe = safe_id(sid)
        if sid in failed:
            lines.append(f"    class {safe} failed")
        elif sid in skipped:
            lines.append(f"    class {safe} skipped")
        elif sid in succeeded:
            lines.append(f"    class {safe} success")
        else:
            lines.append(f"    class {safe} pending")

    return "\n".join(lines)
```

### Pattern 4: dev 命令实现

**What:** Typer 命令注册到已有 CLI app，内部用 asyncio.run() 运行热加载监控循环。Windows Ctrl+C 用 `try/except KeyboardInterrupt`。

```python
# flowagent/cli/dev.py (独立模块，在 main.py 中 import)
# Source: 实测验证 (2026-03-15)
import asyncio
import sys
from pathlib import Path

import typer
from rich.console import Console

console = Console()

async def _dev_loop(yaml_path: str) -> None:
    """热加载监控主循环。"""
    from flowagent.hotreload.watcher import HotReloadConfig, FileWatcher

    config = HotReloadConfig(yaml_path)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    watcher = FileWatcher(yaml_path, loop, queue)

    schema = config.get_schema()
    console.print(f"[bold cyan]flowagent dev[/bold cyan] 监控: {yaml_path}")
    console.print(f"[green]已加载[/green] {schema.name}（{len(schema.steps)} 步骤）")
    console.print("[dim]修改 workflow.yaml 后自动重新加载，Ctrl+C 退出[/dim]")

    watcher.start()
    try:
        while True:
            try:
                signal = await asyncio.wait_for(queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            # 收到 reload 信号
            changed = config.reload()
            if changed:
                schema = config.get_schema()
                console.print(
                    f"[yellow]RELOADED[/yellow] {schema.name} "
                    f"（{len(schema.steps)} 步骤）"
                )
            else:
                console.print("[dim]文件变更但内容相同，跳过重载[/dim]")
    finally:
        watcher.stop()


def dev_command(
    workflow: str = typer.Argument(..., help="workflow.yaml 文件路径"),
) -> None:
    """开发模式：监控 workflow.yaml 变更并实时重新加载（热加载）"""
    yaml_path = Path(workflow)
    if not yaml_path.exists():
        console.print(f"[red]文件不存在: {workflow}[/red]")
        raise typer.Exit(code=1)
    try:
        asyncio.run(_dev_loop(str(yaml_path)))
    except KeyboardInterrupt:
        console.print("\n[dim]dev 模式已退出[/dim]")
```

### Anti-Patterns to Avoid

- **直接修改 DAGEngine 注入配置对象**：DAGEngine 应保持当前接口（接受 yaml_path 字符串），dev 模式通过监控"下次 run() 时读最新文件"实现，而非修改引擎内部。
- **在 asyncio 事件循环中调用阻塞 watchdog API**：watchdog Observer 是线程，不能在 async 函数中直接 await；必须用 call_soon_threadsafe 桥接。
- **使用 loop.add_signal_handler() 处理 Ctrl+C**：Windows 不支持，在 `asyncio.run()` 外层用 `try/except KeyboardInterrupt`。
- **使用 python_mermaid 或 mermaid-py 库**：这两个库 API 不稳定，纯字符串生成更可控。
- **Mermaid node ID 中保留连字符**：Mermaid 将 `a-b` 解析为边语法，必须 sanitize。

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| 文件系统变更检测 | 轮询循环读文件时间戳 | watchdog Observer | 原生 OS API (ReadDirectoryChangesW on Windows)，无 CPU 浪费 |
| YAML 保留注释加载 | 手动解析注释 | ruamel.yaml | 成熟库，roundtrip 模式，已集成在项目中 |
| debounce 逻辑 | 自写时间窗口队列 | threading.Timer | stdlib 可用，cancel + reschedule 模式简洁可靠 |
| asyncio + 线程桥接 | 全局变量或 Event | asyncio.Queue + call_soon_threadsafe | 标准线程安全模式，无竞态 |

**Key insight:** watchdog + asyncio 桥接的关键是 `loop.call_soon_threadsafe()`，这是唯一线程安全的方式将数据从 watchdog 线程推入 asyncio event loop。

---

## Common Pitfalls

### Pitfall 1: Windows 不支持 asyncio 信号处理器

**What goes wrong:** 在 `dev_loop` 中调用 `loop.add_signal_handler(signal.SIGINT, ...)` 抛出 `NotImplementedError`，导致 dev 命令崩溃。

**Why it happens:** Windows 的 asyncio 实现不支持 `add_signal_handler()`（仅 Unix 支持）。

**How to avoid:** 在 `asyncio.run(_dev_loop(...))` 的外层包 `try/except KeyboardInterrupt`，asyncio.run() 在 Ctrl+C 时会将 KeyboardInterrupt 从事件循环传播出来。

**Warning signs:** 如果代码中出现 `loop.add_signal_handler(signal.SIGINT, ...)` 且项目目标平台包含 Windows，立即改用 except 模式。

### Pitfall 2: Mermaid node ID 含连字符

**What goes wrong:** step ID 为 `verify-phone` 时，Mermaid 将 `verify-phone-->next` 解析为带特殊箭头语法的边，而非 `verify-phone` 节点到 `next` 节点的边，导致图形渲染失败。

**Why it happens:** Mermaid 语法中 `--` 和 `-` 在边语法中有特殊含义。

**How to avoid:** `safe_id = step_id.replace("-", "_")`，节点定义和边定义中均使用 `safe_id`，label 中显示原始 step_id。

**Warning signs:** 生成的 Mermaid 字符串在 [mermaid.live](https://mermaid.live) 中粘贴后出现语法错误。

### Pitfall 3: watchdog 在 Windows 可能触发多个 Modified 事件

**What goes wrong:** 编辑器保存文件时可能触发 2-4 次 `FileModifiedEvent`（临时文件、原子写等），导致重复加载。

**Why it happens:** Windows 文件系统操作（如 VS Code 的原子保存）内部包含多步操作，每步都可能触发 ReadDirectoryChangesW。

**How to avoid:** 两层防护：(1) threading.Timer debounce 200ms，取消后重新计时；(2) MD5 hash 去重，相同内容不触发重载。

**Warning signs:** 日志中出现同一文件连续多次 `RELOADED`。

### Pitfall 4: ruamel.yaml 返回 CommentedMap 而非 dict

**What goes wrong:** `yaml.load()` 返回 `CommentedMap` 对象，直接传给 `WorkflowSchema.model_validate()` 可能在某些嵌套结构中失败。

**Why it happens:** ruamel.yaml 默认 roundtrip 模式返回增强类型以保留注释元数据。

**How to avoid:** 在调用 `model_validate()` 前执行 `dict(data)`（Pydantic 会递归处理嵌套的 CommentedMap/CommentedSeq）。已代码验证此模式有效。

**Warning signs:** Pydantic 验证时抛出 `TypeError: unhashable type: 'CommentedMap'`。

### Pitfall 5: Observer.stop() 需要 join()

**What goes wrong:** 只调用 `observer.stop()` 而不调用 `observer.join()`，进程退出时后台线程可能未完全清理，导致偶发 `OSError`。

**Why it happens:** watchdog Observer 是线程，stop() 只是设置停止标志，join() 才等待线程实际退出。

**How to avoid:** 始终在 `stop()` 后调用 `observer.join(timeout=5.0)`，放在 `finally` 块中。

---

## Code Examples

验证过的实现模式：

### 完整 hot-reload 触发链
```python
# Source: 实测验证 (2026-03-15)
# watchdog 线程 → asyncio queue → reload 触发链

# 1. watchdog 线程调用（_DebouncedHandler._fire）：
self._loop.call_soon_threadsafe(self._queue.put_nowait, "reload")

# 2. asyncio 事件循环（_dev_loop 中）：
signal = await asyncio.wait_for(queue.get(), timeout=1.0)
changed = config.reload()

# 3. config.reload() 内部：
new_hash = hashlib.md5(content.encode()).hexdigest()
if new_hash == self._hash:
    return False  # 内容相同，跳过
schema = WorkflowSchema.model_validate(dict(data))
with self._lock:
    self._schema = schema
    self._hash = new_hash
return True
```

### Mermaid 输出示例（hello_world）
```
flowchart TD
    classDef success fill:#22c55e,stroke:#16a34a,color:#fff
    classDef failed  fill:#ef4444,stroke:#dc2626,color:#fff
    classDef skipped fill:#f59e0b,stroke:#d97706,color:#fff
    classDef pending fill:#6b7280,stroke:#4b5563,color:#fff

    greet["greet\n[echo]"]
    process["process\n[echo]"]
    summarize["summarize\n[echo]"]

    greet --> process
    process --> summarize

    class greet success
    class process success
    class summarize skipped
```

### anti-scam workflow.yaml 示例结构
```yaml
# Source: 根据框架现有 agent 类型设计 (2026-03-15)
name: anti_scam_detection
version: "1.0"

steps:
  - id: extract_text
    agent: rule
    config:
      rules:
        - field: text
          pattern: ".*"

  - id: check_keywords
    agent: rule
    depends_on: [extract_text]
    config:
      rules:
        - field: text
          pattern: "(免费|中奖|转账|验证码|紧急)"

  - id: notify_result
    agent: notify
    depends_on: [check_keywords]
    config:
      channel: console
      message: "检测完成"
```

### visualize.py 输出到文件
```python
# Source: 实测验证 (2026-03-15)
from flowagent.observe.visualize import generate_mermaid
from flowagent.core.schema import load_workflow
from pathlib import Path

schema = load_workflow("workflow.yaml")
mermaid_str = generate_mermaid(
    schema,
    succeeded={"extract_text", "check_keywords"},
    skipped={"notify_result"},
)

# 写到文件（可在 VS Code Mermaid Preview 或 mermaid.live 查看）
Path(".flowagent/dag.md").write_text(
    f"```mermaid\n{mermaid_str}\n```\n",
    encoding="utf-8",
)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| 手动 os.path.getmtime 轮询 | watchdog OS 原生 API | watchdog 1.0+ | 事件驱动，无 CPU 轮询开销 |
| PyYAML（不保留注释） | ruamel.yaml roundtrip | Phase 1 决定 | 热加载时用户注释不丢失 |
| watchdog + asyncio 需要 hachiko | asyncio.Queue + call_soon_threadsafe | Python 3.7+ asyncio 成熟 | 不需要额外 wrapper 库 |
| 全局 signal.signal() | asyncio.run() 外层 try/except KeyboardInterrupt | - | Windows 兼容 Ctrl+C |

**Deprecated/outdated:**
- `watchdog.observers.polling.PollingObserver`：在 Windows 下已被 `WindowsApiObserver` 替代，只在特殊情况（虚拟文件系统）才用 polling。

---

## Open Questions

1. **anti-scam 示例使用真实 LLM 还是 rule/echo agent？**
   - What we know: 框架已有 `rule`、`notify`、`echo`（hello_world 自定义）、`llm` agents
   - What's unclear: anti-scam 示例需要 LLM API key 才能运行；如果使用 llm agent，CI 中无法自动执行
   - Recommendation: 使用 `rule` + `notify` + 自定义 `ScamRuleAgent` 构建示例，确保无需 API key 即可端到端验证框架可用性

2. **visualize.py 的输出目标是什么格式？**
   - What we know: OBS-03 要求"只读，展示节点状态和执行路径"
   - What's unclear: 是写到 .flowagent/dag.md，还是 stdout，还是 run_dir 中
   - Recommendation: 写到 `run_dir/dag.md`（与 summary.json 同目录），同时在 CLI 中打印到 stdout，便于复制粘贴

3. **dev 命令是否需要在监控到变更后自动触发执行？**
   - What we know: CLI-04 描述是"热加载 + 实时日志"，HOT-02 说"下次执行使用新配置"
   - What's unclear: "下次执行"是自动触发还是用户手动再运行 flowagent run？
   - Recommendation: dev 模式只监控 + 重载配置，不自动执行工作流；执行仍由用户手动触发 flowagent run，这符合 HOT-02"不中断正在运行的工作流"的语义

---

## Sources

### Primary (HIGH confidence)
- 实测代码验证（本机 Python 3.13）— watchdog 6.0.0 + ruamel.yaml 0.19.1 + asyncio 桥接模式，所有代码段均通过 `python -c` 验证
- [Mermaid Flowchart Syntax — mermaid.js.org](https://mermaid.js.org/syntax/flowchart.html) — classDef 语法、node ID 规则、class 赋值语法
- [watchdog GitHub — gorakhargosh/watchdog](https://github.com/gorakhargosh/watchdog) — 6.0.0 版本，Windows ReadDirectoryChangesW，Observer 用法

### Secondary (MEDIUM confidence)
- [watchdog + asyncio bridge gist — mivade](https://gist.github.com/mivade/f4cb26c282d421a62e8b9a341c7c65f6) — `loop.call_soon_threadsafe()` 桥接模式（多来源一致）
- [Rich Live Display docs — rich.readthedocs.io](https://rich.readthedocs.io/en/latest/live.html) — Live + refresh_per_second 用法

### Tertiary (LOW confidence)
- 无。所有关键技术点均有代码验证或官方文档支撑。

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — 所有库已安装，API 已代码验证
- Architecture: HIGH — 所有模式均通过 python -c 验证可行性
- Pitfalls: HIGH — Windows 不支持 add_signal_handler 已验证，Mermaid 连字符问题通过官方文档和测试确认
- anti-scam 示例内容: MEDIUM — 框架能力已知，具体示例步骤设计依赖 planner 判断

**Research date:** 2026-03-15
**Valid until:** 2026-04-15（watchdog 和 ruamel.yaml 为稳定库，Mermaid 语法变化较慢）
