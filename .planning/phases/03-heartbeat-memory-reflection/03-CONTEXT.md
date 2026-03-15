# Phase 3: 心跳 + 记忆 + 自反思 - Context

**Gathered:** 2026-03-15
**Status:** Ready for planning

<domain>
## Phase Boundary

为工作流运行时提供三个独立但协作的能力：
1. **心跳监控** — asyncio 协程监控 Agent 存活状态，超时按策略处理，事件写入 trace
2. **记忆存储** — FileMemoryStore 跨运行读写历史，按 workflow name 隔离，关键词检索
3. **自反思** — ReflectorAgent 读取执行链路 → LLM 分析 → capabilities.md 分区写入

CLI 完整实现（flowagent heartbeat 命令）属于 Phase 4；Phase 3 提供 Python API + CLI 占位符。

</domain>

<decisions>
## Implementation Decisions

### 超时策略
- 超时行为在 workflow.yaml 中 per-workflow 配置：`on_timeout: abort | skip | continue`
  - `abort` — 触发 fail-fast，后续节点全部 skipped（与 Phase 1 失败策略一致）
  - `skip` — 超时节点标记为 timeout，依赖该节点的后续节点 skipped，其余继续
  - `continue` — 超时节点标记为 timeout，工作流不中断
- 超时阈值：全局默认值 + 节点级覆盖（类似 max_concurrency 设计，Claude 选择合理默认）
- 告警方式：stderr 输出告警信息 + 写入 run.jsonl（type='heartbeat_timeout'）

### 记忆隔离与检索
- 隔离粒度：按 workflow name 分目录 — `.memory/<workflow_name>/`
- 记忆内容格式：不限制，由写入方（Agent 或用户代码）决定内容结构
- 关键词检索实现：Claude 决定（简单字符串匹配或 BM25，视依赖复杂度）
- 过期机制：Claude 决定（Phase 3 不强制要求 TTL）

### capabilities.md 设计
- 内容来源：ReflectorAgent 自动生成全部内容，无需手动预定义模板
- 触发时机：每次工作流执行完成后自动运行 ReflectorAgent
- 更新策略：按主题分区域，原子写入 — ReflectorAgent 匹配现有区域并追加/更新对应区域
- 存储位置：Claude 决定（项目根目录或 .flowagent/ 均可，保持可读性优先）

### 心跳 API 与集成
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

</decisions>

<specifics>
## Specific Ideas

- 心跳监控的设计对标 "存活探测"：不需要做得像 Kubernetes 那么复杂，asyncio 协程 + 超时回调就够
- CLI 占位符意味着 Phase 3 提供 `monitor.get_status()` 的 Python API，CLI 封装留到 Phase 4 的 `flowagent` 命令体系
- ReflectorAgent 每次执行完自动运行，意味着它是一个"后置钩子" Agent，不需要用户显式调用
- capabilities.md 分区写入 = 每个 Agent 类型或主题有自己的区域，ReflectorAgent 原子更新对应区域

</specifics>

<deferred>
## Deferred Ideas

- flowagent heartbeat CLI 命令完整实现 — Phase 4（CLI 体系统一实现）
- 记忆 TTL / 过期清理策略 — 可在后续 Phase 补充
- capabilities.md 的向量检索 / 语义搜索 — 超出当前阶段范围

</deferred>

---

*Phase: 03-heartbeat-memory-reflection*
*Context gathered: 2026-03-15*
