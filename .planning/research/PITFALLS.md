# Pitfalls Research

**Domain:** Multi-agent workflow framework（FlowAgent — 自然语言驱动的 DAG 调度框架）
**Researched:** 2026-03-15
**Confidence:** HIGH（多源验证：arXiv 论文 + 生产实践 + CVE 记录 + 项目代码分析）

---

## Critical Pitfalls

级别定义：Critical = 会导致重写或生产级故障；Moderate = 显著功能缺陷；Minor = 开发体验问题。

---

### Pitfall 1: LLM 输出解析脆弱性（JSON 解析失败级联崩溃）

**What goes wrong:**
LLM 被要求输出 JSON，但返回的字符串中混有 markdown 代码块（` ```json `）、思考链标签（`<think>...</think>`）、额外说明文字，甚至格式完全不同的内容。单个 Agent 的解析失败会阻断整条 DAG 管线，最终以 `JSONDecodeError` 崩溃。

**Why it happens:**
模型不同版本、不同温度参数、不同 provider（Zhipu GLM vs DeepSeek vs Qwen）的输出格式有差异。思考模型（如 Qwen3.5 的 `<think>` 模式）会在 JSON 前附加推理链，非常见。即使 system prompt 严格要求纯 JSON，模型偶尔仍会"贴心"地在前后加说明。

**How to avoid:**
1. 永远不直接用 `json.loads(response)`，先经过清洗管线：去 `<think>` → 去 markdown fence → 提取第一个 `{...}` 块
2. 定义 `parse_llm_json(text: str) -> dict` 工具函数，所有 Agent 统一调用
3. 对关键 Agent 启用 retry（最多 2 次），retry 时在 prompt 末尾追加 `"上次你输出了非 JSON 格式，请这次只输出 JSON，不要任何说明文字"`
4. 优先使用 provider 提供的结构化输出能力（OpenAI `response_format={"type": "json_object"}`），避免事后 parse

**Warning signs:**
- 测试时偶现 `JSONDecodeError`（概率性失败是模型输出不稳定的信号）
- 某个 provider 换版本后成功率骤降
- 日志中出现大量 `re.sub` 和 `json_match` 调用

**Phase to address:** Phase 1（核心引擎 / Agent 基类）——在 `BaseAgent.parse_output()` 中内置清洗逻辑，避免每个子类重复实现

**Confidence:** HIGH（arXiv 论文 2503.13657 + 生产 JSONDecodeError 案例 + 现有 agent1_preprocessor.py 代码印证）

---

### Pitfall 2: 自然语言 → 工作流生成的二义性解析（NL2Workflow 幻觉）

**What goes wrong:**
用户用自然语言描述工作流（"先检测意图，再判断风险，高风险时通知管理员"），LLM 生成的 workflow.yaml 结构出现：字段名幻觉（生成了 schema 中不存在的字段）、条件逻辑混淆（"高风险" vs "中风险" 的边界自行假设）、Agent 顺序颠倒、DAG 边遗漏。

**Why it happens:**
自然语言本质上存在歧义。LLM 在 few-shot 不够充分时会"补全"用户意图，补全方向不一定正确。生成的 YAML 通过 Pydantic 验证后格式合法，但语义错误（逻辑不符合用户预期），这类错误测试很难自动发现。

**How to avoid:**
1. **生成后强制展示 Mermaid DAG 预览**，要求用户确认再执行（"生成完成，请确认工作流是否符合预期"）
2. few-shot 示例要覆盖 4+ 种常见场景（线性、分支、并行、带反思循环），量越大 LLM 幻觉越少
3. Pydantic schema 验证是必要条件但不充分——增加语义校验层（每个 agent_id 必须在注册表中存在、DAG 无环检测、条件表达式可解析性检查）
4. 生成 prompt 中明确禁止字段：`"不要自造 agent 类型，只能使用以下已注册类型：[list]"`

**Warning signs:**
- 生成的 YAML 通过 schema 验证但运行时报 `AgentNotFound`
- 用户反馈"生成的流程和我描述的不一样"
- LLM 生成了 schema 中不存在的字段（Pydantic extra='forbid' 会捕获）

**Phase to address:** Phase 3（自然语言生成 + Jinja2）——生成器模块必须内置 "生成 → 验证 → 展示预览 → 确认" 四步流程

**Confidence:** HIGH（arXiv 研究 + 现有项目中 Pydantic 验证 + 用户确认环节的工业实践）

---

### Pitfall 3: Jinja2 模板注入（Server-Side Template Injection / SSTI）

**What goes wrong:**
FlowAgent 使用 Jinja2 渲染 prompt 模板，如果模板内容来自用户输入（工作流描述、用户提供的 prompt_template 字符串），攻击者可以注入 `{{ ''.__class__.__mro__[1].__subclasses__() }}` 等表达式实现远程代码执行（RCE）。

**Why it happens:**
Jinja2 默认 `Environment` 不沙箱隔离。将用户可控字符串直接用作模板（而非模板变量）是 SSTI 的根因。CVE-2025-25362（SpaCy-LLM）和 CVE-2025-27516（Jinja2）均已记录此类漏洞。

**How to avoid:**
1. 永远使用 `jinja2.sandbox.SandboxedEnvironment` 替代 `jinja2.Environment`
2. 区分"模板文件"（系统控制，可用完整 Jinja2）和"用户输入"（只作为模板变量传入，不允许作为模板本身）
3. workflow.yaml 中的 `prompt_template` 字段若支持用户自定义，必须经过 SSTI 扫描（检测 `{{` + `__class__`、`__mro__` 等危险模式）

**Warning signs:**
- 模板来源于用户提交的工作流配置
- 渲染前未区分"系统模板"和"用户提供内容"
- 代码中出现 `jinja2.Environment()` 而非 `SandboxedEnvironment()`

**Phase to address:** Phase 1（框架核心）——模板渲染器在 Day 1 就必须使用 SandboxedEnvironment，后期改动成本很高

**Confidence:** HIGH（CVE-2025-25362 + CVE-2025-27516 官方 CVE 记录 + OWASP LLM Top 10 2025 LLM01）

---

### Pitfall 4: asyncio 任务泄漏与无声失败（create_task 陷阱）

**What goes wrong:**
心跳监控使用 `asyncio.create_task()` 创建后台协程，如果任务抛出异常但没有被 await，Python 会打印 "Task exception was never retrieved" 但程序继续运行。心跳协程静默死亡，监控失效，但没有任何报警。

**Why it happens:**
`asyncio.create_task()` 是典型的 fire-and-forget 模式。如果任务内部异常没有被捕获，错误会在 GC 时才被报告（Armin Ronacher 2025 年明确指出此为 asyncio 的重大 footgun）。多 Agent 并发时，Agent 间共享的 `asyncio.Semaphore` 如果在 acquire 后异常退出，信号量永久不释放，导致死锁。

**How to avoid:**
1. 所有 `create_task()` 必须附加 done callback 处理异常：
   ```python
   task = asyncio.create_task(heartbeat_loop())
   task.add_done_callback(lambda t: t.exception() and logger.error(f"Heartbeat died: {t.exception()}"))
   ```
2. 心跳协程内部用 `try/except` 全包裹，捕获所有异常后 sleep 再重试，不要让协程自然死亡
3. Semaphore 必须用 `async with` 语法，而非手动 `acquire/release`
4. 对并发 Agent 执行用 `asyncio.gather(..., return_exceptions=True)`，显式处理每个 Agent 的异常

**Warning signs:**
- 日志中出现 `Task exception was never retrieved`
- 心跳监控停止更新 timestamp 但主程序无报警
- 长时间运行后 DAG 调度"卡住"（Semaphore 死锁症状）

**Phase to address:** Phase 2（异步执行引擎 + 心跳监控）——异步模式必须从设计阶段确立规范

**Confidence:** HIGH（Armin Ronacher 2025 推文 + Python asyncio 官方文档 + Inngest asyncio 博文）

---

### Pitfall 5: 文件系统竞争条件（并发写入状态文件）

**What goes wrong:**
DAG 并行执行时，多个 Agent 同时向同一 `SharedState` 写入，或向同一目录写入 `stepN.json`。无锁写入导致数据撕裂（partial write），读取时 JSON 截断，状态不一致，且问题只在并发量大时复现，极难调试。

**Why it happens:**
文件系统写入不是原子操作。Python `open(file, 'w')` + `json.dump()` 在并发协程下可能交织。SharedState 如果用普通 `dict` 在 asyncio 协程间共享，虽然 GIL 保护了 CPython 的字节码粒度，但 dict 的读-改-写序列不是原子的。

**How to avoid:**
1. SharedState 使用 `asyncio.Lock` 包裹写操作，或改用线程安全的 `threading.Lock`（若混合 sync/async）
2. 文件写入使用原子替换模式：先写临时文件 `file.tmp`，写完后 `os.replace(tmp, target)`（POSIX 原子操作）
3. 并发 Agent 的输出目录按 `task_id/agent_id/` 隔离，不共享文件路径

**Warning signs:**
- 偶发的 `JSONDecodeError: Expecting value` 来自 step 文件读取（文件被截断）
- 高并发压测时结果不一致
- SharedState 读取到旧值

**Phase to address:** Phase 2（DAG 调度引擎 + SharedState 设计）

**Confidence:** MEDIUM（Python asyncio 共享状态文档 + Inngest asyncio 博文，文件原子写入属工程常识）

---

### Pitfall 6: 级联错误放大（错误不隔离导致整链崩溃）

**What goes wrong:**
Agent1 返回 `status: "failed"` 且 `intent_label: "unknown"`，但 DAG 引擎仍然将这个降级结果传给 Agent2，Agent2 基于空/错误输入做检索，Agent3 基于错误检索结果做判断……最终输出一个置信度看似正常但完全错误的结论，而管线没有中断。

研究数据：SOTA 多 Agent 系统的失败率达 41%-86.7%（arXiv 2503.13657），主要原因正是错误传播不隔离。

**Why it happens:**
管线默认"乐观传递"——只要 Agent 返回了结果（哪怕是降级的 fallback），下游就继续运行。没有"上游置信度低于阈值则中止"的保护机制。

**How to avoid:**
1. 每个 Agent 输出中包含 `status`（success/failed/degraded）和 `confidence` 字段
2. DAG 引擎对每条边定义**通过条件**，默认为 `status == "success"`，可在 workflow.yaml 中覆盖
3. 关键 Agent（意图识别、判别）设置置信度阈值：`confidence < 0.4` 时中止并返回 `insufficient_confidence` 错误
4. 中止路径要产生可审计的 trace，不要无声跳过

**Warning signs:**
- 管线总是"completed"但结果经常错误
- confidence 字段长期 < 0.5 但管线未中止
- 用户反馈误判率高

**Phase to address:** Phase 1-2（BaseAgent 设计 + DAG 条件边）——中止逻辑是 BaseAgent 契约的一部分

**Confidence:** HIGH（arXiv 2503.13657 研究数据 + 现有 orchestrator.py 代码分析）

---

## Moderate Pitfalls

### Pitfall 7: 模型版本漂移（同名模型输出行为改变）

**What goes wrong:**
`glm-4.6v` 或 `qwen3.5-35b` 在 provider 静默升级后，输出 JSON 结构变化，或思考链 `<think>` 标签被移除，导致已有的 `re.sub` 清洗逻辑失效。线上悄然退化，没有明显报错。

**Prevention:**
1. 关键解析逻辑写集成测试，定期（每周）对真实 API 运行 smoke test
2. 在 model 调用旁边记录实际使用的模型 ID（从响应的 `model` 字段读取，而非配置值）
3. 工作流配置中 model 字段支持 `model_version` 锁定，需要升级时显式修改

**Phase to address:** Phase 4（测试套件 + CI）

---

### Pitfall 8: 国内 API 限流与网络不稳定（Zhipu / DeepSeek 特有问题）

**What goes wrong:**
Zhipu 和 DeepSeek 没有公开的严格 RPM 限制，但在高负载时会动态触发 429，且 Retry-After 头不总是存在。网络超时（中国大陆 → API 端点）偶发，固定 60s timeout 在高延迟时可能不够。

**Prevention:**
1. 实现指数退避重试：基础延迟 500ms，倍增至 8s 上限，最多重试 3 次
2. 每次 API 调用记录请求 ID 和响应时间，以便追踪限流触发时机
3. 对 Zhipu（图像分析）和国内 Qwen（意图分类）分别维护独立的 rate limiter 实例，避免相互影响
4. httpx 调用使用 `timeout=httpx.Timeout(connect=10, read=90)` 而非单一 timeout

**Phase to address:** Phase 1（API 客户端封装）

---

### Pitfall 9: YAML 热加载的竞争窗口（watchdog 读到半写文件）

**What goes wrong:**
用户保存 workflow.yaml 时，编辑器分两步写入（truncate + write）。watchdog 的 `on_modified` 回调在第一步（truncate）后触发，此时文件为空或不完整，YAML 解析失败，报 `yaml.scanner.ScannerError`，热加载中断，用户不明所以。

**Prevention:**
1. 热加载时加 100-200ms debounce（收到事件后等 200ms，若无新事件再读取）
2. 读取前检查文件大小 > 0 且可成功 parse，失败时 log warning 但不崩溃，保留上一个有效配置
3. 提供 `flowagent validate workflow.yaml` 命令，用户可手动校验

**Phase to address:** Phase 5（CLI + 热加载）

---

### Pitfall 10: 文件内存（capabilities.md）的并发读写污染

**What goes wrong:**
多个 Reflector Agent 同时运行时（例如并发处理多个任务的反馈），都向 `capabilities.md` 追加内容。文件内容交织，Markdown 格式被破坏，后续 LLM 读取时上下文混乱。

**Prevention:**
1. Reflector Agent 使用进程级写锁（`filelock` 库，跨进程安全）
2. 每次写入前读取全文，重新整理格式后原子写入（而非 append）
3. capabilities.md 容量超过阈值（如 8KB）时，由 Reflector 自动摘要压缩

**Phase to address:** Phase 3（长期记忆 + 自反思机制）

---

### Pitfall 11: 装饰器注册表的模块加载顺序依赖

**What goes wrong:**
`@agent_registry.register("llm_agent")` 装饰器在模块被 import 时执行注册。如果 workflow.yaml 在 Agent 模块 import 之前被加载并解析，引用的 agent_type 尚未注册，报 `AgentNotFound`。

**Prevention:**
1. 在框架初始化时强制按固定顺序导入所有内置 Agent 模块（`from flowagent.agents import *`）
2. 注册表采用懒加载模式：第一次 `get_agent()` 时触发所有内置模块的导入
3. `flowagent validate` 命令中验证所有引用的 agent_type 已注册

**Phase to address:** Phase 1（Agent 注册表设计）

---

## Minor Pitfalls

### Pitfall 12: Trace 文件无限增长

**What goes wrong:**
每次任务执行写入 `stepN.json` 和 `.jsonl` 文件，长期运行后磁盘占用飙升，没有清理策略。

**Prevention:** 提供 `max_trace_days: 7` 配置项，CLI 增加 `flowagent clean --older-than 7d` 命令

**Phase to address:** Phase 5（CLI 工具链）

---

### Pitfall 13: Mermaid 图在超大 DAG 下不可读

**What goes wrong:**
20+ 节点的 DAG 生成的 Mermaid 图在 Terminal / Markdown 预览中极度密集，用户无法理解拓扑。

**Prevention:** 节点数 > 12 时自动切换到层次化显示（按拓扑层分组），或提示用户导出到 Mermaid Live Editor URL

**Phase to address:** Phase 5（可视化 CLI）

---

### Pitfall 14: pydantic v2 vs v1 字段验证语义差异

**What goes wrong:**
项目指定 Pydantic v2，但示例代码或插件使用了 v1 的 `@validator` 而非 v2 的 `@field_validator`，导致验证器静默不执行（v2 中 v1 validator 被忽略）。

**Prevention:** 开发规范中明确 Pydantic v2 only，配置 `ruff` 规则检测 v1 API 使用，`pyproject.toml` 锁定 `pydantic>=2.0`

**Phase to address:** Phase 1（基础设施建立阶段）

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| 每个 Agent 自己写 JSON 解析逻辑 | 快速开发 | 解析方式不统一，bug 分散，难以统一修复 | Never |
| 使用 `eval()` 评估条件表达式 | 一行代码搞定 | 代码注入风险，任意命令执行 | Never（用 AST 白名单）|
| `jinja2.Environment()` 渲染用户输入 | 功能完整 | SSTI → RCE，CVE 级别漏洞 | Never（用 SandboxedEnvironment）|
| 同步阻塞 LLM 调用（requests）在 asyncio 中 | 代码简单 | 阻塞 event loop，心跳暂停，整体延迟飙升 | 仅 CLI 一次性命令，不可用于调度引擎 |
| workflow.yaml 无版本字段 | 省一个字段 | 未来 schema 升级无法区分旧文件 | Never（v1 开始就加 `schema_version: "1.0"`）|
| 硬编码模型名称在 Agent 代码中 | 快 | 换模型需要改代码 | MVP 阶段可接受，下一阶段必须移到配置 |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Zhipu GLM Vision API | 直接传图片 URL，不传 base64 | GLM-4.6V 要求 base64 编码；URL 方式只在白名单域名下支持 |
| DeepSeek API | 不处理 429，直接重试 | 实现指数退避；429 响应体中有 `retry_after` 字段，优先读取它 |
| Qwen thinking 模型 | 忘记剥离 `<think>...</think>` | 解析前用 `re.sub(r'<think>[\s\S]*?</think>', '', text)` 清洗 |
| OpenAI SDK 兼容层（国内模型） | 假设 `response.model` 与请求的 model 一致 | 部分 provider 返回内部别名，logging 时从响应读取实际 model 字段 |
| watchdog 文件监听 | Windows 上 `FileModifiedEvent` 触发两次（编辑器双写行为）| 用 debounce + 文件 hash 去重，只处理内容实际变化的事件 |
| Pydantic v2 YAML 加载 | 直接 `Model(**yaml_dict)` 不处理类型转换 | 使用 `Model.model_validate(yaml_dict)` 以启用 v2 的类型强制转换 |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| DAG 串行执行同层独立节点 | 吞吐量低，延迟等于所有节点之和 | Kahn 算法识别同 in-degree=0 节点后 `asyncio.gather()` 并发执行 | 节点数 > 3 时感知明显 |
| 每次 LLM 调用都创建新的 HTTP 连接 | 首次调用延迟高，连接建立开销显著 | 用 httpx.AsyncClient 并设置连接复用（keep-alive），或 openai SDK 复用 client 实例 | 高并发任务时 |
| SharedState 全量序列化传递给每个 Agent | 随状态增长内存线性膨胀，token 消耗暴增 | 每个 Agent 只接收 `inputs` 声明的字段，在框架层做字段裁剪 | 工作流 > 10 步时，token 成本比 chat 高 15x（研究数据）|
| capabilities.md 全文塞入每次 LLM 调用 | token 成本随记忆增长，响应变慢 | 对 capabilities.md 做 embedding 检索，只注入相关片段（< 500 tokens）| 记忆文件 > 2KB 时开始影响成本 |
| Jinja2 模板每次渲染都重新编译 | 高频调用时 CPU 占用高 | 使用 `jinja2.Environment` 缓存编译后模板（`get_template()` 内部已缓存，但要复用 Environment 实例）| QPS > 50 时 |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| `jinja2.Environment` 渲染用户提供的模板字符串 | SSTI → RCE（CVE-2025-25362 级别）| 强制使用 `SandboxedEnvironment`；用户内容只作为变量值传入，不作为模板 |
| `eval()` 用于条件表达式（如 `condition: "step1.score > 0.8"`）| 任意代码执行 | AST 白名单评估器，只允许比较运算符、逻辑运算符、字面量和字段路径 |
| API Key 硬编码在 workflow.yaml 或代码中 | 密钥泄漏（GitHub 扫描器会自动发现）| 所有密钥通过环境变量或 `.env` 文件注入，schema 中只允许 `$ENV_VAR_NAME` 格式引用 |
| 不验证用户上传的 workflow.yaml 中的 command 或 shell 字段 | 命令注入 | workflow.yaml schema 中禁止 shell/command 类型字段；Rule Agent 只执行白名单操作 |
| Trace 文件包含用户敏感数据（PII）且无访问控制 | 数据泄露 | `conversations/` 目录权限设置为 600；提供 `pii_mask: true` 配置项自动脱敏 |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| 自然语言生成工作流后直接执行（无预览） | 用户不知道生成了什么，出错后无法定位是生成问题还是执行问题 | 生成后展示 Mermaid DAG + YAML 摘要，`--yes` 标志才跳过确认 |
| 错误信息只有 `Exception: ...`，无定位信息 | 用户无法知道哪个 Agent 在哪步失败 | 错误信息格式：`[AgentName] Step 3/5 failed at {task_id}: {specific_reason}` |
| CLI 首次运行需要配置 5 个环境变量 | 上手门槛高，新用户放弃 | `flowagent init` 向导交互式配置，只有用到的 provider 才要求填写 API key |
| workflow.yaml 语法错误只在 run 时才发现 | 写完才报错，白费时间 | `flowagent validate <file>` 命令，IDE 插件提供实时 schema 验证（JSON Schema 导出）|
| 心跳超时默认值不合理（过短触发误报，过长掩盖真实故障）| 用户收到噪音报警或漏掉真实故障 | 默认 30s，提供 `heartbeat_timeout_seconds` 配置项，文档给出推荐值（单 LLM 调用 < 120s）|

---

## "Looks Done But Isn't" Checklist

- [ ] **JSON 解析**：只测试了 happy path（纯 JSON 输出）——验证 markdown fence、think 标签、附加文字三种脏输出的清洗
- [ ] **DAG 循环检测**：只测试了有向图——验证孤立节点、自环、多组件图、空图的边界情况
- [ ] **并发安全**：只在串行下测试了 SharedState——用 `asyncio.gather(tasks * 10)` 并发压测状态写入一致性
- [ ] **心跳恢复**：测试了心跳正常运行——验证心跳协程因异常死亡后是否有告警，以及是否会自动重启
- [ ] **模型切换**：只测试了 Zhipu + Qwen——验证 DeepSeek、通义等其他 OpenAI 兼容 provider 的输出格式兼容性
- [ ] **热加载**：测试了完整 YAML 保存——验证编辑器分步写入（truncate 阶段）触发 watchdog 时的容错行为
- [ ] **pip install 安装**：只在开发环境 `pip install -e .` 测试——验证干净虚拟环境中 `pip install flowagent` 后所有 CLI 命令可用
- [ ] **capabilities.md 为空**：测试了有历史记忆的场景——验证首次运行（空记忆文件）时 Reflector 和 AssessmentAgent 的降级行为

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| 整个管线因 JSON 解析失败崩溃 | LOW | 在 `BaseAgent.parse_output()` 加清洗逻辑 + 单元测试覆盖三种脏格式 |
| SSTI 漏洞被发现（已在生产） | HIGH | 立即切换到 SandboxedEnvironment；审计所有模板渲染点；发布 patch 版本并通知用户 |
| capabilities.md 内容混乱（并发写入） | MEDIUM | 手动重建文件（从 trace JSONL 重放）；引入 filelock + 原子写入；全量测试反思路径 |
| 模型版本升级导致输出格式破坏 | MEDIUM | 恢复 API 调用到上一个固定版本；更新解析清洗逻辑；补充回归测试 |
| asyncio Semaphore 死锁（DAG 卡住） | MEDIUM | 重启进程（短期）；排查 acquire 后未 release 的代码路径；所有 Semaphore 改用 `async with` |
| workflow.yaml schema 破坏性升级 | HIGH | `schema_version` 字段驱动迁移器；提供 `flowagent migrate --from 1.0 --to 2.0` 命令 |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| JSON 解析脆弱性 | Phase 1（BaseAgent 基类） | 单元测试三种脏输出格式通过 |
| NL2Workflow 幻觉 | Phase 3（生成器 + 验证器） | 10 种不同描述生成的 YAML 均通过 schema + 语义校验 |
| Jinja2 SSTI | Phase 1（模板渲染器） | 安全审计 + `{{ ''.__class__ }}` 注入测试返回错误而非执行 |
| asyncio 任务泄漏 | Phase 2（调度引擎） | 协程异常后 30s 内有告警日志输出 |
| 文件竞争条件 | Phase 2（SharedState 设计） | 100 并发写入后状态一致性断言通过 |
| 级联错误放大 | Phase 1-2（边条件设计） | confidence < 0.4 时管线正确中止并返回错误 |
| 模型版本漂移 | Phase 4（测试套件） | CI 中有针对真实 API 的 smoke test（weekly）|
| 国内 API 限流 | Phase 1（API 客户端封装） | 模拟 429 响应时指数退避正确执行 |
| YAML 热加载竞争 | Phase 5（CLI + watchdog） | 编辑器保存期间触发 watchdog 不崩溃，使用上一个有效配置 |
| 注册表加载顺序 | Phase 1（注册表设计） | `from flowagent.agents import *` 后所有内置类型可解析 |
| Trace 无限增长 | Phase 5（CLI 工具链） | `flowagent clean --older-than 7d` 正确删除旧文件 |
| Pydantic v1/v2 差异 | Phase 1（基础设施） | ruff 检测 + CI lint 阻断 v1 API 使用 |

---

## Sources

- [Why Do Multi-Agent LLM Systems Fail? (arXiv 2503.13657)](https://arxiv.org/html/2503.13657v1) — 多 Agent 失败模式分类（41%-86.7% 失败率数据来源）
- [Multi-agent workflows often fail — GitHub Blog](https://github.blog/ai-and-ml/generative-ai/multi-agent-workflows-often-fail-heres-how-to-engineer-ones-that-dont/) — 级联错误、工具设计、模型切换陷阱
- [10 Reasons Your Multi-Agent Workflows Fail — InfoQ](https://www.infoq.com/presentations/multi-agent-workflow/) — 实战失败案例
- [CVE-2025-25362: SSTI in SpaCy-LLM (Jinja2)](https://www.hacktivesecurity.com/blog/2025/04/01/cve-2025-25362-old-vulnerabilities-new-victims-breaking-llm-prompts-with-ssti/) — SSTI 真实 CVE
- [CVE-2025-27516: Jinja2 Template Injection (Snyk)](https://security.snyk.io/vuln/SNYK-PYTHON-JINJA2-9292516) — Jinja2 官方 CVE
- [OWASP Top 10 for LLMs 2025 — LLM01 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) — 注入风险权威参考
- [Asyncio footguns 2025 (Armin Ronacher / @mitsuhiko)](https://x.com/mitsuhiko/status/1920384040005173320) — create_task 无声失败问题
- [What Python's asyncio primitives get wrong — Inngest](https://www.inngest.com/blog/no-lost-updates-python-asyncio) — SharedState 并发问题
- [Structured Output AI Reliability 2025 — CognitiveToday](https://www.cognitivetoday.com/2025/10/structured-output-ai-reliability/) — JSON 解析可靠性数据
- [DeepSeek API Rate Limit Docs](https://api-docs.deepseek.com/quick_start/rate_limit) — 国内 API 限流文档
- [Memory in LLM-based Multi-agent Systems — TechRxiv](https://www.techrxiv.org/users/1007269/articles/1367390-memory-in-llm-based-multi-agent-systems-mechanisms-challenges-and-collective-intelligence) — 文件记忆系统的同步问题
- [Why Multi-Agent Systems Need Memory Engineering — MongoDB](https://www.mongodb.com/company/blog/technical/why-multi-agent-systems-need-memory-engineering) — 状态不一致、工作重复的根因
- 项目源码分析：`pipeline/orchestrator.py`、`agents/agent1_preprocessor.py`（直接代码证据）

---
*Pitfalls research for: FlowAgent — Multi-agent workflow framework*
*Researched: 2026-03-15*
