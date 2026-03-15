# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-15)

**Core value:** 自然语言描述场景 → LLM 自动生成可执行的完整工作流配置
**Current focus:** Phase 4 进行中 — NL Generation + CLI

## Current Position

Phase: 6 of 6 (integration-tests-release) — IN PROGRESS
Plan: 1 of 2 in current phase (completed: 01)
Status: 06-01 complete — E2E test suite (8 tests, 4 core paths: sequential/parallel/conditional/LLM-mocked)
Last activity: 2026-03-15 — Completed 06-01 (E2E tests + conftest fake agents)

Progress: [██████████] 100%

## Performance Metrics

**Velocity:**
- Total plans completed: 4
- Average duration: 1.75 min
- Total execution time: 0.12 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01-skeleton-engine-core | 4 | 7 min | 1.75 min |

**Recent Trend:**
- Last 5 plans: 01-01 (2 min), 01-02 (2 min), 01-03 (1 min), 01-04 (2 min)
- Trend: stable ~2 min/plan

*Updated after each plan completion*
| Phase 01-skeleton-engine-core P04 | 2 | 2 tasks | 5 files |
| Phase 02-builtin-agents-conditions P01 | 8 | 2 tasks | 4 files |
| Phase 02-builtin-agents-conditions P02 | 2 | 2 tasks | 2 files |
| Phase 02-builtin-agents-conditions P04 | 5 | 2 tasks | 3 files |
| Phase 02-builtin-agents-conditions P03 | 5 | 2 tasks | 2 files |
| Phase 02-builtin-agents-conditions P05 | 5 | 2 tasks | 3 files |
| Phase 03-heartbeat-memory-reflection P01 | 5 | 2 tasks | 4 files |
| Phase 03-heartbeat-memory-reflection P02 | 2 | 2 tasks | 3 files |
| Phase 03-heartbeat-memory-reflection P03-03 | 3 | 2 tasks | 3 files |
| Phase 04-nl-generation-cli P01 | 2 | 2 tasks | 3 files |
| Phase 04-nl-generation-cli P02 | 3 | 1 task | 3 files |
| Phase 04-nl-generation-cli P03 | 15 | 2 tasks | 2 files |
| Phase 05-hotreload-viz-examples P02 | 1 | 2 tasks | 2 files |
| Phase 05-hotreload-viz-examples P01 | 1 | 2 tasks | 3 files |
| Phase 05-hotreload-viz-examples P03 | 1 | 2 tasks | 2 files |
| Phase 05-hotreload-viz-examples P04 | 3 | 2 tasks | 2 files |
| Phase 06-integration-tests-release P02 | 2 | 2 tasks | 5 files |
| Phase 06-integration-tests-release P01 | 12 | 2 tasks | 7 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Init]: YAML 描述工作流（声明式，对标 Dify/Coze）
- [Init]: AST 白名单替代 eval（安全条件评估）
- [Init]: 装饰器注册 Agent（Flask/FastAPI 风格）
- [Research]: 用 ruamel.yaml 替代 PyYAML（保留注释 + 热加载）
- [Research]: 安全层（Jinja2 SSTI + JSON 清洗）必须在 Phase 1 确立
- [01-01]: extra='forbid' 应用于所有 Pydantic Model，防止 YAML 拼错字段名静默忽略
- [01-01]: model_validator 拆分为两个独立方法（unique ids / depends_on refs），错误定位更清晰
- [01-01]: schema_version 字段预留于 WorkflowSchema（默认 "1"），满足迁移器接口需求
- [01-01]: TYPE_CHECKING guard 避免 agents/base.py 与 core/state.py 的循环导入
- [01-01]: load_workflow 抛出 ValueError（包含格式化消息）而非直接透传 ValidationError
- [01-02]: object.__setattr__ 在 _StepResult.__init__ 避免 __getattr__ 递归，私有属性前缀检查路由 asyncio 内部访问
- [01-02]: sys.modules.setdefault 使用 _flowagent_dynamic. 命名空间前缀防止动态加载模块覆盖真实包名
- [01-02]: register_agent 装饰器仅注册副作用，返回原始类不修改，重复注册抛出 ValueError 不静默覆盖
- [01-03]: secrets.token_hex(2) 4位hex后缀解决同秒运行目录冲突，避免UUID冗长
- [01-03]: write_summary 在 run.jsonl 追加 type='summary' 鉴别符，使 JSONL 成为自包含审计轨迹
- [01-04]: fail-fast 是用户锁定决策：首个失败节点触发所有后续节点 skipped，不继续尝试
- [01-04]: kahn_sort 先将所有节点初始化为 in_degree=0，再累加，避免遗漏孤立节点
- [01-04]: AgentResult.output 非 dict 时包装为 {'output': value}，保持 state.get_raw() 返回统一 dict 形状
- [01-04]: input_data 截取 str[:200]，trace 记录可读不冗长
- [02-01]: get_dag_layers 返回 list[list[str]] 按拓扑深度分组；kahn_sort 保留向后兼容
- [02-01]: asyncio.gather(return_exceptions=True) 实现 wait-all：整层完成后再传播失败
- [02-01]: Semaphore 在 run() 内创建，不跨 run 复用（避免跨调用状态泄漏）
- [02-01]: gather 后顺序写入 state.set()，避免并发写入 SharedState 的竞争条件
- [02-01]: condition 和 max_concurrency 声明为 Schema 顶层字段（非 config 字典），符合 extra=forbid 要求
- [02-02]: AsyncOpenAI client 在 run() 内创建，避免 event loop 绑定问题（跨 loop 复用）
- [02-02]: SandboxedEnvironment 强制用于 prompt 渲染，阻断 workflow YAML 中的 SSTI 攻击
- [02-02]: try_parse_json 返回 (result, error) 元组不抛出异常，安全消费 LLM 输出
- [02-02]: security.py docstring 预声明 SEC-01/02 函数（is_safe_expr, safe_eval），保持模块说明完整性
- [Phase 02-builtin-agents-conditions]: ast.List/Tuple in whitelist allows 'x in [a, b]' patterns; ast.Call excluded to block all function invocations
- [Phase 02-builtin-agents-conditions]: evaluate_condition propagates ValueError/AttributeError as fail-fast signals — no try/except (locked from 01-04)
- [Phase 02-builtin-agents-conditions]: condition.py is thin wrapper so RuleAgent can reuse safe_eval directly without going through condition layer
- [Phase 02-03]: RuleAgent 直接调用 safe_eval（不经 condition.py），因为 condition.py 是无逻辑 thin wrapper
- [Phase 02-03]: on_failure 默认 warn 遵循最小惊讶原则：通知失败不中断业务工作流
- [Phase 02-03]: _render_payload 递归处理 dict/list/str，保持非字符串类型原样
- [Phase 02-05]: condition=False returns (step_id, None, 0.0) — 匹配 dep-failed skip 模式，run() 统一处理
- [Phase 02-05]: agents/__init__.py 保持 base-only — 避免 openai/jinja2 强制依赖
- [Phase 02-05]: condition gate 在 semaphore acquire 前评估 — 条件 False 时不占用并发槽
- [03-01]: timeout_secs 在 async with sem 之前初始化，确保 TimeoutError handler 中变量在作用域内
- [03-01]: registry.get() 和 agent 初始化移入 try 块内，确保所有异常返回 (step_id, exc, elapsed) 而非裸异常对象
- [03-01]: HeartbeatMonitor 采用推送模式（无后台轮询协程），engine 负责 on_start/on_complete 生命周期
- [03-01]: on_timeout=continue 将超时步骤计入 succeeded 以避免触发 layer_has_failure，实现真正的不中断
- [03-02]: asyncio.Lock 绑定到 FileMemoryStore 实例，防止同一工作流并发写入 JSONL 行交错
- [03-02]: tempfile+os.replace 原子写入 capabilities.md — 进程中断不产生半写文件
- [03-02]: newline='\n' 在 NamedTemporaryFile 强制 LF，规避 Windows CRLF 污染 Markdown
- [03-02]: search() 统一大小写不敏感匹配，FileMemoryStore 按时间戳倒序返回结果
- [Phase 03-03]: ReflectorAgent not in workflow DAG — engine post-hook only (reflect: true), no user declaration needed
- [Phase 03-03]: _run_reflector catches all exceptions (best-effort): reflection failure never propagates to main workflow
- [Phase 03-03]: Local import of registry inside _run_reflector avoids circular dependency at module load
- [Phase 04-nl-generation-cli]: AsyncOpenAI client created per generate() call to avoid event loop binding
- [Phase 04-nl-generation-cli]: few-shot YAML as plain string constants, not f-strings, to avoid Jinja2 double-escaping
- [Phase 04-nl-generation-cli]: error-feedback retry: append (assistant raw, user error) pairs for LLM self-correction
- [04-02]: scaffold_project raises FileExistsError if project_dir exists — no silent overwrite
- [04-02]: Only agent=llm steps get .j2 template files; rule/notify agents have no prompt templates
- [04-02]: model_dump(exclude_none=True, exclude_defaults=True) keeps workflow.yaml minimal
- [04-02]: config.yaml uses ${OPENAI_API_KEY} placeholder string to signal env var usage
- [04-03]: Lazy import in CLI commands — WorkflowGenerator/DAGEngine imported inside command functions, not at module level, so --help doesn't trigger openai/asyncio initialization
- [04-03]: DAGEngine receives str(workflow_path) — matches Phase 01 interface contract; engine.run() takes no args; result is summary dict
- [04-03]: run command has no --input flag — DAGEngine manages inter-step data via SharedState; initial data handled by individual agents
- [04-03]: WindowsSelectorEventLoopPolicy set at file top (after imports), not inside functions — ensures all asyncio.run() calls see correct policy
- [04-03]: run command exits with code 1 when failed > 0 — enables CI/CD pipeline integration
- [Phase 05-hotreload-viz-examples]: generate_mermaid uses internal safe_id() helper; label displays original step ID for readability; failed > skipped > succeeded > pending priority matches fail-fast semantics
- [Phase 05-hotreload-viz-examples]: HotReloadConfig._reload() raises ValueError internally; reload() public catches+logs, returns False — separation of internal strictness vs external resilience
- [Phase 05-hotreload-viz-examples]: watchdog asyncio bridge: loop.call_soon_threadsafe(queue.put_nowait, signal) — only thread-safe way to push from watchdog thread into asyncio event loop
- [Phase 05-hotreload-viz-examples]: FileWatcher.stop() uses try/finally for observer.join(timeout=5.0) — prevents OSError on process exit from unclean thread termination
- [Phase 05-03]: dev_command uses try/except KeyboardInterrupt (not loop.add_signal_handler) — Windows-safe signal handling
- [Phase 05-03]: Lazy import of HotReloadConfig/FileWatcher inside _dev_loop — avoids watchdog/ruamel.yaml load at CLI startup
- [05-04]: notify URL localhost:9999 + on_failure: warn allows end-to-end example run without real webhook endpoint
- [05-04]: rule agent condition: True used as unconditional pass-through for structured output without LLM API key
- [05-04]: Built-in agents auto-registered at CLI run entry point — rule/notify must be imported before engine resolves agent types
- [Phase 06-02]: ruff>=0.4 requires select/ignore under [tool.ruff.lint] not [tool.ruff] top level
- [Phase 06-02]: asyncio_mode=auto in [tool.pytest.ini_options] is prerequisite for 06-01 E2E tests — eliminates per-test @pytest.mark.asyncio
- [Phase 06-01]: Fake agents registered at module level in conftest.py ensures registry populated before engine resolves agent types
- [Phase 06-01]: LLM path patched via LLMAgent.run not openai client — tests FlowAgent routing layer, not provider adapter
- [Phase 06-01]: asyncio_default_fixture_loop_scope=function in pyproject.toml eliminates pytest-asyncio deprecation warning in CI

### Pending Todos

None yet.

### Blockers/Concerns

- [Research] NL2Workflow 生成质量基线未知，Phase 4 前需要通过实验验证 few-shot 模板有效性
- [01-01 RESOLVED] schema_version 字段已在 Phase 1 schema.py 中预留（默认 "1"）

## Session Continuity

Last session: 2026-03-15
Stopped at: Completed 06-01-PLAN.md (E2E test suite — 8 tests, 4 core paths)
Resume file: .planning/phases/06-integration-tests-release/06-02-PLAN.md
