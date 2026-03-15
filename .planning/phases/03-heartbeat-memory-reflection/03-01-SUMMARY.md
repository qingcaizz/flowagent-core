---
phase: 03-heartbeat-memory-reflection
plan: "03-01"
subsystem: engine
tags: [asyncio, timeout, heartbeat, monitoring, pydantic]

requires:
  - phase: 02-builtin-agents-conditions
    provides: DAGEngine with layered parallel execution and condition gate

provides:
  - asyncio.wait_for timeout wrapping every agent.run() call
  - on_timeout strategies: abort (fail-fast) / skip (propagate) / continue (uninterrupted)
  - HeartbeatMonitor in-memory node status registry with get_status() two-level API
  - WorkflowSchema extended with default_timeout / on_timeout / reflect fields
  - TraceWriter.write_heartbeat_timeout() appending type=heartbeat_timeout to run.jsonl
  - timed_out count in run() return value and write_summary()

affects:
  - 03-02-memory
  - 03-03-reflection
  - future-observability

tech-stack:
  added: []
  patterns:
    - asyncio.wait_for wraps agent coroutine; TimeoutError caught and returned as AgentResult(status=timeout)
    - push-based monitor: engine calls on_start/on_complete; no background polling
    - timeout resolved per-step: step.config['timeout'] or workflow.default_timeout
    - all registry/agent-init code inside try block to ensure exceptions return (step_id, exc, elapsed)

key-files:
  created:
    - flowagent/core/heartbeat.py
  modified:
    - flowagent/core/schema.py
    - flowagent/observe/trace.py
    - flowagent/core/engine.py

key-decisions:
  - "asyncio.wait_for timeout_secs initialized before async with sem block, ensuring availability in TimeoutError handler"
  - "registry.get() and agent instantiation moved inside try block — any init failure returns (step_id, exc, elapsed) not a bare exception object"
  - "HeartbeatMonitor is push-based (no polling coroutine); DAGEngine owns lifecycle via on_start/on_complete calls"
  - "on_timeout=continue counts timed_out steps in succeeded to avoid breaking fail-fast logic for non-critical timeouts"
  - "write_summary gains timed_out param with default=0, preserving backward compatibility for existing callers"

patterns-established:
  - "Timeout pattern: asyncio.wait_for(coro, timeout) with explicit TimeoutError handler returning typed AgentResult"
  - "Monitor push pattern: on_start before sem acquire, on_complete in all exception branches"

requirements-completed:
  - BEAT-01
  - BEAT-02
  - BEAT-03

duration: 5min
completed: 2026-03-15
---

# Phase 03 Plan 01: Heartbeat Timeout Integration Summary

**asyncio.wait_for per-step timeout with three on_timeout policies (abort/skip/continue) and push-based HeartbeatMonitor in-memory status registry**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-03-15T06:38:11Z
- **Completed:** 2026-03-15T06:42:49Z
- **Tasks:** 2
- **Files modified:** 4 (schema.py, heartbeat.py new, trace.py, engine.py)

## Accomplishments

- WorkflowSchema gained `default_timeout=30.0`, `on_timeout="continue"`, `reflect=False` with full Pydantic Literal validation; old YAML files need no changes
- HeartbeatMonitor provides asyncio.Lock-protected node status registry; `get_status()` returns two-level `{run_id, completed, failed, running, timed_out, nodes}` structure
- DAGEngine wraps every `agent.run()` with `asyncio.wait_for`; timeout results in `AgentResult(status="timeout")` routed through on_timeout policy branches
- TIMEOUT events logged to stderr via Rich and appended to run.jsonl as `type="heartbeat_timeout"` records
- `run()` return dict and `write_summary()` both include `timed_out` count

## Task Commits

Each task was committed atomically:

1. **Task 1: Schema 扩展 + HeartbeatMonitor** - `bcbfa1e` (feat)
2. **Task 2: TraceWriter 扩展 + Engine 超时集成** - `556c352` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `flowagent/core/heartbeat.py` - NodeStatus dataclass + HeartbeatMonitor with asyncio.Lock; get_status() two-level API
- `flowagent/core/schema.py` - Added default_timeout / on_timeout / reflect fields with Literal validation
- `flowagent/observe/trace.py` - Added write_heartbeat_timeout() method; write_summary() gains timed_out param
- `flowagent/core/engine.py` - asyncio.wait_for integration, on_timeout policy routing, HeartbeatMonitor lifecycle hooks, sys import

## Decisions Made

- `timeout_secs` initialized before `async with sem:` block so the variable is in scope inside the `asyncio.TimeoutError` handler
- `registry.get()` and agent instantiation moved inside the try block — previously they sat between sem acquire and the try, meaning init failures were returned as bare exception objects rather than `(step_id, exc, elapsed)` tuples
- HeartbeatMonitor is push-based (no background polling coroutine); engine owns the lifecycle
- `on_timeout=continue` counts timed-out steps as `succeeded` to avoid triggering `layer_has_failure` for non-critical timeouts

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] registry.get() and agent init outside try block**
- **Found during:** Task 2 (engine.py integration)
- **Issue:** Original `_run_one` structure placed `registry.get()`, `agent_cls()`, and `AgentContext(...)` between `async with sem:` and the `try:` block. Any exception there was caught by `asyncio.gather(return_exceptions=True)` as a bare exception object, causing `TypeError: cannot unpack non-iterable KeyError object` when `run()` iterated `results`
- **Fix:** Moved `t0 = time.perf_counter()` and the entire setup+execution into one `try` block; initialized `timeout_secs` before `async with sem:` for handler scope
- **Files modified:** flowagent/core/engine.py
- **Verification:** `python examples/hello_world/run.py` returns `failed=0, succeeded=3`
- **Committed in:** `556c352` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - Bug)
**Impact on plan:** Fix was required for correctness — without it, any agent registration error would crash the run loop rather than being handled as a failed step. No scope creep.

## Issues Encountered

The hello_world backward-compat test in the plan used a bare `python -c` one-liner that didn't load agents.py, so `echo` agent was unregistered. The correct invocation is `python examples/hello_world/run.py`. The actual backward-compat property (old YAML without new fields runs without modification) was verified via `run.py`.

## Next Phase Readiness

- Timeout infrastructure complete; 03-02 (memory) can reference `HeartbeatMonitor.get_status()` for node metadata
- `reflect=False` field reserved in WorkflowSchema; 03-03 (reflection) can activate it without schema changes
- No blockers

---
*Phase: 03-heartbeat-memory-reflection*
*Completed: 2026-03-15*

## Self-Check: PASSED

- flowagent/core/heartbeat.py: FOUND
- flowagent/core/schema.py: FOUND
- flowagent/observe/trace.py: FOUND
- flowagent/core/engine.py: FOUND
- .planning/phases/03-heartbeat-memory-reflection/03-01-SUMMARY.md: FOUND
- commit bcbfa1e: FOUND
- commit 556c352: FOUND
