# Requirements: FlowAgent

**Defined:** 2026-03-15
**Core Value:** 自然语言描述场景 → LLM 自动生成可执行的完整工作流配置

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Core Engine

- [x] **CORE-01**: 用户可通过 workflow.yaml 定义完整的多 Agent 工作流（agents、nodes、edges、settings）
- [x] **CORE-02**: 引擎按拓扑排序执行 DAG 节点，同层节点并行执行
- [x] **CORE-03**: 条件边支持安全表达式评估（AST 白名单，非 eval），跳过不满足条件的节点
- [x] **CORE-04**: SharedState 提供点号路径访问（state.step1.data），Agent 间通过 state 共享数据
- [x] **CORE-05**: Pydantic v2 Schema 验证 workflow.yaml，非法配置给出清晰错误信息
- [x] **CORE-06**: Agent 注册表支持装饰器注册和 importlib 动态加载

### Agents

- [x] **AGNT-01**: BaseAgent 抽象类定义统一的 run(ctx) → AgentResult 接口
- [x] **AGNT-02**: LLMAgent 支持 OpenAI 兼容 API（含 Zhipu、DeepSeek 等国内模型，通过 base_url 覆盖）
- [x] **AGNT-03**: LLMAgent 支持 Jinja2 模板渲染 prompt，变量从 AgentContext 注入
- [x] **AGNT-04**: RuleAgent 支持 JSON 规则匹配引擎
- [x] **AGNT-05**: NotifyAgent 支持 Webhook 通知
- [x] **AGNT-06**: ReflectorAgent 读取执行链路 → LLM 分析 → 更新 capabilities.md

### Memory

- [x] **MEM-01**: FileMemoryStore 提供长期记忆的读写和搜索能力
- [x] **MEM-02**: capabilities.md 管理器支持读取、更新和按关键词检索
- [x] **MEM-03**: 记忆系统按 workflow 实例隔离，不同运行互不干扰

### Heartbeat

- [x] **BEAT-01**: asyncio 协程心跳监控，定时检测 Agent 存活状态
- [x] **BEAT-02**: Agent 超时自动触发回调（日志告警 + 可配置的超时处理策略）
- [x] **BEAT-03**: 心跳状态可通过 API 查询（用于 CLI 展示）

### Generate

- [x] **GEN-01**: 用户用自然语言描述业务场景，LLM 自动生成合法的 workflow.yaml
- [x] **GEN-02**: 生成器使用 few-shot 示例 + Pydantic Schema 描述引导 LLM 输出
- [x] **GEN-03**: 生成的 YAML 必须通过 Schema 验证，不合法时自动重试修复
- [x] **GEN-04**: 同时生成 prompt 模板文件和 config 配置

### Observe

- [x] **OBS-01**: 每步执行后写入 stepN.json（含输入、输出、耗时、状态）
- [x] **OBS-02**: 整个工作流运行记录写入 JSONL 格式日志
- [x] **OBS-03**: Mermaid DAG 可视化生成（只读，展示节点状态和执行路径）

### CLI

- [x] **CLI-01**: `flowagent new` 通过 Rich 交互引导创建工作流项目
- [x] **CLI-02**: `flowagent run <workflow.yaml>` 执行工作流
- [x] **CLI-03**: `flowagent validate <workflow.yaml>` 校验配置合法性
- [x] **CLI-04**: `flowagent dev` 开发模式（YAML 热加载 + 实时日志）

### Hot Reload

- [x] **HOT-01**: watchdog 监听 workflow.yaml 变更，自动重新加载配置
- [x] **HOT-02**: 热加载不中断正在运行的工作流，下次执行使用新配置

### Security

- [x] **SEC-01**: Jinja2 使用 SandboxedEnvironment，防止 SSTI 注入
- [x] **SEC-02**: 条件表达式 AST 白名单评估器，只允许比较/逻辑/属性访问操作
- [x] **SEC-03**: LLM 输出统一清洗管线（JSON 解析、think 标签剥离、格式修复）

## v2 Requirements

### Web UI

- **WEB-01**: React Flow 拖拽式工作流编辑器
- **WEB-02**: 实时工作流执行监控面板
- **WEB-03**: Agent 日志和状态可视化

### Advanced Agents

- **ADV-01**: RetrievalAgent 支持向量数据库 RAG 检索
- **ADV-02**: HumanInTheLoop Agent 支持人工断点审批
- **ADV-03**: 子工作流嵌套调用

### Ecosystem

- **ECO-01**: MCP 协议集成
- **ECO-02**: 插件市场（社区 Agent 分享）

## Out of Scope

| Feature | Reason |
|---------|--------|
| GUI 拖拽编辑器 | 二期功能，一期 CLI + Mermaid 只读可视化 |
| LangChain/LlamaIndex 集成 | 保持轻量，不引入重依赖 |
| 分布式多机部署 | 一期单机运行，降低复杂度 |
| 付费 SaaS 功能 | 开源优先 |
| 实时聊天/对话式 Agent | 不是 FlowAgent 的定位，专注工作流编排 |
| React Flow 可视化 | 二期功能 |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| CORE-01 | Phase 1 | Complete |
| CORE-02 | Phase 2 | Complete |
| CORE-03 | Phase 2 | Complete |
| CORE-04 | Phase 1 | Complete |
| CORE-05 | Phase 1 | Complete |
| CORE-06 | Phase 1 | Complete |
| AGNT-01 | Phase 1 | Complete |
| AGNT-02 | Phase 2 | Complete |
| AGNT-03 | Phase 2 | Complete |
| AGNT-04 | Phase 2 | Complete |
| AGNT-05 | Phase 2 | Complete |
| AGNT-06 | Phase 3 | Complete |
| MEM-01 | Phase 3 | Complete |
| MEM-02 | Phase 3 | Complete |
| MEM-03 | Phase 3 | Complete |
| BEAT-01 | Phase 3 | Complete |
| BEAT-02 | Phase 3 | Complete |
| BEAT-03 | Phase 3 | Complete |
| GEN-01 | Phase 4 | Complete |
| GEN-02 | Phase 4 | Complete |
| GEN-03 | Phase 4 | Complete |
| GEN-04 | Phase 4 | Complete |
| OBS-01 | Phase 1 | Complete |
| OBS-02 | Phase 1 | Complete |
| OBS-03 | Phase 5 | Complete |
| CLI-01 | Phase 4 | Complete |
| CLI-02 | Phase 4 | Complete |
| CLI-03 | Phase 4 | Complete |
| CLI-04 | Phase 5 | Complete |
| HOT-01 | Phase 5 | Complete |
| HOT-02 | Phase 5 | Complete |
| SEC-01 | Phase 2 | Complete |
| SEC-02 | Phase 2 | Complete |
| SEC-03 | Phase 2 | Complete |

**Coverage:**
- v1 requirements: 34 total
- Mapped to phases: 34
- Unmapped: 0 ✓

---
*Requirements defined: 2026-03-15*
*Last updated: 2026-03-15 after roadmap creation (CORE-02 reassigned Phase 1 -> Phase 2)*
