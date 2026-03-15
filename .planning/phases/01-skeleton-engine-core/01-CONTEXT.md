# Phase 1: 骨架与引擎核心 - Context

**Gathered:** 2026-03-15
**Status:** Ready for planning

<domain>
## Phase Boundary

构建 FlowAgent 的基础骨架：Pydantic v2 workflow schema、SharedState 状态管理、Agent 注册表、DAG 顺序执行引擎、Trace 可观测性。开发者可用 workflow.yaml 定义工作流并按 DAG 顺序执行，执行结果通过 stepN.json 可观测。

并行执行、条件分支、LLM Agent 实现属于 Phase 2。

</domain>

<decisions>
## Implementation Decisions

### YAML Schema 设计
- 扁平声明式结构：所有节点在 steps 列表中平铺，通过 depends_on 声明依赖（类 GitHub Actions 风格）
- Prompt 模板通过相对路径引用外部文件（相对于 workflow.yaml 所在目录），如 `prompt: prompts/classify.txt`
- 每个节点支持 `config` 字段进行内联自定义配置（model、temperature 等参数直接写在 YAML 中）

### 开发者注册 API
- 同时支持装饰器注册和显式注册两种方式
- 装饰器为主要推荐方式：`@register_agent('name')` 装饰类自动注册到全局注册表
- 显式注册为补充：`registry.register('name', AgentClass)` 适用于动态注册场景

### 执行反馈体验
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

</decisions>

<specifics>
## Specific Ideas

- workflow.yaml 整体结构对标 GitHub Actions 风格 — steps 列表 + depends_on 依赖声明
- 节点 config 字段示例：`config: { model: deepseek-v3, temperature: 0.7, max_tokens: 2000 }`
- 错误展示参考：直接在终端显示错误节点ID、Error 类型、输入摘要、Traceback 关键行
- Trace 需要同时服务开发者调试和业务审计两个场景

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 01-skeleton-engine-core*
*Context gathered: 2026-03-15*
