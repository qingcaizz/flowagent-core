---
phase: 01-skeleton-engine-core
plan: "04"
subsystem: core
tags: [dag, kahn, asyncio, rich, engine, observability, fail-fast, e2e]

# Dependency graph
requires:
  - "flowagent/core/schema.py — WorkflowSchema, StepSchema, load_workflow (from 01-01)"
  - "flowagent/core/state.py — SharedState (from 01-02)"
  - "flowagent/core/registry.py — registry, register_agent (from 01-02)"
  - "flowagent/agents/base.py — BaseAgent, AgentContext, AgentResult (from 01-01)"
  - "flowagent/observe/trace.py — TraceWriter, create_run_dir (from 01-03)"
provides:
  - "kahn_sort(): Kahn BFS topological sort returning step id execution order, cycle detection via ValueError"
  - "DAGEngine class: async run() orchestrating schema load → sort → execute → trace → Rich summary"
  - "fail-fast execution: first failed step triggers skip of all remaining downstream steps"
  - "hello_world example: three-step linear workflow (greet → process → summarize) with EchoAgent"
  - "run.py entry point: importlib-based agent loading + asyncio.run(engine.run())"
  - "flowagent/core/__init__.py extended with DAGEngine, kahn_sort exports"
affects:
  - "02-skeleton-engine-core — Phase 2 can add parallel execution, LLM agents atop this engine"
  - "03 onwards — all phases inherit the DAGEngine execution contract"

# Tech tracking
tech-stack:
  added:
    - "rich.console.Console — colour-coded terminal output (OK/FAILED/SKIPPED + run summary)"
  patterns:
    - "Kahn BFS: initialise all nodes to in_degree=0 first to avoid omitting isolated nodes"
    - "fail-fast via failed_flag boolean: set on first failure, subsequent steps write skipped trace"
    - "AgentResult.output → state.set() only when output is not None, dict-coercion for non-dict outputs"
    - "input_data from state.get_raw() truncated to 200 chars: readable trace without oversized payloads"
    - "importlib.util.spec_from_file_location for agent module loading in run.py without sys.path pollution"

key-files:
  created:
    - "flowagent/core/engine.py — kahn_sort + DAGEngine (179 lines)"
    - "examples/hello_world/workflow.yaml — three-step linear workflow"
    - "examples/hello_world/agents.py — EchoAgent with @register_agent('echo')"
    - "examples/hello_world/run.py — standalone entry point for hello_world example"
  modified:
    - "flowagent/core/__init__.py — added DAGEngine, kahn_sort exports"

key-decisions:
  - "fail-fast is user-locked decision: one failed node → break, all remaining marked skipped immediately"
  - "inline Rich console.print_exception(show_locals=False): full traceback without local variable noise"
  - "kahn_sort initialises all nodes to in_degree=0 before accumulating: avoids omitting isolated nodes (no depends_on)"
  - "AgentResult.output wrapped in {'output': value} when not already a dict: keeps state.get_raw() uniformly dict-shaped"
  - "input_data truncated to str[:200]: human-readable trace without multi-KB upstream outputs in each step record"
  - "examples/hello_world/run.py uses importlib not import: consistent with registry.load_module() pattern, no sys.path mutation"

patterns-established:
  - "DAGEngine is the single integration point for schema + state + registry + trace: future engines subclass or wrap it"
  - "Kahn sort returns deterministic order (nodes at same level sorted alphabetically): reproducible test assertions"
  - "Rich console output pattern: [green]OK[/green] / [red]FAILED[/red] / [yellow]SKIPPED[/yellow] + step_id + elapsed"

requirements-completed: [CORE-01, AGNT-01, OBS-01, OBS-02]

# Metrics
duration: 2min
completed: 2026-03-15
---

# Phase 1 Plan 04: DAGEngine and hello_world End-to-End Summary

**Kahn-sorted DAG execution engine with fail-fast, Rich colour output, and TraceWriter integration validated by a three-step hello_world example producing stepN.json + run.jsonl artifacts**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-15T02:43:53Z
- **Completed:** 2026-03-15T02:46:02Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- `kahn_sort()` using Kahn BFS algorithm with correct isolated-node handling and cycle detection — raises `ValueError('workflow.yaml 存在循环依赖: ...')` with the cycle node list
- `DAGEngine.run()` integrating all five Phase 1 modules: load_workflow → kahn_sort → SharedState → registry.get() → agent.run() → state.set() → tracer.write_step() → tracer.write_summary() → Rich summary
- fail-fast execution: first failed step sets `failed_flag`, remaining steps write `status="skipped"` trace records without executing
- `hello_world` example executing three `EchoAgent` steps (greet → process → summarize) in DAG order, producing `step0.json`, `step1.json`, `step2.json`, `run.jsonl` (4 lines: 3 steps + summary), and `summary.json`
- Rich terminal output: colour-coded per-step status lines and a run summary table displaying succeeded/failed/skipped counts and total elapsed time

## Task Commits

Each task was committed atomically:

1. **Task 1: DAGEngine — Kahn 拓扑排序 + 顺序执行 + fail-fast** - `704e84e` (feat)
2. **Task 2: hello_world 示例 — 端到端验证** - `982b20b` (feat)

## Files Created/Modified

- `flowagent/core/engine.py` — `kahn_sort` function and `DAGEngine` class (179 lines)
- `flowagent/core/__init__.py` — extended with `DAGEngine`, `kahn_sort` exports
- `examples/hello_world/workflow.yaml` — three-step linear workflow (greet → process → summarize)
- `examples/hello_world/agents.py` — `EchoAgent` registered via `@register_agent('echo')`, outputs message + upstream state summary
- `examples/hello_world/run.py` — standalone entry point using importlib agent loading and `asyncio.run(engine.run())`

## Decisions Made

- `failed_flag` boolean drives fail-fast: set on first exception, remaining steps write minimal skipped trace without calling `registry.get()` or agent code — cleaner than checking an exception queue
- `AgentResult.output` coerced to `{'output': value}` when not already a dict before `state.set()` — ensures `state.get_raw(step_id)` always returns a uniform dict shape for downstream consumers
- `input_data` built from `state.get_raw()` limited to `str()[:200]` — trace entries stay readable even when upstream agents produce large output dicts
- `kahn_sort` sorts the BFS queue alphabetically at each wave for deterministic ordering when multiple nodes have the same in_degree — enables reproducible test assertions

## Deviations from Plan

None - plan executed exactly as written. Both verification scripts passed on first attempt.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `DAGEngine` is the complete integration point for Phase 1: any Phase 2 feature (parallel execution, LLM agents, conditional branching) can build atop the `DAGEngine.run()` contract
- `EchoAgent` serves as a mock for future agent type development in Phase 2
- `hello_world` example serves as the canonical smoke test: `python examples/hello_world/run.py` must stay green across all future changes
- All Phase 1 success criteria satisfied:
  1. `python examples/hello_world/run.py` succeeds, terminal shows 3 OK lines
  2. `.flowagent/traces/` contains `step0.json`, `step1.json`, `step2.json`, `run.jsonl`
  3. Run summary: 3 succeeded, 0 failed, 0 skipped
  4. Circular dependency raises clear `ValueError`
  5. CORE-01, AGNT-01, OBS-01, OBS-02 requirements all satisfied

---
*Phase: 01-skeleton-engine-core*
*Completed: 2026-03-15*
