# Phase 2: 内置 Agent + 条件分支 - Context

**Gathered:** 2026-03-15
**Status:** Ready for planning

<domain>
## Phase Boundary

实现 LLMAgent、RuleAgent、NotifyAgent 三种内置 Agent 类型，引擎从顺序执行扩展为 DAG 分层并行执行，支持条件边路由，安全层防护（Jinja2 沙箱 + LLM 输出清洗）。

不包含：心跳监控、记忆存储、自然语言生成工作流（分别属于 Phase 3/4）。

</domain>

<decisions>
## Implementation Decisions

### LLM Agent 配置设计
- Prompt 支持两种方式：内联 `prompt` 和外部文件 `prompt_file`（.j2），二选一
- 变量通过 Jinja2 模板注入，context 来自 SharedState
- 模型在每个 step 的 `params.model` 中指定，无全局默认（每步显式声明）
- 重试策略、fallback 模型、输出格式处理由 Claude 设计

### 条件边表达式语法
- 表达式风格、条件在 YAML 中的位置、条件不满足时的跳过语义由 Claude 设计
- **锁定决策：条件表达式评估出错（如引用不存在的字段）视为执行失败，触发 fail-fast**

### 并行执行行为
- **锁定决策：同层并行节点失败时，等待全部完成（wait-all），不立即取消其他节点**
- **锁定决策：支持可配置并发上限 `max_concurrency`，防止 API 过载**
- 同层全部完成后若有失败的后续层处理策略、结果写入 SharedState 方式由 Claude 设计

### RuleAgent + NotifyAgent 接口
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

</decisions>

<specifics>
## Specific Ideas

- Prompt 模板示例参考了 `prompt_file: prompts/analyze.j2` 的文件组织方式
- 并发上限配置风格参考 `config.max_concurrency: 5`

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 02-builtin-agents-conditions*
*Context gathered: 2026-03-15*
