---
phase: 03-heartbeat-memory-reflection
plan: "03-03"
subsystem: agents
tags: [reflector, llm, capabilities, post-hook, aiofiles, openai]

# Dependency graph
requires:
  - phase: 03-01
    provides: HeartbeatMonitor + asyncio timeout infrastructure in engine.py
  - phase: 03-02
    provides: CapabilitiesManager atomic update_section() + FileMemoryStore

provides:
  - ReflectorAgent registered as "reflector" — reads run.jsonl, calls LLM, updates capabilities.md
  - DAGEngine._run_reflector() post-execution hook called when workflow.reflect=True
  - WorkflowSchema.reflect_config field for ReflectorAgent LLM configuration
  - Best-effort reflection: failures never affect main workflow return value

affects:
  - 03-04 (end-to-end integration / demo)
  - Any phase using DAGEngine with reflect: true workflows

# Tech tracking
tech-stack:
  added: [aiofiles (async JSONL reading)]
  patterns:
    - Post-execution hook via private _run_reflector() called after write_summary
    - Local import inside _run_reflector() to avoid circular dependency at module level
    - Best-effort semantics: all exceptions caught, non-fatal
    - === Section === delimiter pattern for structured LLM output parsing

key-files:
  created:
    - flowagent/agents/reflector.py
  modified:
    - flowagent/core/engine.py
    - flowagent/core/schema.py

key-decisions:
  - "ReflectorAgent not in workflow DAG — engine post-hook only (reflect: true), no user declaration needed"
  - "Local import of registry inside _run_reflector avoids circular dependency at module load"
  - "_run_reflector catches all exceptions (best-effort): reflection failure never propagates to main workflow"
  - "reflect_config injected by engine merging workflow.reflect_config + run_jsonl/workflow_dir keys"
  - "LLM output parsed via re.split on === Section === pattern — sections dict keyed by section_name"

patterns-established:
  - "Post-hook pattern: engine calls await self._run_hook(workflow, run_dir, workflow_dir) after write_summary"
  - "Best-effort agent pattern: try/except around agent.run(), only print warning on failure"

requirements-completed: [AGNT-06]

# Metrics
duration: 3min
completed: 2026-03-15
---

# Phase 3 Plan 03: ReflectorAgent + DAGEngine Post-Execution Hook Summary

**ReflectorAgent reads run.jsonl execution trace, calls AsyncOpenAI LLM with === Section === format, and atomically updates .flowagent/capabilities.md as a best-effort DAGEngine post-hook**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-03-15T14:45:29Z
- **Completed:** 2026-03-15T14:48:10Z
- **Tasks:** 2 completed
- **Files modified:** 3 (1 created, 2 modified)

## Accomplishments

- ReflectorAgent implemented and registered as "reflector" — reads run.jsonl, builds execution summary, calls LLM, parses structured output, writes capabilities.md sections
- DAGEngine._run_reflector() private hook added — invoked in run() after write_summary when workflow.reflect=True
- WorkflowSchema.reflect_config field added (default empty dict) — backward-compatible LLM configuration passthrough
- Reflection is strictly best-effort: every failure path returns AgentResult(status="failed") or catches exceptions with console warning, never breaks main workflow

## Task Commits

Each task was committed atomically:

1. **Task 1: ReflectorAgent — post-execution hook Agent implementation** - `20a4265` (feat)
2. **Task 2: DAGEngine post-execution hook integration** - `80da1e8` (feat)

## Files Created/Modified

- `flowagent/agents/reflector.py` — ReflectorAgent: aiofiles run.jsonl reading, LLM call, _parse_sections() regex, CapabilitiesManager.update_section() per section
- `flowagent/core/engine.py` — Added _run_reflector() method + run() step 7 hook call
- `flowagent/core/schema.py` — Added reflect_config: dict[str, Any] = Field(default_factory=dict) to WorkflowSchema

## Decisions Made

- ReflectorAgent is not for workflow YAML steps — enforced by module-level docstring; engine-only invocation
- Local import pattern inside _run_reflector prevents circular imports (registry imported at runtime, not module load)
- reflect_config is merged with injected keys (run_jsonl, workflow_dir) so user only specifies model/api_key/base_url
- LLM section parsing uses re.split(r"===\\s*(.+?)\\s*===") — robust to extra whitespace around section names

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

- hello_world smoke test initially failed because echo agent wasn't pre-registered (requires loading examples/hello_world/agents.py first) — this is pre-existing behavior unrelated to this plan's changes; verified correct behavior by loading agents.py before running the workflow.

## User Setup Required

None — no external service configuration required. ReflectorAgent only runs when workflow sets `reflect: true` with a valid `reflect_config.model`.

## Next Phase Readiness

- ReflectorAgent + hook fully implemented; ready for end-to-end integration test in 03-04
- To enable reflection: set `reflect: true` and `reflect_config: {model: ..., base_url: ..., api_key: ...}` in workflow.yaml

---
*Phase: 03-heartbeat-memory-reflection*
*Completed: 2026-03-15*
