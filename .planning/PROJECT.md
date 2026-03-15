# FlowAgent

## What This Is

一个平民化的多 Agent 工作流框架，让开发者用自然语言描述业务场景即可自动生成完整的工作流配置（workflow.yaml + prompts + config）。同时保留心跳监控、长期记忆、自我迭代等高级特性。面向需要快速搭建多 Agent 协作系统的开发者。

## Core Value

**自然语言描述场景 → LLM 自动生成可执行的完整工作流配置**，将多 Agent 工作流的门槛从"需要理解框架 API"降低到"用人话描述需求"。

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] DAG 调度引擎（拓扑排序、分层并行、条件分支）
- [ ] 统一的 Agent 基类 + 注册表机制
- [ ] workflow.yaml Pydantic Schema 验证
- [ ] SharedState 状态共享（点号路径访问）
- [ ] 内置 Agent：LLM、Rule、Notify、Retrieval、Reflector
- [ ] 条件表达式安全评估器（AST 白名单，不用 eval）
- [ ] 心跳监控（asyncio 协程，超时回调）
- [ ] 长期记忆（FileMemoryStore + capabilities.md 管理）
- [ ] 自反思 Agent（链路读取 → LLM 分析 → 更新 capabilities）
- [ ] 自然语言 → 工作流生成（few-shot + Pydantic 验证 + Jinja2）
- [ ] CLI 入口（Typer：new / run / validate / dev）
- [ ] YAML 热加载（watchdog 文件监听）
- [ ] Mermaid DAG 可视化
- [ ] Trace 可观测性（stepN.json + JSONL）
- [ ] 示例工作流（anti-scam 迁移验证）

### Out of Scope

- Web UI 拖拽编辑器 — 二期功能，一期只做 CLI + 只读 Mermaid
- React Flow 可视化 — 二期功能
- LangChain/LlamaIndex 集成 — 保持轻量，不引入重依赖
- 分布式部署 — 一期单机运行
- 付费 SaaS 功能 — 开源优先

## Context

- 用户已有一个固定 5-Agent 反诈骗系统（mutiagent-antiscam），从中提炼通用框架
- 研究了 Deer-Flow、AgentScope、AutoGen、LangGraph、Dify、Coze、CrewAI 7 个框架
- 取各家之长：LangGraph 的 StateGraph、Dify 的 YAML 工作流、CrewAI 的易用性
- 关键参考文件来自 antiscam：orchestrator.py（DAG编排）、reflector.py（自反思）、wechat_monitor.py（watchdog）
- Python 生态，面向 2025 年技术栈

## Constraints

- **Tech Stack**: Python 3.10+, Pydantic v2, asyncio — 异步优先
- **Dependencies**: 轻量级（pydantic, pyyaml, typer, rich, loguru, watchdog, jinja2, httpx, openai, python-dotenv）— 不引入 LangChain 等重依赖
- **LLM 兼容**: OpenAI 兼容 API（支持 Zhipu、DeepSeek 等国内模型）
- **Performance**: 框架开销 < 200ms
- **Package**: 可通过 `pip install flowagent` 安装

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| YAML 描述工作流 | 声明式配置比代码式更易上手，对标 Dify/Coze | — Pending |
| DAG 拓扑排序 + 分层并行 | Kahn 算法成熟可靠，同层并行提高效率 | — Pending |
| AST 白名单替代 eval | 安全评估条件表达式，避免代码注入风险 | — Pending |
| 装饰器注册 Agent | 参考 Flask/FastAPI 路由注册模式，开发者友好 | — Pending |
| Jinja2 模板渲染 prompt | 支持变量注入，比 f-string 更安全灵活 | — Pending |
| 一期 CLI 二期 Web | 降低一期复杂度，CLI 足够验证核心价值 | — Pending |

---
*Last updated: 2026-03-15 after initialization*
