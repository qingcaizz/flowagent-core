# Roadmap: FlowAgent

## Overview

FlowAgent 从零到可发布 PyPI 包，分六个阶段交付。Phase 1 构建所有层依赖的骨架（schema、引擎、状态、注册表、Trace），Phase 2 在骨架上实现完整 Agent 类型和安全层，Phase 3 引入生产级可靠性特性（心跳、记忆、自反思），Phase 4 交付核心差异化价值（自然语言生成工作流 + CLI），Phase 5 完善开发者体验（热加载、Mermaid 可视化、dev 模式），Phase 6 通过集成测试和 PyPI 发布完成生产就绪打磨。

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: 骨架与引擎核心** - 构建所有层的基础依赖：schema、SharedState、注册表、DAG 顺序执行引擎、Trace 可观测性 (completed 2026-03-15)
- [x] **Phase 2: 内置 Agent + 条件分支** - 实现 LLMAgent、RuleAgent、NotifyAgent，完整 DAG 并行执行、条件边、安全层 (completed 2026-03-15)
- [x] **Phase 3: 心跳 + 记忆 + 自反思** - HeartbeatMonitor、FileMemoryStore、capabilities.md 管理、ReflectorAgent
 (completed 2026-03-15)
- [x] **Phase 4: 自然语言生成 + CLI** - WorkflowGenerator（few-shot + Pydantic 验证）、CLI new/run/validate 命令 (completed 2026-03-15)
- [x] **Phase 5: 热加载 + 可视化 + 示例** - watchdog 热加载、Mermaid DAG 可视化、flowagent dev 模式、anti-scam 迁移示例 (completed 2026-03-15)
- [x] **Phase 6: 集成测试 + 发布** - E2E 测试套件、PyPI 打包准备、CI 配置 (completed 2026-03-15)

## Phase Details

### Phase 1: 骨架与引擎核心
**Goal**: 开发者可用 workflow.yaml 定义工作流并按 DAG 顺序执行，执行结果通过 stepN.json 可观测
**Depends on**: Nothing (first phase)
**Requirements**: CORE-01, CORE-04, CORE-05, CORE-06, AGNT-01, OBS-01, OBS-02
**Success Criteria** (what must be TRUE):
  1. 用户可编写 workflow.yaml，引擎解析并按节点依赖顺序执行，输出每步结果
  2. SharedState 在节点间正确传递数据，`state.step1.data` 点号路径访问返回期望值
  3. 非法 workflow.yaml（缺字段、类型错误）被 Pydantic 拦截并给出清晰错误信息
  4. BaseAgent 的 run() 接口统一，mock agent 可通过注册表注册并被引擎调用
  5. 每步执行后生成 stepN.json 和 JSONL 运行记录，包含输入、输出、耗时、状态
**Plans**: 4 plans

Plans:
- [ ] 01-01-PLAN.md — schema.py + base.py: 类型基础（Pydantic v2 Schema + BaseAgent ABC）
- [ ] 01-02-PLAN.md — state.py + registry.py: SharedState 点号访问 + Agent 注册表
- [ ] 01-03-PLAN.md — trace.py: stepN.json + JSONL Trace 可观测性
- [ ] 01-04-PLAN.md — engine.py + hello_world: DAG 引擎 + 端到端集成验证

### Phase 2: 内置 Agent + 条件分支
**Goal**: 用户可在工作流中使用 LLM、规则引擎、Webhook 通知节点，同层节点并行执行，条件边安全路由
**Depends on**: Phase 1
**Requirements**: CORE-02, CORE-03, AGNT-02, AGNT-03, AGNT-04, AGNT-05, SEC-01, SEC-02, SEC-03
**Success Criteria** (what must be TRUE):
  1. LLMAgent 调用 OpenAI 兼容 API（含 Zhipu、DeepSeek），Jinja2 模板 prompt 注入 context 变量正确渲染
  2. 同层 DAG 节点并发执行（`asyncio.gather`），执行时间明显小于串行
  3. 条件边表达式（AST 白名单）正确路由，满足条件的分支执行，不满足的跳过
  4. RuleAgent JSON 规则匹配、NotifyAgent Webhook 通知均可独立完成任务
  5. Jinja2 使用 SandboxedEnvironment，注入恶意模板字符串不产生代码执行；LLM 输出经清洗管线去除 think 标签和 markdown fence
**Plans**: 5 plans

Plans:
- [ ] 02-01-PLAN.md — engine.py 分层并行重构 + schema 扩展（condition/max_concurrency）+ 依赖更新
- [ ] 02-02-PLAN.md — LLMAgent（AsyncOpenAI + Jinja2 SandboxedEnvironment）+ LLM 输出清洗管线
- [ ] 02-03-PLAN.md — RuleAgent（JSON 规则匹配）+ NotifyAgent（Webhook 通知）
- [ ] 02-04-PLAN.md — AST 白名单条件评估器（is_safe_expr/safe_eval）+ condition.py 引擎接口
- [ ] 02-05-PLAN.md — 引擎集成条件评估 + SEC-01/02/03 安全层端到端验证

### Phase 3: 心跳 + 记忆 + 自反思
**Goal**: 工作流运行时有存活监控，执行历史可长期保存并按关键词检索，ReflectorAgent 自动分析链路并更新 capabilities
**Depends on**: Phase 2
**Requirements**: BEAT-01, BEAT-02, BEAT-03, MEM-01, MEM-02, MEM-03, AGNT-06
**Success Criteria** (what must be TRUE):
  1. Agent 超时时心跳监控自动触发告警日志，超时策略（继续/中止）可配置
  2. 心跳状态可通过 CLI 查询，展示当前各节点存活状态
  3. FileMemoryStore 跨运行读写记忆，不同 workflow 实例的记忆互相隔离
  4. capabilities.md 按关键词检索返回相关条目，ReflectorAgent 运行后更新 capabilities 内容
**Plans**: 3 plans

Plans:
- [ ] 03-01-PLAN.md — schema 扩展 + HeartbeatMonitor + asyncio.wait_for 超时 + engine 集成
- [ ] 03-02-PLAN.md — flowagent/memory/ 包：FileMemoryStore（JSONL 隔离存储）+ CapabilitiesManager（原子分区读写）
- [ ] 03-03-PLAN.md — ReflectorAgent（注册为 "reflector"）+ DAGEngine 后置钩子集成

### Phase 4: 自然语言生成 + CLI
**Goal**: 用户用自然语言描述业务场景，CLI 引导生成合法 workflow.yaml；`flowagent run/validate/new` 命令可用
**Depends on**: Phase 1（schema 必须稳定）
**Requirements**: GEN-01, GEN-02, GEN-03, GEN-04, CLI-01, CLI-02, CLI-03
**Success Criteria** (what must be TRUE):
  1. 用户输入自然语言描述，生成器输出的 workflow.yaml 通过 Pydantic schema 验证
  2. 生成失败（schema 不合法）时自动重试修复，最终给出可执行配置或明确失败原因
  3. 同时生成配套的 prompt 模板文件和 config 配置，形成完整项目骨架
  4. `flowagent new` 交互引导创建工作流项目，`flowagent run` 执行，`flowagent validate` 校验
**Plans**: 3 plans

Plans:
- [ ] 04-01-PLAN.md — WorkflowGenerator：few-shot + schema 注入 + error-feedback retry（GEN-01/02/03）
- [ ] 04-02-PLAN.md — scaffold_project：项目骨架文件生成（workflow.yaml + prompts/*.j2 + config.yaml）（GEN-04）
- [ ] 04-03-PLAN.md — CLI 三命令（flowagent new/run/validate）+ Rich 交互 + 人工验证 checkpoint（CLI-01/02/03）

### Phase 5: 热加载 + 可视化 + 示例
**Goal**: `flowagent dev` 模式下修改 YAML 实时生效；Mermaid 图展示 DAG 结构；anti-scam 示例验证框架真实可用
**Depends on**: Phase 4
**Requirements**: HOT-01, HOT-02, OBS-03, CLI-04
**Success Criteria** (what must be TRUE):
  1. `flowagent dev` 启动后修改 workflow.yaml，下次执行自动使用新配置，正在运行的工作流不中断
  2. 生成的 Mermaid 图准确反映 DAG 节点结构和执行路径（已执行节点有状态标注）
  3. anti-scam 迁移示例工作流可正常执行，验证框架端到端可用
**Plans**: 4 plans

Plans:
- [ ] 05-01-PLAN.md — flowagent/hotreload/watcher.py：HotReloadConfig + FileWatcher（watchdog + ruamel.yaml + 200ms debounce + hash 去重）（HOT-01, HOT-02）
- [ ] 05-02-PLAN.md — flowagent/observe/visualize.py：generate_mermaid() Mermaid DAG 生成（节点状态 + 执行路径着色）（OBS-03）
- [ ] 05-03-PLAN.md — flowagent/cli/dev.py：flowagent dev 命令（热加载 + 实时日志）（CLI-04）
- [ ] 05-04-PLAN.md — examples/anti_scam/：anti-scam 迁移验证示例 + Phase 5 人工验证 checkpoint

### Phase 6: 集成测试 + 发布
**Goal**: 框架通过 E2E 测试覆盖核心路径，可通过 `pip install flowagent` 安装并运行示例
**Depends on**: Phase 5
**Requirements**: (无新增 v1 需求，覆盖质量和发布准备)
**Success Criteria** (what must be TRUE):
  1. E2E 测试覆盖：顺序执行、并行执行、条件分支、自然语言生成四条核心路径
  2. `pip install flowagent` 安装后 `flowagent --help` 可用，`flowagent run examples/` 成功执行
  3. CI 通过（lint + type check + tests），PyPI 包元数据完整（README、license、classifiers）
**Plans**: 2 plans

Plans:
- [ ] 06-02-PLAN.md — pyproject.toml 完整元数据 + README/LICENSE + GitHub Actions CI（lint→typecheck→test）
- [ ] 06-01-PLAN.md — tests/e2e/：顺序/并行/条件/LLM mock 四条核心路径 E2E 测试套件

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. 骨架与引擎核心 | 4/4 | Complete    | 2026-03-15 |
| 2. 内置 Agent + 条件分支 | 5/5 | Complete    | 2026-03-15 |
| 3. 心跳 + 记忆 + 自反思 | 3/3 | Complete   | 2026-03-15 |
| 4. 自然语言生成 + CLI | 3/3 | Complete   | 2026-03-15 |
| 5. 热加载 + 可视化 + 示例 | 4/4 | Complete   | 2026-03-15 |
| 6. 集成测试 + 发布 | 2/2 | Complete   | 2026-03-15 |
