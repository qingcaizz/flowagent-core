# Architecture Research

**Domain:** Multi-Agent Workflow Framework (通用版)
**Researched:** 2026-03-15
**Confidence:** HIGH (多来源交叉验证：Google ADK 官方文档、LangGraph 官方文档、WebSearch 多篇工业实践文章)

---

## Standard Architecture

### System Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                        CLI / API Layer                            │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────────────┐  │
│  │  cli/    │  │  generate/   │  │  hot_reload / watchdog    │  │
│  │ Typer    │  │  Jinja2 YAML │  │  (watchdog + asyncio)     │  │
│  └────┬─────┘  └──────┬───────┘  └────────────┬──────────────┘  │
└───────┼───────────────┼──────────────────────┼──────────────────┘
        │               │                      │
┌───────▼───────────────▼──────────────────────▼──────────────────┐
│                     Core Engine Layer                             │
│  ┌──────────────┐  ┌────────────┐  ┌─────────────────────────┐  │
│  │ engine.py    │  │ schema.py  │  │  registry.py            │  │
│  │ DAG Scheduler│  │ Pydantic   │  │  Agent Registry         │  │
│  │ asyncio      │  │ YAML Schema│  │  (name → instance map)  │  │
│  └──────┬───────┘  └────────────┘  └─────────────────────────┘  │
│         │                                                         │
│  ┌──────▼──────────────────────────────────────────────────────┐ │
│  │                   state.py  SharedState                      │ │
│  │  (任务上下文 + 步骤输出 + 反馈 + 并发安全写入 asyncio.Lock) │ │
│  └─────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────┬───────────────────────────┘
                                       │
┌──────────────────────────────────────▼───────────────────────────┐
│                       Agents Layer                                │
│  ┌──────────┐ ┌────────────┐ ┌──────────────┐ ┌──────────────┐  │
│  │ LLMAgent │ │RetrievalAgt│ │  RuleAgent   │ │NotifyAgent   │  │
│  └──────────┘ └────────────┘ └──────────────┘ └──────────────┘  │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │                  base.py  BaseAgent                       │    │
│  │  run(state) → dict  |  name  |  description              │    │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────┬───────────────────────────┘
                                       │
┌──────────────────────────────────────▼───────────────────────────┐
│                 Cross-Cutting Concerns Layer                      │
│  ┌────────────────┐  ┌─────────────────┐  ┌───────────────────┐  │
│  │  memory/       │  │  observe/        │  │  heartbeat/       │  │
│  │  MemoryStore   │  │  trace.py        │  │  monitor.py       │  │
│  │  FileMemory    │  │  visualize.py    │  │  asyncio coro     │  │
│  │  capabilities  │  │  JSONL + Mermaid │  │  健康检查         │  │
│  └────────────────┘  └─────────────────┘  └───────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Communicates With |
|-----------|----------------|-------------------|
| `core/engine.py` | DAG 拓扑解析、节点调度、并发 fan-out/join、任务生命周期管理 | schema, state, registry, observe |
| `core/schema.py` | YAML 工作流定义的 Pydantic 验证（nodes, edges, agent refs） | engine（加载时），generate（生成时） |
| `core/state.py` | SharedState：任务输入 + 每步输出 + 异常 + 反馈，asyncio.Lock 并发安全 | engine（读写），agents（只写），observe（只读） |
| `core/registry.py` | agent name → BaseAgent 实例映射，运行时动态注册/注销 | engine（查找），hot_reload（重注册） |
| `core/hot_reload.py` | watchdog 监听 YAML 文件变更，触发 schema 重解析 + registry 热更新 | schema, registry, engine |
| `agents/base.py` | BaseAgent 抽象：`async run(state) -> dict`、名称、描述、错误处理 | state（读写），memory（可选） |
| `agents/llm_agent.py` | 调用 LLM API（Claude / OpenAI），结构化输出 | base, memory |
| `agents/retrieval_agent.py` | RAG 检索（向量数据库），返回 top-k 相关段落 | base |
| `agents/rule_agent.py` | 纯规则判断（JSON 规则文件），无 LLM 调用，低延迟 | base |
| `agents/notify_agent.py` | 外部通知（邮件 / Webhook / IM），副作用节点 | base |
| `agents/reflector_agent.py` | 分析执行链路，生成反思报告，更新 capabilities | base, memory, observe |
| `memory/store.py` | MemoryStore 接口 + FileMemoryStore 实现，持久化 capabilities.md | agents（读写） |
| `heartbeat/monitor.py` | asyncio 协程定期轮询 engine 状态，发现阻塞/超时任务 | engine（只读状态） |
| `generate/generator.py` | WorkflowGenerator：根据用户描述用 Jinja2 生成 YAML 工作流模板 | schema（验证输出） |
| `observe/trace.py` | 写 stepN.json + JSONL，记录每步输入/输出/耗时 | state（订阅事件） |
| `observe/visualize.py` | 将 DAG schema 转换为 Mermaid 图，供 CLI 展示 | schema（只读） |
| `cli/main.py` | Typer 入口：run / generate / visualize / status 命令 | engine, generate, observe |
| `cli/interactive.py` | Rich 交互式 REPL，实时展示执行进度 | engine（事件流） |

---

## Recommended Project Structure

```
flowagent/
├── core/                      # 调度引擎（最先构建）
│   ├── engine.py              # DAG 调度器，asyncio 驱动
│   ├── schema.py              # Pydantic YAML Schema 定义
│   ├── state.py               # SharedState，并发安全
│   ├── registry.py            # Agent 注册表
│   └── hot_reload.py          # watchdog 热更新
│
├── agents/                    # Agent 实现（核心完成后构建）
│   ├── base.py                # BaseAgent 抽象类
│   ├── llm_agent.py           # LLM 调用 Agent
│   ├── retrieval_agent.py     # RAG 检索 Agent
│   ├── rule_agent.py          # 规则判断 Agent
│   ├── notify_agent.py        # 通知 Agent
│   └── reflector_agent.py     # 反思/自改进 Agent
│
├── memory/                    # 持久化记忆（与 agents 同步构建）
│   ├── store.py               # MemoryStore 接口 + FileMemoryStore
│   └── capabilities.md        # 动态能力规则文件（由 reflector 维护）
│
├── heartbeat/                 # 健康监控（最后构建）
│   └── monitor.py             # asyncio 心跳协程
│
├── generate/                  # 工作流生成（独立，可并行构建）
│   ├── generator.py           # WorkflowGenerator
│   └── templates/             # Jinja2 YAML 模板
│       ├── sequential.yaml.j2
│       ├── parallel.yaml.j2
│       └── loop.yaml.j2
│
├── observe/                   # 可观测性（与 core 同步构建）
│   ├── trace.py               # stepN.json + JSONL 追踪
│   └── visualize.py           # Mermaid DAG 可视化
│
├── cli/                       # CLI 接口（最后构建）
│   ├── main.py                # Typer 主命令
│   ├── run.py                 # 执行命令处理器
│   └── interactive.py         # Rich 交互式界面
│
├── workflows/                 # YAML 工作流定义目录（用户数据）
│   └── example.yaml
│
└── tests/                     # 测试（与各层同步构建）
    ├── test_engine.py
    ├── test_schema.py
    └── test_agents.py
```

### Structure Rationale

- **core/:** 所有其他层的依赖，必须最先稳定。engine + schema + state 三角互依，一起交付
- **agents/:** 依赖 core/state 和 core/registry，核心稳定后开始，可并行添加各种 agent 类型
- **memory/:** 被 agents 依赖，接口设计需要提前锁定，实现可延后
- **observe/:** 横切关注点，trace.py 可在 core 完成后立即接入，不阻塞其他层
- **generate/:** 完全独立，不被其他层依赖，可在任意阶段开发
- **cli/:** 最上层，所有 core/agents/observe 完成后统一接入

---

## Architectural Patterns

### Pattern 1: Shared State as Single Source of Truth

**What:** 所有 Agent 通过同一个 SharedState 对象读写，不直接互相传引用。State 对象持有整个任务上下文，每个 agent 写入自己的 namespace key。

**When to use:** 多 agent 需要访问前置 agent 输出时；需要在执行后重放或审计时。

**Trade-offs:** 优点：调试简单，任何时刻 dump state 即可还原执行现场。缺点：State 对象可能膨胀，需要按 namespace 分区管理，避免全局污染。

**Example:**
```python
# state.py
class SharedState:
    def __init__(self, task_id: str, input_data: dict):
        self._data: dict = {"task_id": task_id, "input": input_data}
        self._lock = asyncio.Lock()

    async def set(self, agent_name: str, key: str, value: Any) -> None:
        async with self._lock:
            self._data[f"{agent_name}.{key}"] = value

    def get(self, agent_name: str, key: str, default=None) -> Any:
        return self._data.get(f"{agent_name}.{key}", default)

# agent 写入
await state.set("llm_agent", "verdict", "fraud")

# 下游 agent 读取
verdict = state.get("llm_agent", "verdict")
```

### Pattern 2: DAG-Driven Execution with Fan-Out/Join

**What:** engine.py 将 YAML 中的 nodes + edges 解析为有向无环图。拓扑排序确定执行顺序。无依赖的节点集合并发执行（asyncio.gather），存在依赖的节点等待前驱完成。

**When to use:** 工作流中存在可并行的独立步骤（如同时执行 retrieval + rule_check）；需要动态分支（Conditional Edge）时。

**Trade-offs:** 优点：并发提升吞吐，YAML 声明式定义易于修改。缺点：并发写 SharedState 需要加锁；循环检测必须在加载时完成。

**Example:**
```python
# engine.py
async def _execute_dag(self, dag: nx.DiGraph, state: SharedState) -> None:
    for level in self._topological_levels(dag):
        # 同一 level 内的节点无依赖，并发执行
        tasks = [self._run_node(node, state) for node in level]
        await asyncio.gather(*tasks)

def _topological_levels(self, dag: nx.DiGraph) -> list[list[str]]:
    """按层次分组：每层内节点互不依赖"""
    ...
```

### Pattern 3: Registry Pattern for Hot-Reloadable Agents

**What:** registry.py 维护 `{name: BaseAgent}` 映射。engine 通过 name 查找 agent，不持有直接引用。watchdog 检测到 YAML 变更后，仅需更新 registry，不需要重启 engine。

**When to use:** 开发阶段需要频繁修改 agent 行为；生产环境需要 zero-downtime 更新 agent 逻辑时。

**Trade-offs:** 优点：解耦 engine 与具体 agent 实现，支持运行时热插拔。缺点：正在执行的任务需要完成后才能切换（不可中途替换），需要版本锁机制。

**Example:**
```python
# registry.py
class AgentRegistry:
    def __init__(self):
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        self._agents[agent.name] = agent

    def get(self, name: str) -> BaseAgent:
        if name not in self._agents:
            raise KeyError(f"Agent '{name}' not found in registry")
        return self._agents[name]

    def reload(self, name: str, new_agent: BaseAgent) -> None:
        """热替换，不影响其他 agent"""
        self._agents[name] = new_agent
```

### Pattern 4: Generator-Critic Loop (Reflector Pattern)

**What:** reflector_agent.py 在任务完成后（或收到用户反馈后）读取完整执行链路，分析根因，生成改进规则并写入 memory/capabilities.md。下次执行时，LLMAgent 读取 capabilities.md 作为 system prompt 的一部分。

**When to use:** 系统需要从错误中学习，逐步提升判断精度；存在持续反馈的应用场景（如反诈、内容审核）。

**Trade-offs:** 优点：实现了从数据驱动的自改进循环。缺点：反思质量依赖 LLM 输出，需要对 capabilities.md 进行版本管理，防止规则腐烂。

---

## Data Flow

### Workflow Execution Flow

```
[用户 / 监控触发]
    │
    ▼
[CLI: cli/run.py]
    │  load YAML workflow
    ▼
[core/schema.py]  ──── Pydantic 验证 ────► 失败 → 报错退出
    │  返回 WorkflowDef
    ▼
[core/engine.py]
    │  创建 SharedState(task_id, input)
    │  构建 DAG (networkx)
    │  拓扑排序 → 分层并发执行
    ▼
[core/registry.py] ──► 按 agent_name 查找 BaseAgent 实例
    │
    ▼
[agents/*.py]  (每步 async run(state) → dict)
    │  写入 state.set(agent_name, key, value)
    │
    ▼
[observe/trace.py]  (每步完成后写 stepN.json + JSONL)
    │
    ▼
[完成] → pipeline_summary.json + JSONL 归档
```

### Feedback & Reflection Flow

```
[用户反馈：误判]
    │
    ▼
[CLI / API]
    │  handle_feedback(task_id, feedback)
    ▼
[agents/reflector_agent.py]
    │  读取 observe/ 中的执行链路
    │  调用 LLM 分析根因
    │  生成 reflection_data (JSON)
    │
    ├─► memory/reflections/{date}-case-{id}.md  (反思报告)
    │
    └─► memory/capabilities.md  (追加新规则)
                │
                ▼
        下次 LLMAgent.run() 时读取，注入 system prompt
```

### Hot Reload Flow

```
[文件系统事件: workflows/*.yaml 修改]
    │
    ▼
[core/hot_reload.py (watchdog FileSystemEventHandler)]
    │  MD5 校验变更
    │
    ▼
[core/schema.py]  重新验证新 YAML
    │
    ▼
[core/registry.py]  重新实例化变更的 agent
    │
    ▼
[下一个新任务使用新配置；进行中任务不受影响]
```

### State Key Namespacing

```
SharedState._data:
{
  "task_id": "abc123",
  "input": { ... },
  "preprocessor.intent_label": "fraud",
  "preprocessor.confidence": 0.92,
  "retrieval_agent.relevant_cases": [...],
  "llm_agent.verdict": "fraud",
  "rule_agent.risk_score": 0.85,
  "notify_agent.notifications_sent": 2
}
```

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| 单机 1-10 并发任务 | asyncio + SharedState (内存)，无需修改，当前设计即满足 |
| 单机 10-100 并发 | SharedState 按 task_id 分片；trace.py 改为异步写，避免 I/O 阻塞主循环 |
| 多机 / 分布式 | SharedState 替换为 Redis；engine 改为 Celery / Ray 分布式调度；observe 改为结构化日志（OpenTelemetry） |

### Scaling Priorities

1. **首先遇到瓶颈：I/O 阻塞** — trace.py 同步写文件会阻塞 asyncio event loop。修复：改为 `aiofiles` 或将写入推入后台队列
2. **其次遇到瓶颈：LLM API 并发限制** — 多任务同时调用 LLM 触发 rate limit。修复：在 llm_agent.py 加 asyncio.Semaphore 限流

---

## Anti-Patterns

### Anti-Pattern 1: Agent 之间直接传引用

**What people do:** `agent2.run(agent1_result)` — 直接把上个 agent 的返回值当参数传下去

**Why it's wrong:** 耦合执行顺序；无法支持并行 fan-out；出错时无法重放单步

**Do this instead:** 每个 agent 写入 SharedState，下游从 state 读取；engine 负责协调顺序

### Anti-Pattern 2: 在 YAML Schema 中内联 Agent 逻辑

**What people do:** 在 workflow YAML 里写 prompt 模板、规则逻辑、API key

**Why it's wrong:** YAML 成为"上帝文件"；无法测试；配置与代码职责混淆

**Do this instead:** YAML 只声明 node 名称、输入/输出 key、依赖关系。具体逻辑在 agents/ 中实现，通过 registry 注入

### Anti-Pattern 3: ReflectorAgent 直接修改执行中的 State

**What people do:** 反思时实时修改 capabilities，影响正在运行的任务

**Why it's wrong:** 竞态条件；当次任务行为不可预期；审计链路断裂

**Do this instead:** 反思结果只写入 `memory/capabilities.md`，下次任务启动时读取。严格隔离"当次执行"和"学习更新"两个生命周期

### Anti-Pattern 4: Engine 持有所有 Agent 实例

**What people do:** `self.agent1 = PreprocessorAgent(); self.agent2 = RetrievalAgent()` — engine 直接实例化所有 agent

**Why it's wrong:** 无法热更新单个 agent；无法按 workflow 组合不同 agent；测试时无法注入 mock

**Do this instead:** engine 通过 `registry.get(name)` 获取 agent；registry 负责生命周期管理

---

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| LLM API (Claude / OpenAI) | llm_agent.py 封装，通过 base.BaseAgent 接口暴露 | 添加 asyncio.Semaphore 限速，避免 429 |
| 向量数据库 (LanceDB / Chroma) | retrieval_agent.py 封装，init 时加载 | schema 变更时需重建索引 |
| 通知服务 (邮件 / Webhook) | notify_agent.py，作为 DAG 末尾节点 | 设置为 "副作用节点"，失败不阻断主链路 |
| watchdog (文件系统) | hot_reload.py 订阅文件事件 | 仅监听 workflows/ 目录，避免监听 observe/ 输出目录产生循环 |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| engine ↔ agents | registry.get(name).run(state) 异步调用 | agents 不应感知 engine 存在 |
| agents ↔ state | state.set() / state.get() 接口 | agents 只写自己的 namespace，不读写他人 namespace |
| engine ↔ observe | 事件回调 / 直接调用 trace.record_step() | trace 是纯写入，不影响执行流 |
| reflector ↔ memory | FileMemoryStore.append_rule() 接口 | 反思写入与读取是异步分离的两个生命周期 |
| hot_reload ↔ engine | registry 热替换，engine 无感知 | 进行中任务使用旧 agent，新任务使用新 agent |

---

## Build Order (Roadmap Implications)

下面是基于组件依赖关系推导出的构建顺序，供路线图阶段划分参考：

```
Phase 1: Core Foundation (必须最先完成)
  schema.py → state.py → registry.py → engine.py (基础 sequential)
  └── 可验证：用 YAML 定义 3 个 mock agent，顺序执行，SharedState 传递正确

Phase 2: Agents Layer (依赖 Phase 1)
  base.py → rule_agent.py → llm_agent.py → retrieval_agent.py → notify_agent.py
  └── 可验证：运行真实 LLM 调用 + RAG 检索的端到端工作流

Phase 3: Observability (依赖 Phase 1，可与 Phase 2 并行)
  trace.py → visualize.py
  └── 可验证：每步生成 stepN.json，CLI 展示 Mermaid DAG

Phase 4: Memory & Reflection (依赖 Phase 2 + Phase 3)
  store.py → reflector_agent.py
  └── 可验证：触发反馈 → 生成反思报告 → capabilities.md 更新 → 下次任务读取

Phase 5: Generator & Hot Reload (独立，可并行)
  generator.py + Jinja2 templates | hot_reload.py
  └── 可验证：修改 YAML → 自动重载 → 新任务使用新配置

Phase 6: CLI & Polish (依赖所有层)
  cli/main.py → cli/interactive.py → heartbeat/monitor.py
  └── 可验证：完整 CLI 流程 + Rich 进度展示 + 心跳监控
```

---

## Sources

- Google ADK 官方文档 — Multi-Agent Patterns (2025): https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/ [HIGH confidence — official]
- LangGraph Architecture Guide 2025: https://latenode.com/blog/ai-frameworks-technical-infrastructure/langgraph-multi-agent-orchestration/langgraph-ai-framework-2025-complete-architecture-guide-multi-agent-orchestration-analysis [MEDIUM confidence — verified with official LangGraph docs]
- Confluent: Four Design Patterns for Event-Driven Multi-Agent Systems: https://www.confluent.io/blog/event-driven-multi-agent-systems/ [MEDIUM confidence — industry practitioner]
- NexAI: AI Agent Architecture Patterns for Scale 2025: https://nexaitech.com/multi-ai-agent-architecutre-patterns-for-scale/ [LOW confidence — WebSearch only]
- Existing antiscam system source code (orchestrator.py, reflector.py): D:/个人项目/mutiagent_trea/ [HIGH confidence — first-party reference]

---
*Architecture research for: FlowAgent — 通用多 Agent 工作流框架*
*Researched: 2026-03-15*
