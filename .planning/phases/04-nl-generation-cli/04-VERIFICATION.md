---
phase: 04-nl-generation-cli
verified: 2026-03-15T09:00:00Z
status: passed
score: 4/4 must-haves verified
re_verification: false
---

# Phase 4: 自然语言生成 + CLI 验证报告

**Phase Goal:** 用户用自然语言描述业务场景，CLI 引导生成合法 workflow.yaml；`flowagent run/validate/new` 命令可用
**Verified:** 2026-03-15T09:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths (from ROADMAP.md Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | 用户输入自然语言描述，生成器输出的 workflow.yaml 通过 Pydantic schema 验证 | VERIFIED | `WorkflowGenerator.generate()` 调用 `WorkflowSchema.model_validate(data)`，通过则直接返回；generator.py 124 行实现完整 |
| 2 | 生成失败（schema 不合法）时自动重试修复，最终给出可执行配置或明确失败原因 | VERIFIED | error-feedback retry 循环（MAX_RETRIES=3），每次失败追加 `assistant(raw)` + `user(error_details)` 到 messages；失败耗尽后 raise ValueError 含最后一次错误 |
| 3 | 同时生成配套的 prompt 模板文件和 config 配置，形成完整项目骨架 | VERIFIED | `scaffold_project()` 生成 workflow.yaml + prompts/{step_id}.j2（仅 agent=llm 步骤）+ config.yaml（含 api_key 占位符）；功能测试通过 |
| 4 | `flowagent new` 交互引导创建工作流项目，`flowagent run` 执行，`flowagent validate` 校验 | VERIFIED | Typer Click 层注册 new/run/validate 三命令（通过 `typer.main.get_command(app).commands.keys()` 确认）；`flowagent validate examples/hello_world/workflow.yaml` 输出绿色 Panel "验证通过" |

**Score:** 4/4 truths verified

---

### Required Artifacts

| Artifact | Expected | Lines | Status | Details |
|----------|----------|-------|--------|---------|
| `flowagent/generator/__init__.py` | 包入口，导出 WorkflowGenerator + scaffold_project | 4 | VERIFIED | 同时导出两个符号，`__all__` 正确设置 |
| `flowagent/generator/prompts.py` | build_system_prompt() + few-shot 示例 | 134 | VERIFIED | 实际输出长度 6261 字符，包含 JSON Schema 注入、2 个 few-shot 示例、字段说明 |
| `flowagent/generator/generator.py` | WorkflowGenerator 类，async generate，min_lines=60 | 124 | VERIFIED | 异步方法，MAX_RETRIES=3，temperature=0.2，client 在 generate() 内创建（避免事件循环绑定） |
| `flowagent/generator/scaffold.py` | scaffold_project 函数，min_lines=60 | 123 | VERIFIED | FileExistsError 守卫，ruamel.yaml 写出带注释的 workflow.yaml，只有 agent=llm 步骤生成 .j2 |
| `flowagent/cli/__init__.py` | CLI 包入口（空文件） | 4 | VERIFIED | 故意为空，避免触发 openai/asyncio 副作用 |
| `flowagent/cli/main.py` | Typer app + new/run/validate，min_lines=80 | 192 | VERIFIED | 192 行，三命令通过 Click 层验证；延迟导入模式正确实现 |
| `pyproject.toml` | 依赖 ruamel.yaml>=0.18、typer>=0.9，入口点配置 | - | VERIFIED | 两个依赖均已添加；`[project.scripts] flowagent = "flowagent.cli.main:app"` 正确配置 |

---

### Key Link Verification

#### Plan 04-01 Key Links (generator.py)

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `generator.py` | `WorkflowSchema.model_validate` | yaml.safe_load + model_validate | WIRED | `WorkflowSchema.model_validate(data)` 出现在 try 块，成功则直接返回 |
| `generator.py` | `security.clean_llm_output` | 直接导入 | WIRED | `from flowagent.core.security import clean_llm_output`；`cleaned = clean_llm_output(raw)` 在每次循环调用 |
| `generator.py` | messages list（error-feedback retry） | messages.append(assistant) | WIRED | `messages.append({"role": "assistant", "content": raw})` + `messages.append({"role": "user", ...})` 在异常处理块中 |

#### Plan 04-02 Key Links (scaffold.py)

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scaffold.py` | `WorkflowSchema.steps` | 遍历 schema.steps 生成 .j2 | WIRED | `for step in schema.steps: if step.agent != "llm": continue` 正确过滤 |
| `scaffold.py` | `ruamel.yaml YAML()` | 写出 workflow.yaml 和 config.yaml | WIRED | `yaml_writer = YAML()`；两个文件都通过 `yaml_writer.dump()` 写出 |
| `generator/__init__.py` | `scaffold.scaffold_project` | 直接导入并重新导出 | WIRED | `from flowagent.generator.scaffold import scaffold_project` 在 __init__.py 第 2 行 |

#### Plan 04-03 Key Links (cli/main.py)

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `main.py:new()` | `WorkflowGenerator` | `asyncio.run(generator.generate(description))` | WIRED | 延迟导入后实例化，`schema = asyncio.run(generator.generate(description))` |
| `main.py:new()` | `scaffold_project` | `scaffold_project(project_dir, schema, model)` | WIRED | 调用签名完全匹配 |
| `main.py:run()` | `DAGEngine` | `DAGEngine(str(workflow_path))` + `asyncio.run(engine.run())` | WIRED | 路径字符串传入，无参数 run()，返回摘要 dict |
| `main.py:validate()` | `load_workflow` | `load_workflow(workflow)` | WIRED | 捕获 FileNotFoundError 和 ValueError，Rich Panel 展示结果 |
| `pyproject.toml` | `flowagent.cli.main:app` | entry_points | WIRED | `flowagent = "flowagent.cli.main:app"` 在 `[project.scripts]` 节 |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| GEN-01 | 04-01 | 用户用自然语言描述业务场景，LLM 自动生成合法的 workflow.yaml | SATISFIED | WorkflowGenerator.generate() 异步调用 LLM，返回已验证的 WorkflowSchema |
| GEN-02 | 04-01 | 生成器使用 few-shot 示例 + Pydantic Schema 描述引导 LLM 输出 | SATISFIED | build_system_prompt() 注入 WorkflowSchema.model_json_schema() + 2 个 few-shot 示例（sequential + parallel-merge） |
| GEN-03 | 04-01 | 生成的 YAML 必须通过 Schema 验证，不合法时自动重试修复 | SATISFIED | MAX_RETRIES=3 error-feedback retry 循环；失败时追加错误上下文重试；耗尽后 raise ValueError |
| GEN-04 | 04-02 | 同时生成 prompt 模板文件和 config 配置 | SATISFIED | scaffold_project() 生成 prompts/*.j2（llm 步骤）+ config.yaml（含 api_key/base_url/model）；功能测试通过 |
| CLI-01 | 04-03 | `flowagent new` 通过 Rich 交互引导创建工作流项目 | SATISFIED | Typer 注册 new 命令，Rich Panel/prompt 交互，串联 WorkflowGenerator + scaffold_project |
| CLI-02 | 04-03 | `flowagent run <workflow.yaml>` 执行工作流 | SATISFIED | DAGEngine(str(path)) + asyncio.run(engine.run()) + Rich Table 展示摘要 dict |
| CLI-03 | 04-03 | `flowagent validate <workflow.yaml>` 校验配置合法性 | SATISFIED | load_workflow() 验证，Rich Panel 绿色通过/红色失败，实测 hello_world workflow 通过 |

**孤立需求检查:** REQUIREMENTS.md 中 Phase 4 映射的需求为 GEN-01/02/03/04 + CLI-01/02/03，与三个 PLAN 声明的需求完全一致，无孤立需求。

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `flowagent/generator/scaffold.py` | 40 | 文档字符串中含 "api_key placeholder" 字样触发反模式扫描 | Info | 零影响——是文档注释描述功能意图，非代码逻辑中的占位符 |

**说明:** 唯一触发的反模式 "placeholder" 出现在 docstring 注释行 `# LLM configuration with api_key placeholder`，属于文档性描述，不影响功能。无 Blocker/Warning 级别反模式。

---

### Human Verification Required

1. **flowagent new 端到端 LLM 调用**

   **Test:** 配置有效 API Key（如 GLM/OpenAI），运行 `flowagent new`，输入描述后完成生成
   **Expected:** 生成 project_dir/workflow.yaml（通过 schema 验证）+ prompts/*.j2 + config.yaml
   **Why human:** 需要真实 LLM API 调用；测试记录显示已通过（GLM API 端到端，checkpoint 人工批准），但无法从代码层面重现 LLM 响应

2. **flowagent run 完整执行摘要展示**

   **Test:** 运行 `flowagent run examples/hello_world/workflow.yaml`（hello_world 使用 echo agent，Phase 4 未实现）
   **Expected:** 展示 Rich Table 摘要（succeeded/failed/skipped/total_steps/耗时/运行目录）；echo agent 未注册属于预期，run 命令接口本身应正确
   **Why human:** echo agent 未注册的行为需人工确认不影响 CLI 接口正确性；摘要表格格式需视觉验证

---

### Gaps Summary

无 gap。所有 7 项需求均已满足，4 个 observable truth 全部通过三级验证（存在 → 实质内容 → 连线），关键链路全部 WIRED。

---

## 验证详情

### Typer 命令注册说明

验证中发现 `app.registered_commands` 中命令的 `.name` 属性为 `None`，这是 Typer 版本的正常行为——函数名称在 Click 转换层才被解析。通过 `typer.main.get_command(app).commands.keys()` 确认实际注册了 `new`、`run`、`validate` 三个命令，`--help` 输出也正确显示三个子命令，此问题不影响功能。

### 依赖文件实际行数

| 文件 | 实际行数 | 计划要求 |
|------|---------|---------|
| generator.py | 124 | min_lines=60 |
| prompts.py | 134 | — |
| scaffold.py | 123 | min_lines=60 |
| cli/main.py | 192 | min_lines=80 |

所有文件均远超最低行数要求，且内容实质，无空壳实现。

---

_Verified: 2026-03-15T09:00:00Z_
_Verifier: Claude Sonnet 4.6 (gsd-verifier)_
