# Stack Research

**Domain:** Python multi-agent workflow framework (asyncio-first, OpenAI-compatible, DAG scheduling)
**Researched:** 2026-03-15
**Confidence:** HIGH (core libraries verified via PyPI official API; versions confirmed current)

---

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.10+ | Runtime | Required by project constraints; 3.10 introduces structural pattern matching and `match` statements useful for DAG dispatch logic. 3.12+ recommended for asyncio task improvements (`TaskGroup`, `ExceptionGroup`). |
| pydantic | 2.12.5 | Data validation, workflow config models | Fastest Rust-backed validation engine in Python; v2 brings 5-17x speedup over v1; native support for discriminated unions needed for heterogeneous agent configs; project constraint already specifies pydantic v2. |
| pydantic-settings | 2.13.1 | Environment + YAML config loading | Official pydantic extension; loads from `.env`, env vars, and custom sources; integrates with pydantic v2 model_config natively; avoids custom config parsing boilerplate. |
| openai | 2.28.0 | LLM API client (OpenAI-compatible) | Official OpenAI SDK; `AsyncOpenAI(base_url=..., api_key=...)` pattern supports any OpenAI-compatible endpoint (DeepSeek, Zhipu, local vLLM) without additional adapters; built on httpx async transport; streaming supported via `stream=True`. |
| httpx | 0.28.1 | Async HTTP client (underlying transport) | Powers the openai SDK internally; expose directly only when you need fine-grained timeout/retry control per provider or custom middleware for Chinese model endpoints. |
| ruamel.yaml | 0.19.1 | YAML parsing with round-trip preservation | Preserves comments and formatting on write-back — critical for YAML hot-reload that must not corrupt user-authored workflow files. PyYAML cannot do round-trip; use ruamel.yaml exclusively. |
| watchdog | 6.0.0 | File system events for hot-reload | Production-stable inotify/FSEvents/ReadDirectoryChangesW watcher; emits events on YAML file change; trigger config reload callback without polling. Watchdog + ruamel.yaml is the correct pairing for YAML hot-reload. |
| typer | 0.24.1 | CLI interface | Built on Click; uses Python type hints to auto-generate commands, help text, and shell completions with zero boilerplate; requires Python 3.10+ matching project constraint; Rich integration gives colored output for free. |
| structlog | 25.5.0 | Structured logging | Production-ready JSON log output; processor pipeline enriches every log event with agent ID, workflow ID, step name automatically via `contextvars`; integrates with OpenTelemetry for distributed tracing. Preferred over loguru because structlog has first-party OpenTelemetry support — critical for debugging distributed DAG execution. |

### Database / Storage

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| SQLite (stdlib `aiosqlite`) | `aiosqlite` 0.21+ | Async persistent state store | Zero-dependency; perfect for heartbeat state, execution logs, self-reflection history; aiosqlite wraps stdlib sqlite3 with async/await; no server process. |
| sqlite-vec | 0.1.6 | Vector similarity search for long-term memory | SQLite extension that adds `vec_each()` and KNN search; enables semantic memory retrieval without running a separate vector DB (Chroma, Qdrant add operational complexity); embedded in the same SQLite file. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.2.1 | Test runner | Always; standard Python test framework with rich plugin ecosystem |
| pytest-asyncio | 1.1.0 | Async test support | Required for testing all async workflow execution paths; set `asyncio_mode = "auto"` in `pyproject.toml` |
| rich | latest (typer dep) | Terminal output formatting | Automatic transitive dep from typer; use `rich.console.Console` for progress tables, agent status panels in CLI |
| tenacity | 9.x | Retry with exponential backoff | LLM API calls will fail transiently; tenacity provides `@retry(wait=wait_exponential(...), stop=stop_after_attempt(3))` decorator that works with async functions |
| anyio | 4.x | Async backend abstraction | Underlying dep of httpx and openai SDK; pin to avoid version conflicts with asyncio event loop |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| uv | Dependency management and virtual environments | Significantly faster than pip/poetry; use `uv sync` for reproducible installs; `pyproject.toml`-native |
| ruff | Linter + formatter | Replaces black + isort + flake8 in one tool; 10-100x faster; configure via `pyproject.toml` `[tool.ruff]` |
| mypy | Static type checker | With pydantic v2 and typer both being type-hint-driven, mypy catches integration bugs at dev time; use `pydantic.mypy` plugin |
| pre-commit | Git hook manager | Runs ruff + mypy on every commit; prevents type regressions entering the codebase |

---

## Installation

```bash
# Core runtime
pip install "pydantic>=2.12.5" "pydantic-settings>=2.13.1"
pip install "openai>=2.28.0" "httpx>=0.28.1"
pip install "ruamel.yaml>=0.19.1" "watchdog>=6.0.0"
pip install "typer>=0.24.1" "structlog>=25.5.0"
pip install "aiosqlite>=0.21" "sqlite-vec>=0.1.6"
pip install "tenacity>=9.0"

# Dev dependencies
pip install "pytest>=9.2.1" "pytest-asyncio>=1.1.0"
pip install "ruff" "mypy" "pre-commit"
```

Or with uv (recommended):

```bash
uv add pydantic pydantic-settings openai httpx "ruamel.yaml" watchdog typer structlog aiosqlite sqlite-vec tenacity
uv add --dev pytest pytest-asyncio ruff mypy pre-commit
```

---

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| LLM client | openai SDK (base_url override) | litellm | litellm adds ~50 transitive deps and its own abstraction layer; `openai(base_url=..., api_key=...)` gives identical capability with zero overhead — DeepSeek and Zhipu both expose OpenAI-compatible APIs |
| LLM client | openai SDK | anthropic SDK | Anthropic SDK only covers Claude; project requires Chinese model compatibility which uses OpenAI format |
| Config + validation | pydantic v2 + ruamel.yaml | dynaconf / hydra | dynaconf is simpler but no round-trip YAML; hydra is powerful but heavy and opinionated about CLI structure — conflicts with typer-based CLI design |
| YAML parsing | ruamel.yaml | PyYAML | PyYAML loses comments and reformats on save, breaking hot-reload workflows authored by users |
| CLI | typer | click (direct) | typer IS click underneath; typer's type-hint API removes all decorator boilerplate and auto-wires pydantic model options |
| Logging | structlog | loguru | loguru lacks first-party OpenTelemetry integration; structlog processor pipeline maps directly to `contextvars` for per-agent log enrichment |
| Vector store | sqlite-vec | chromadb / qdrant | chroma and qdrant require separate process/server; sqlite-vec is embedded, zero-ops, co-located with the rest of the state |
| Agent framework base | custom (no base framework) | LangChain / LangGraph | Project explicitly excludes LangChain; LangGraph would be a reasonable alternative but adds framework lock-in; building custom DAG engine is feasible given asyncio expertise and keeps the "democratized" value proposition |
| Task scheduling | custom asyncio DAG | airflow / prefect | airflow/prefect require servers, databases, and workers; overkill for in-process DAG execution; asyncio.TaskGroup handles parallel step execution natively in Python 3.11+ |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| LangChain | Explicitly excluded by project constraint; 300+ transitive deps; abstractions obscure debugging; version churn is high | Direct openai SDK + custom orchestration |
| PyYAML | Loses YAML comments and formatting on round-trip write; corrupts user-authored workflow files | ruamel.yaml |
| threading | asyncio-first constraint; mixing threads + asyncio event loop causes subtle deadlocks and blocking | asyncio + anyio |
| pickle for state serialization | Security risk; breaks across Python versions; not human-readable | JSON via pydantic model_dump() + sqlite |
| celery / dramatiq | Requires Redis/RabbitMQ broker; unnecessary for in-process DAG; adds operational complexity | asyncio.TaskGroup + asyncio.Queue |
| loguru | No first-party OpenTelemetry support; hard to add structured context propagation across async tasks | structlog with contextvars |
| requests (sync HTTP) | Blocks asyncio event loop; will stall entire workflow when making LLM API calls | httpx.AsyncClient via openai AsyncOpenAI |

---

## Stack Patterns by Variant

**If supporting local LLMs (Ollama, vLLM):**
- Use `AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")` — same client, zero code change
- No additional library needed; all OpenAI-compatible local servers use the same schema

**If adding observability / tracing:**
- Add `opentelemetry-sdk` + `opentelemetry-instrumentation-httpx`
- structlog already emits structured JSON; attach OTEL trace/span IDs via structlog processor
- Do NOT add this in early phases — premature optimization

**If workflow configs need templating (dynamic prompt injection):**
- Use stdlib `string.Template` or Jinja2 for YAML template rendering before pydantic parsing
- Jinja2 is the right choice if conditionals are needed in prompt templates

**If adding a REST API / web UI in later phases:**
- FastAPI (asyncio-native, pydantic v2 built-in) is the correct extension
- Do NOT add FastAPI in early phases; CLI-first approach reduces complexity

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| pydantic 2.12.5 | pydantic-settings 2.13.1 | pydantic-settings requires pydantic >= 2.7.0 — confirmed compatible |
| openai 2.28.0 | httpx 0.28.1 | openai SDK bundles httpx internally; avoid installing conflicting httpx versions |
| typer 0.24.1 | Python 3.10+ | typer >= 0.12 requires Python 3.7+; 0.24.x requires 3.10+ — matches project constraint |
| pytest-asyncio 1.1.0 | pytest 9.2.1 | Both require Python 3.9+; compatible. Set `asyncio_mode = "auto"` to avoid per-test markers |
| sqlite-vec 0.1.6 | aiosqlite 0.21+ | sqlite-vec is a C extension loaded via `sqlite3.load_extension()`; aiosqlite passes through to stdlib sqlite3 |
| structlog 25.5.0 | Python 3.10+ | structlog 25.x requires Python 3.9+; fully compatible |

---

## Sources

- PyPI official API (`https://pypi.org/pypi/{package}/json`) — version numbers for pydantic, pydantic-settings, openai, httpx, typer, structlog, watchdog, ruamel.yaml, sqlite-vec, pytest-asyncio — **HIGH confidence**
- https://docs.pydantic.dev/latest/changelog/ — pydantic v2.12 release notes and v2.13 beta status — **HIGH confidence**
- https://pydantic-settings.readthedocs.io — pydantic-settings YAML source support — **MEDIUM confidence**
- https://github.com/NowanIlfideme/pydantic-yaml — round-trip YAML for pydantic models — **MEDIUM confidence**
- https://github.com/openai/openai-python — base_url override pattern for OpenAI-compatible APIs — **HIGH confidence**
- https://www.structlog.org/en/stable/ — structlog 25.5.0 production docs — **HIGH confidence**
- WebSearch: "Python multi-agent workflow framework 2025 best libraries asyncio pydantic" — ecosystem survey — **MEDIUM confidence (cross-verified with official docs)**
- WebSearch: "Python asyncio semaphore rate limiting LLM API calls best practices 2025" — rate limiting patterns — **MEDIUM confidence**

---
*Stack research for: FlowAgent — Python multi-agent workflow framework*
*Researched: 2026-03-15*
