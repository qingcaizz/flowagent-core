---
phase: 02-builtin-agents-conditions
plan: "01"
subsystem: engine
tags: [asyncio, dag, parallel, pydantic, openai, jinja2, semaphore]

# Dependency graph
requires:
  - phase: 01-skeleton-engine-core
    provides: DAGEngine (sequential), kahn_sort, StepSchema, WorkflowSchema, SharedState, TraceWriter
provides:
  - get_dag_layers(steps) -> list[list[str]] — concurrent-layer topological sort
  - DAGEngine.run() with asyncio.gather per layer (wait-all) + asyncio.Semaphore
  - StepSchema.condition field (reserved for 02-04 ConditionEvaluator)
  - WorkflowSchema.max_concurrency field (engine-level concurrency cap)
  - openai>=1.50 and jinja2>=3.1 in pyproject.toml dependencies
affects:
  - 02-02-LLMAgent (uses DAGEngine parallel execution + openai dependency)
  - 02-03-RuleNotifyAgent (uses DAGEngine parallel execution)
  - 02-04-ConditionEvaluator (implements _evaluate_condition placeholder)

# Tech tracking
tech-stack:
  added: [openai>=1.50, jinja2>=3.1]
  patterns:
    - "Kahn BFS grouped by depth for concurrent layer extraction"
    - "asyncio.gather(return_exceptions=True) for wait-all layer execution"
    - "asyncio.Semaphore per run() call to prevent cross-run state leakage"
    - "Pending output writes collected after gather to avoid race conditions"

key-files:
  created: []
  modified:
    - flowagent/core/engine.py
    - flowagent/core/schema.py
    - flowagent/core/__init__.py
    - pyproject.toml

key-decisions:
  - "get_dag_layers returns list[list[str]] grouped by topological depth; kahn_sort retained for backward compat"
  - "asyncio.gather(return_exceptions=True) enforces wait-all: full layer completes before failure check"
  - "Semaphore created per run() call, not shared across runs (avoids cross-run state leakage)"
  - "Pending state.set() writes collected post-gather, written sequentially after gather (no concurrent SharedState write race)"
  - "_evaluate_condition raises NotImplementedError as placeholder; 02-04 will replace with AST evaluator"
  - "condition and max_concurrency declared at model level (not in config dict) to satisfy extra=forbid schema"

patterns-established:
  - "Layer-failed propagation: once any layer has a failure, all subsequent layers skip entirely"
  - "Dep-failed propagation within layer: node skips if any depends_on member is in skipped_nodes"
  - "_collect_input_data as static method isolates state reading from execution"

requirements-completed: [CORE-02]

# Metrics
duration: 8min
completed: 2026-03-15
---

# Phase 2 Plan 01: DAGEngine Layered Parallel Execution Summary

**DAGEngine refactored from sequential to asyncio.gather-per-layer parallel execution with Semaphore concurrency control, plus schema extensions (condition, max_concurrency) and openai/jinja2 dependency declarations.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-15T12:48:00Z
- **Completed:** 2026-03-15T12:56:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- `get_dag_layers()` groups Kahn BFS output into concurrent layers (`[["a","b"],["c"]]` for a diamond DAG)
- `DAGEngine.run()` executes each layer via `asyncio.gather(*tasks, return_exceptions=True)` with wait-all semantics
- `asyncio.Semaphore(workflow.max_concurrency)` limits global concurrency per run (default 10)
- `StepSchema.condition` and `WorkflowSchema.max_concurrency` fields added to schema (extra=forbid safe)
- `kahn_sort` retained unchanged for backward compatibility — hello_world example unaffected
- `openai>=1.50` and `jinja2>=3.1` added to pyproject.toml dependencies
- `_evaluate_condition` placeholder raises `NotImplementedError` (interface reserved for 02-04)

## Task Commits

Each task was committed atomically:

1. **Task 1: Schema 扩展 + pyproject.toml 依赖更新** - `469c8ab` (feat)
2. **Task 2: DAGEngine 分层并行执行重构** - `232f73b` (feat)

**Plan metadata:** (docs commit — created after this summary)

## Files Created/Modified

- `flowagent/core/schema.py` — Added `StepSchema.condition: str | None` and `WorkflowSchema.max_concurrency: int = 10`
- `flowagent/core/engine.py` — Added `get_dag_layers`, `_evaluate_condition` placeholder, refactored `DAGEngine.run()` to layered parallel; added `_run_layer` and `_collect_input_data` helper methods
- `flowagent/core/__init__.py` — Added `get_dag_layers` to exports and `__all__`
- `pyproject.toml` — Added `openai>=1.50` and `jinja2>=3.1` to dependencies

## Decisions Made

- **wait-all semantics locked**: `return_exceptions=True` ensures the full layer completes before any failure propagates — consistent with Phase 1 fail-fast decision but now at layer granularity
- **Semaphore per-run**: Creating `asyncio.Semaphore` inside each `run()` call avoids the Pitfall of stale state if `run()` is called multiple times on the same engine instance
- **Post-gather state writes**: Successful outputs from a layer are written to `SharedState` sequentially after `asyncio.gather` completes, preventing concurrent writes to the shared dict
- **condition at top-level StepSchema**: Placed as a named field (not inside `config`) so schema validation can enforce it explicitly under `extra="forbid"`
- **max_concurrency at WorkflowSchema level**: Engine-level setting, not per-step, aligns with its role as an infrastructure cap rather than step configuration

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- DAGEngine parallel execution foundation is ready for 02-02 (LLMAgent) and 02-03 (RuleAgent/NotifyAgent)
- `openai` and `jinja2` packages installed and importable
- `_evaluate_condition` interface defined, 02-04 ConditionEvaluator can implement it by replacing the `NotImplementedError` body
- All 5 verification criteria passed (hello_world, get_dag_layers, max_concurrency, condition, openai+jinja2)

---
*Phase: 02-builtin-agents-conditions*
*Completed: 2026-03-15*
