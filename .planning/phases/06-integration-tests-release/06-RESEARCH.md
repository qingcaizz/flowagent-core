# Phase 06: 集成测试 + 发布 - Research

**Researched:** 2026-03-15
**Domain:** pytest-asyncio E2E testing + Python PyPI packaging + GitHub Actions CI
**Confidence:** HIGH

## Summary

本阶段目标是为 FlowAgent 建立 E2E 测试套件并完成 PyPI 发布准备。代码库已有清晰的关注点分离：DAGEngine 处理调度，BaseAgent 定义接口，SharedState 管理状态。这使得 E2E 测试可以通过注册"假 Agent"来覆盖核心路径，完全无需调用真实 LLM API。

E2E 测试的核心策略是：注册测试专用 Agent（继承 BaseAgent），用 DAGEngine 运行临时 workflow.yaml（写入 tmp_path），断言 summary 字典和 SharedState 内容。四条核心路径（顺序执行、并行执行、条件分支、LLM 生成）均可用此方式覆盖，LLM 路径通过 unittest.mock.AsyncMock patch LLMAgent.run 实现无 API 测试。

PyPI 发布方面，现有 pyproject.toml 已有基础结构但缺少 classifiers、license、readme、keywords、project.urls 等元数据。CI 流水线需要新建 .github/workflows/ci.yml，包含 lint（ruff）、type-check（mypy）、test（pytest）三个 job，使用 needs 保证顺序。

**Primary recommendation:** 用 pytest-asyncio auto mode + tmp_path 固件 + 注册假 Agent 写 E2E 测试；pyproject.toml 补全 PyPI 元数据；GitHub Actions 三 job 流水线（lint → typecheck → test）。

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pytest | >=8.0 | 测试框架 | Python 生态标准 |
| pytest-asyncio | >=0.24 | async 测试支持 | DAGEngine 全链路 async |
| unittest.mock | stdlib | Mock/AsyncMock | 无需额外依赖，Mock LLMAgent |
| ruff | >=0.4 | lint + format | 替代 flake8+black，极快 |
| mypy | >=1.10 | 类型检查 | 项目已用类型注解 |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest-cov | >=5.0 | 覆盖率报告 | CI 中加 --cov 参数时 |
| build | >=1.0 | 构建 wheel/sdist | 发布前本地验证 |
| twine | >=5.0 | 上传 PyPI | 手动发布或 CI 发布 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| unittest.mock.AsyncMock | pytest-mock (mocker fixture) | pytest-mock 更方便但增加依赖；AsyncMock 已内置 stdlib |
| ruff | flake8 + black + isort | ruff 单工具替代三者，速度快 10x |
| GitHub Actions pypa/gh-action-pypi-publish | twine upload | Actions 支持 Trusted Publisher（无需 token），更安全 |

**Installation (dev dependencies):**
```bash
pip install pytest pytest-asyncio pytest-cov ruff mypy build twine
```

或在 pyproject.toml 中：
```toml
[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "ruff>=0.4",
    "mypy>=1.10",
    "build>=1.0",
    "twine>=5.0",
]
```

## Architecture Patterns

### Recommended Project Structure
```
tests/
├── conftest.py           # 全局 fixtures：fake_agent 注册、tmp workflow 创建
├── e2e/
│   ├── __init__.py
│   ├── test_sequential.py    # 顺序执行路径
│   ├── test_parallel.py      # 并行执行路径
│   ├── test_conditional.py   # 条件分支路径
│   └── test_nl_generation.py # 自然语言生成路径（mock LLMAgent）
└── test_ssti.py          # 已存在，单元级安全测试

.github/
└── workflows/
    └── ci.yml            # lint + typecheck + test 三 job

```

### Pattern 1: 临时 workflow + 假 Agent 的 E2E 测试模式
**What:** 在 conftest.py 中注册测试专用 FakeAgent，用 tmp_path 写入 workflow.yaml，用 DAGEngine 运行并断言结果
**When to use:** 所有不涉及真实 LLM 的 E2E 测试（顺序、并行、条件分支）

```python
# Source: 基于 flowagent/core/engine.py + agents/base.py 接口推导
import asyncio
import textwrap
import pytest
from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent, registry
from flowagent.core.engine import DAGEngine

# 注册一个确定性假 Agent（测试专用）
@register_agent("fake_echo")
class FakeEchoAgent(BaseAgent):
    async def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            output={"echo": ctx.config.get("message", "ok")},
            status="success",
        )

@pytest.mark.asyncio
async def test_sequential_execution(tmp_path):
    yaml_content = textwrap.dedent("""\
        name: test_sequential
        version: "1.0"
        default_timeout: null
        steps:
          - id: step_a
            agent: fake_echo
            config:
              message: "hello"
          - id: step_b
            agent: fake_echo
            depends_on: [step_a]
            config:
              message: "world"
    """)
    wf = tmp_path / "workflow.yaml"
    wf.write_text(yaml_content, encoding="utf-8")

    engine = DAGEngine(str(wf))
    result = await engine.run()

    assert result["succeeded"] == 2
    assert result["failed"] == 0
    assert result["skipped"] == 0
```

### Pattern 2: AsyncMock patch LLMAgent 的 NL 生成 E2E 测试
**What:** 用 unittest.mock.patch + AsyncMock 替换 LLMAgent.run，测试完整 workflow 路径而不调用 OpenAI API
**When to use:** 测试含 "llm" agent 的 workflow，或测试 WorkflowGenerator

```python
# Source: Python stdlib unittest.mock 官方文档
import asyncio
from unittest.mock import AsyncMock, patch
import pytest
from flowagent.agents.base import AgentResult
from flowagent.core.engine import DAGEngine

@pytest.mark.asyncio
async def test_nl_generation_path(tmp_path):
    """LLM 路径：patch LLMAgent.run，验证 DAGEngine 正确调用并存储输出。"""
    mock_result = AgentResult(
        output={"text": "scam detected", "score": 0.95},
        status="success",
    )
    yaml_content = textwrap.dedent("""\
        name: test_llm_path
        version: "1.0"
        default_timeout: null
        steps:
          - id: classify
            agent: llm
            config:
              model: gpt-4o
              prompt: "Classify: {{ state }}"
    """)
    wf = tmp_path / "workflow.yaml"
    wf.write_text(yaml_content, encoding="utf-8")

    with patch(
        "flowagent.agents.llm.LLMAgent.run",
        new_callable=AsyncMock,
        return_value=mock_result,
    ):
        engine = DAGEngine(str(wf))
        result = await engine.run()

    assert result["succeeded"] == 1
    assert result["failed"] == 0
```

### Pattern 3: 条件分支 E2E 测试
**What:** 构造一个有 condition 的 workflow，预设 SharedState 数据，断言分支步骤按预期 skip
**When to use:** 验证 evaluate_condition + DAGEngine 分支逻辑

```python
# Source: 基于 flowagent/core/condition.py + engine.py 接口推导
@pytest.mark.asyncio
async def test_conditional_branch(tmp_path):
    """condition=False 的步骤应被跳过，不影响后续无依赖步骤。"""
    yaml_content = textwrap.dedent("""\
        name: test_conditional
        version: "1.0"
        default_timeout: null
        steps:
          - id: always_run
            agent: fake_echo
            config:
              message: "base"
          - id: should_skip
            agent: fake_echo
            depends_on: [always_run]
            condition: "False"
            config:
              message: "never"
          - id: final
            agent: fake_echo
            depends_on: [always_run]
            config:
              message: "done"
    """)
    wf = tmp_path / "workflow.yaml"
    wf.write_text(yaml_content, encoding="utf-8")

    engine = DAGEngine(str(wf))
    result = await engine.run()

    assert result["succeeded"] == 2   # always_run + final
    assert result["skipped"] == 1     # should_skip
```

### Pattern 4: 并行执行 E2E 测试
**What:** 构造同一 layer 有多个步骤的 workflow，断言 all succeeded 且 elapsed 合理
**When to use:** 验证 asyncio.gather 并发执行正确性

```python
@pytest.mark.asyncio
async def test_parallel_execution(tmp_path):
    """同 layer 步骤应并发执行，均返回 succeeded。"""
    yaml_content = textwrap.dedent("""\
        name: test_parallel
        version: "1.0"
        default_timeout: null
        steps:
          - id: branch_a
            agent: fake_echo
            config:
              message: "a"
          - id: branch_b
            agent: fake_echo
            config:
              message: "b"
          - id: merge
            agent: fake_echo
            depends_on: [branch_a, branch_b]
            config:
              message: "merged"
    """)
    wf = tmp_path / "workflow.yaml"
    wf.write_text(yaml_content, encoding="utf-8")

    engine = DAGEngine(str(wf))
    result = await engine.run()

    assert result["succeeded"] == 3
    assert result["failed"] == 0
```

### Pattern 5: conftest.py 集中管理 fixtures
```python
# tests/conftest.py
import textwrap
from pathlib import Path
import pytest
from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent

# 注册测试 Agent（模块级，只注册一次）
@register_agent("fake_echo")
class FakeEchoAgent(BaseAgent):
    async def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            output={"echo": ctx.config.get("message", "ok")},
            status="success",
        )

@pytest.fixture
def make_workflow(tmp_path):
    """Factory fixture: 接受 yaml 字符串，写入 tmp_path，返回路径。"""
    def _factory(yaml_content: str) -> Path:
        wf = tmp_path / "workflow.yaml"
        wf.write_text(textwrap.dedent(yaml_content), encoding="utf-8")
        return wf
    return _factory
```

### Pattern 6: pyproject.toml 补全 PyPI 元数据
```toml
# Source: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "flowagent"
version = "0.1.0"
description = "YAML-driven multi-agent workflow engine"
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
requires-python = ">=3.10"
keywords = ["agent", "workflow", "llm", "yaml", "multi-agent", "dag"]
authors = [
    {name = "FlowAgent Contributors"}
]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Topic :: Software Development :: Libraries :: Application Frameworks",
    "Topic :: Scientific/Engineering :: Artificial Intelligence",
]
dependencies = [
    "pydantic>=2.0",
    "pyyaml>=6.0",
    "rich>=13.0",
    "aiofiles>=23.0",
    "openai>=1.50",
    "jinja2>=3.1",
    "httpx>=0.24",
    "ruamel.yaml>=0.18",
    "watchdog>=6.0",
    "typer>=0.9",
]

[project.urls]
Homepage = "https://github.com/your-org/flowagent"
Repository = "https://github.com/your-org/flowagent"
"Bug Tracker" = "https://github.com/your-org/flowagent/issues"

[project.scripts]
flowagent = "flowagent.cli.main:app"

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "ruff>=0.4",
    "mypy>=1.10",
    "build>=1.0",
    "twine>=5.0",
]

[tool.setuptools.packages.find]
where = ["."]
include = ["flowagent*"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "UP"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.10"
strict = false
ignore_missing_imports = true
```

### Pattern 7: GitHub Actions CI workflow
```yaml
# Source: https://docs.github.com/en/actions/use-cases-and-examples/building-and-testing/building-and-testing-python
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [main, master]
  pull_request:
    branches: [main, master]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: "pip"
      - run: pip install ruff
      - run: ruff check .
      - run: ruff format --check .

  typecheck:
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: "pip"
      - run: pip install -e ".[dev]"
      - run: mypy flowagent/

  test:
    runs-on: ubuntu-latest
    needs: [lint, typecheck]
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: "pip"
      - run: pip install -e ".[dev]"
      - run: pytest tests/ -v --tb=short
```

### Anti-Patterns to Avoid
- **全局 registry 污染测试隔离：** 每个 E2E 测试用例注册的假 Agent 会留在全局 registry 中。解决：在 conftest.py 模块级统一注册，避免在每个测试内部重复注册。
- **在 E2E 测试中直接调用真实 OpenAI API：** CI 环境无 API Key 会导致测试失败。对 LLM 路径必须 patch LLMAgent.run。
- **asyncio_mode 未配置导致 PytestUnraisableExceptionWarning：** 必须在 pyproject.toml 中设置 `asyncio_mode = "auto"` 或在每个 async 测试加 `@pytest.mark.asyncio`。
- **Windows CI 中 event loop 问题：** Windows 的 ProactorEventLoop 与某些库不兼容，cli/main.py 已在顶层设置 WindowsSelectorEventLoopPolicy。CI 使用 ubuntu-latest 不受影响，无需额外处理。
- **pyproject.toml 缺少 README/LICENSE 文件：** 上传 PyPI 前必须在项目根目录存在 README.md 和 LICENSE 文件，否则 twine check 失败。

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Async 测试执行 | 手动 asyncio.run() 包装 | pytest-asyncio asyncio_mode=auto | event loop 生命周期复杂，跨测试隔离难 |
| LLM 返回模拟 | 手写 fake HTTP server | unittest.mock.AsyncMock | AsyncMock 直接 patch 方法，零网络开销 |
| Python 包构建 | 手写 setup.py | setuptools + build | PEP 517/518 标准，PyPI 兼容 |
| CI lint | 手写 shell 脚本 | ruff check + ruff format | 单工具覆盖 flake8+black+isort |
| PyPI 上传 | curl API | twine upload / pypa/gh-action-pypi-publish | 处理认证、metadata 校验、版本冲突 |

**Key insight:** E2E 测试的核心难点在于 async + 真实 LLM 的解耦。FlowAgent 的 register_agent 装饰器机制天然支持注入测试 Agent，无需修改 DAGEngine 代码——这是最优雅的测试策略。

## Common Pitfalls

### Pitfall 1: 假 Agent 在多测试间被重复注册
**What goes wrong:** 在多个测试文件中都用 @register_agent("fake_echo") 注册同名 Agent，第二次注册可能覆盖或报错（取决于 registry 实现）
**Why it happens:** Python 模块级代码只执行一次，但多个测试文件 import 时可能触发多次注册
**How to avoid:** 所有测试 Agent 统一在 tests/conftest.py 注册，conftest.py 由 pytest 全局加载一次
**Warning signs:** `KeyError: 'fake_echo already registered'` 或测试间 Agent 行为互相干扰

### Pitfall 2: asyncio_mode 未设置导致测试不被识别为 async
**What goes wrong:** async def test_xxx 没有 @pytest.mark.asyncio 标记，且未设置 asyncio_mode=auto，pytest 会跳过该测试（不报错，静默跳过）
**Why it happens:** pytest-asyncio 默认 strict 模式要求显式标记
**How to avoid:** pyproject.toml 中设置 `[tool.pytest.ini_options] asyncio_mode = "auto"`
**Warning signs:** 测试显示 "passed" 但数量异常少，或 async 测试没有真正被 await

### Pitfall 3: tmp_path 路径包含中文或空格导致 DAGEngine 加载失败
**What goes wrong:** pytest tmp_path 在某些 Windows 系统下包含用户名（中文），yaml 文件路径解析失败
**Why it happens:** Path.open() 对中文路径处理正常，但某些系统函数不行
**How to avoid:** DAGEngine 接受 str，使用 Path(tmp_path / "workflow.yaml") 并转 str；已有代码用 str() 转换，应无问题
**Warning signs:** FileNotFoundError 或 UnicodeDecodeError 在 Windows 本地运行时出现

### Pitfall 4: pyproject.toml 缺少 README.md 导致 PyPI 元数据不完整
**What goes wrong:** `twine check dist/*` 报 `The description failed to render` 或 PyPI 页面无说明文字
**Why it happens:** pyproject.toml 的 `readme = "README.md"` 指向不存在的文件
**How to avoid:** 06-02 计划必须先创建 README.md，再补全 pyproject.toml；twine check 作为 CI 验证步骤
**Warning signs:** `twine check dist/*` 输出 FAILED 或 WARNING

### Pitfall 5: CI 中 LLM 相关测试因无 OPENAI_API_KEY 而 hanging 或失败
**What goes wrong:** 测试尝试连接 OpenAI API，在 CI 中超时或认证失败，导致整个 test job 超时
**Why it happens:** LLMAgent 在 run() 内创建 AsyncOpenAI client，未被 mock 时会真实发起 HTTP 请求
**How to avoid:** NL 生成路径 E2E 测试必须 patch LLMAgent.run；CI 不设置 OPENAI_API_KEY（避免误用）
**Warning signs:** CI test job 超过 60s 无输出，或出现 `openai.AuthenticationError`

### Pitfall 6: pytest-asyncio 0.24+ 的 event loop scope 变更
**What goes wrong:** 0.23+ 版本废弃了 session-scoped event_loop fixture，改用 asyncio_event_loop_policy
**Why it happens:** pytest-asyncio 在 0.23 版本重构了 event loop 管理
**How to avoid:** 不要自定义 session-scoped event_loop fixture；用 asyncio_mode=auto + function scope（默认）足够
**Warning signs:** `DeprecationWarning: pytest-asyncio will close the event loop for you`

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| setup.py | pyproject.toml (PEP 517/518) | 2020+ | setuptools 直接读 pyproject.toml，setup.py 不再需要 |
| pytest.mark.asyncio 每个测试标记 | asyncio_mode = "auto" | pytest-asyncio 0.18+ | 减少样板代码 |
| session-scoped event_loop fixture | asyncio_event_loop_policy | pytest-asyncio 0.23+ | 旧方式会触发 DeprecationWarning |
| flake8 + black + isort | ruff | 2023+ | 单工具 10x 速度，规则兼容 |
| PyPI token 手动管理 | Trusted Publisher (OIDC) | 2023+ | GitHub Actions 无需存储 token |
| license = {text = "MIT"} | license = "MIT" (SPDX) | PEP 639, 2024 | License:: classifiers 被废弃 |

**Deprecated/outdated:**
- `setup.py`：不再需要，setuptools 直接解析 pyproject.toml
- `pytest.ini` 单独文件：合并入 pyproject.toml `[tool.pytest.ini_options]`
- `session`-scoped `event_loop` fixture：pytest-asyncio 0.23+ 废弃

## Open Questions

1. **registry 是否支持重复注册检测**
   - What we know: flowagent/core/registry.py 未在本次研究中完整读取
   - What's unclear: 重复 register_agent 同名 Agent 是否报错或静默覆盖
   - Recommendation: 执行阶段读取 registry.py 确认，conftest.py 中用 try/except 保护注册

2. **mypy strict 模式是否已全面通过**
   - What we know: 代码库有类型注解，但 strict 级别未验证
   - What's unclear: 是否有 `Any` 残留或缺少 stub 的第三方库导致 mypy 报错
   - Recommendation: CI 初期用 `mypy flowagent/ --ignore-missing-imports`（非 strict），视情况收紧

3. **flowagent.egg-info 目录是否需要清理**
   - What we know: git status 显示 `flowagent.egg-info/` 未被 gitignore
   - What's unclear: 是否影响 `pip install .` 或 build 产物
   - Recommendation: 06-02 计划中补全 .gitignore，排除 dist/ *.egg-info/ __pycache__/

## Sources

### Primary (HIGH confidence)
- 代码库直接读取：`flowagent/core/engine.py`、`flowagent/core/schema.py`、`flowagent/core/state.py`、`flowagent/agents/base.py`、`flowagent/agents/__init__.py`、`flowagent/cli/main.py`、`pyproject.toml`
- [Python Packaging User Guide - Writing pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) — classifiers, license, readme, project.urls 字段
- [pytest-asyncio docs - Configuration](https://pytest-asyncio.readthedocs.io/en/stable/reference/configuration.html) — asyncio_mode 配置

### Secondary (MEDIUM confidence)
- [GitHub Docs - Building and testing Python](https://docs.github.com/en/actions/use-cases-and-examples/building-and-testing/building-and-testing-python) — GitHub Actions CI 结构
- [Ruff Configuration docs](https://docs.astral.sh/ruff/configuration/) — pyproject.toml 配置格式
- [Python stdlib unittest.mock](https://docs.python.org/3/library/unittest.mock.html) — AsyncMock 用法

### Tertiary (LOW confidence)
- WebSearch 结果：pytest-asyncio 0.24 event loop scope 变更（未直接验证 changelog）

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — pytest/pytest-asyncio/ruff/mypy 均为成熟稳定工具，版本确认
- Architecture (E2E test patterns): HIGH — 基于代码库实际接口推导，register_agent + tmp_path 模式直接可行
- PyPI metadata: HIGH — 官方文档直接验证
- CI workflow: MEDIUM — 基于 GitHub Docs 官方文档，具体 job 结构经 WebSearch 交叉验证
- Pitfalls: MEDIUM — 部分来自 WebSearch，部分来自代码库分析推导

**Research date:** 2026-03-15
**Valid until:** 2026-06-15（pytest-asyncio API 变化较频繁，建议 3 个月内有效）
