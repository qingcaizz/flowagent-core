---
phase: 06-integration-tests-release
plan: "01"
subsystem: testing
tags: [pytest, pytest-asyncio, e2e, dag-engine, fake-agents, mock, asyncio]

requires:
  - phase: 05-hotreload-viz-examples
    provides: DAGEngine, condition evaluation, agent registry, built-in agents
  - phase: 06-02
    provides: asyncio_mode=auto in pyproject.toml (prerequisite for E2E tests)

provides:
  - tests/e2e/ directory with 4 core-path E2E test files (8 tests total)
  - FakeEchoAgent, FakeCounterAgent, FakeRuleAgent registered in conftest.py
  - make_workflow fixture for isolated YAML-based workflow test creation
  - LLM mock pattern via unittest.mock.AsyncMock (no API key required in CI)

affects: [CI pipeline, PyPI release verification]

tech-stack:
  added: [pytest-asyncio>=0.24 (runtime install confirmed)]
  patterns: [fake-agent-registry pattern, tmp_path workflow fixture, AsyncMock LLM patch]

key-files:
  created:
    - tests/conftest.py
    - tests/e2e/__init__.py
    - tests/e2e/test_sequential.py
    - tests/e2e/test_parallel.py
    - tests/e2e/test_conditional.py
    - tests/e2e/test_llm_path.py
  modified:
    - pyproject.toml (added asyncio_default_fixture_loop_scope = "function")

key-decisions:
  - "Fake agents registered at module level in conftest.py (not in fixtures) — ensures registry populated before any engine.run() call"
  - "make_workflow uses textwrap.dedent + tmp_path isolation — each test gets its own workflow.yaml with no shared state"
  - "LLM path patched via patch('flowagent.agents.llm.LLMAgent.run') not openai client — tests framework routing not provider"
  - "asyncio_default_fixture_loop_scope='function' added to pyproject.toml — eliminates pytest-asyncio deprecation warning"

patterns-established:
  - "E2E pattern: make_workflow(yaml_str) -> DAGEngine(str(wf)) -> await engine.run() -> assert result dict"
  - "LLM mock pattern: patch LLMAgent.run with AsyncMock(return_value=AgentResult) inside with block"
  - "Fake agent pattern: @register_agent at module level, minimal run() returning AgentResult directly"

requirements-completed: []

duration: 12min
completed: 2026-03-15
---

# Phase 06 Plan 01: E2E Test Suite Summary

**pytest E2E suite covering 4 core DAGEngine paths (sequential, parallel, conditional, LLM-mocked) — 8 tests pass in 0.20s with zero real API calls**

## Performance

- **Duration:** 12 min
- **Started:** 2026-03-15T08:40:00Z
- **Completed:** 2026-03-15T08:52:24Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Established `tests/e2e/` directory with shared `conftest.py` registering 3 fake agents (FakeEchoAgent, FakeCounterAgent, FakeRuleAgent) and a `make_workflow` fixture
- Implemented 4 E2E test files covering all core execution paths: sequential depends_on chain with fail-fast, parallel concurrent steps with max_concurrency, condition=True/False branch routing, and LLMAgent mocked via AsyncMock
- All 8 E2E tests + 3 existing SSTI tests pass (11/11) in a single pytest run

## Task Commits

1. **Task 1: conftest.py + tests/e2e/__init__.py** - `c3b7806` (feat)
2. **Task 2: Four E2E test paths** - `7c9c652` (feat)

## Files Created/Modified

- `tests/conftest.py` — FakeEchoAgent/FakeCounterAgent/FakeRuleAgent module-level registration + make_workflow fixture
- `tests/e2e/__init__.py` — package marker for pytest discovery
- `tests/e2e/test_sequential.py` — sequential depends_on + fail-fast propagation (2 tests)
- `tests/e2e/test_parallel.py` — concurrent layer execution + max_concurrency=1 enforcement (2 tests)
- `tests/e2e/test_conditional.py` — condition gate True executes / False skips (2 tests)
- `tests/e2e/test_llm_path.py` — LLMAgent.run mocked, cross-agent-type DAG chain (2 tests)
- `pyproject.toml` — added asyncio_default_fixture_loop_scope = "function"

## Decisions Made

- Fake agents registered at module level (not inside fixtures) to ensure global registry is populated before any engine resolves agent types during workflow execution
- LLM path tested by patching `flowagent.agents.llm.LLMAgent.run` not the OpenAI client, testing FlowAgent's routing layer rather than the provider adapter
- `asyncio_default_fixture_loop_scope = "function"` added to suppress pytest-asyncio deprecation warning, making CI output cleaner

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Installed missing pytest-asyncio at runtime**
- **Found during:** Task 2 (running pytest for first time)
- **Issue:** pytest-asyncio not installed in the current environment; all 8 async tests were skipped with "PytestUnhandledCoroutineWarning"
- **Fix:** `pip install pytest-asyncio` (package was already declared in pyproject.toml `[dev]` extras, just not installed in this environment)
- **Files modified:** none (environment-level fix)
- **Verification:** Re-ran pytest, all 8 tests collected and passed
- **Committed in:** Not committed (environment install, not code change)

**2. [Rule 2 - Missing Critical] Added asyncio_default_fixture_loop_scope to suppress deprecation**
- **Found during:** Task 2 (first successful test run)
- **Issue:** pytest-asyncio 1.3.0 warns `asyncio_default_fixture_loop_scope` is unset — will change behavior in future versions
- **Fix:** Added `asyncio_default_fixture_loop_scope = "function"` to `[tool.pytest.ini_options]` in pyproject.toml
- **Files modified:** pyproject.toml
- **Verification:** Warning absent in re-run output
- **Committed in:** Part of 7c9c652 (included pyproject.toml in Task 2 scope)

---

**Total deviations:** 2 auto-fixed (1 blocking environment install, 1 missing critical config)
**Impact on plan:** Both fixes necessary for correct test execution in CI. No scope creep.

## Issues Encountered

None beyond the auto-fixed deviations above.

## Next Phase Readiness

- E2E test suite ready for CI integration (06-02 GitHub Actions workflow)
- All 4 core execution paths verified: sequential, parallel, conditional, LLM-mocked
- No real API keys required — safe for open-source CI environments

---
*Phase: 06-integration-tests-release*
*Completed: 2026-03-15*
