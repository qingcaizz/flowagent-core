---
phase: 01-skeleton-engine-core
plan: "01"
subsystem: core
tags: [pydantic, pyyaml, abc, dataclass, workflow-schema, type-system]

# Dependency graph
requires: []
provides:
  - "WorkflowSchema and StepSchema Pydantic v2 models with extra='forbid' validation"
  - "format_validation_error() for human-readable error messages with location info"
  - "load_workflow() for YAML file parsing and validation"
  - "BaseAgent ABC with abstract async run(ctx) interface"
  - "AgentContext dataclass (step_id, config, state, workflow_dir)"
  - "AgentResult dataclass (output, status, error, raw, metadata)"
  - "pyproject.toml with pydantic/pyyaml/rich/aiofiles deps"
  - "Package structure: flowagent/core, flowagent/agents, flowagent/observe"
affects: [02-skeleton-engine-core, 01-02-PLAN, 01-03-PLAN, 01-04-PLAN]

# Tech tracking
tech-stack:
  added:
    - "pydantic>=2.0 — Pydantic v2 workflow schema validation"
    - "pyyaml>=6.0 — YAML file parsing via yaml.safe_load"
    - "rich>=13.0 — terminal rich text output (used from Plan 03 onwards)"
    - "aiofiles>=23.0 — async file I/O for trace writing (used from Plan 04)"
    - "setuptools — package build backend via pyproject.toml"
  patterns:
    - "Pydantic v2 ConfigDict(extra='forbid') prevents silent typos in YAML field names"
    - "model_validator(mode='after') for cross-field validation (unique ids, valid depends_on refs)"
    - "TYPE_CHECKING guard for forward references to avoid circular imports"
    - "dataclass for value objects (AgentContext, AgentResult) — lightweight, no validation overhead"
    - "ABC + abstractmethod for interface enforcement at class instantiation time"

key-files:
  created:
    - "pyproject.toml — project metadata, deps, build config"
    - "flowagent/__init__.py — package root with __version__"
    - "flowagent/core/__init__.py — core package exports"
    - "flowagent/core/schema.py — WorkflowSchema, StepSchema, load_workflow, format_validation_error"
    - "flowagent/agents/__init__.py — agents package exports"
    - "flowagent/agents/base.py — BaseAgent, AgentContext, AgentResult"
    - "flowagent/observe/__init__.py — observe package placeholder"
  modified: []

key-decisions:
  - "extra='forbid' on all Pydantic models: prevents YAML typos being silently ignored"
  - "Two separate model_validators: one for unique ids, one for depends_on refs — clearer error attribution"
  - "schema_version field pre-reserved on WorkflowSchema for future migration tooling"
  - "TYPE_CHECKING guard for SharedState forward ref: avoids circular import between agents and core"
  - "AgentResult.raw=None in Phase 1: pre-allocated for LLM raw response in Phase 2 (backward-compatible)"
  - "setuptools.build_meta build backend: required for editable install with pyproject.toml"

patterns-established:
  - "Pydantic v2 API only: @model_validator(mode='after'), ConfigDict — no v1 @validator/@root_validator"
  - "load_workflow raises ValueError (not ValidationError directly) to expose user-friendly message"
  - "Single ctx argument pattern for BaseAgent.run() — extensible without signature changes"

requirements-completed: [CORE-01, CORE-05, AGNT-01]

# Metrics
duration: 2min
completed: 2026-03-15
---

# Phase 1 Plan 01: Project Skeleton and Type System Summary

**Pydantic v2 WorkflowSchema with cross-field validators and BaseAgent ABC establishing the complete type foundation for all subsequent FlowAgent modules**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-15T02:35:03Z
- **Completed:** 2026-03-15T02:37:06Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Pydantic v2 WorkflowSchema and StepSchema with `extra='forbid'`, unique-id validator, and depends_on reference validator — all illegal workflow configs are caught with location-aware error messages
- BaseAgent ABC enforcing `async run(ctx: AgentContext) -> AgentResult` interface at class instantiation time
- AgentContext and AgentResult dataclasses providing the complete inter-agent data contract
- pyproject.toml establishing the dependency baseline (pydantic, pyyaml, rich, aiofiles)

## Task Commits

Each task was committed atomically:

1. **Task 1: 项目骨架 + Pydantic v2 Schema 定义** - `f2c1c71` (feat)
2. **Task 2: BaseAgent 抽象类 + AgentContext + AgentResult** - `401d826` (feat)

## Files Created/Modified

- `pyproject.toml` — project metadata, build system config, dependency declarations
- `flowagent/__init__.py` — package root with `__version__ = "0.1.0"`
- `flowagent/core/__init__.py` — re-exports WorkflowSchema, StepSchema, load_workflow, format_validation_error
- `flowagent/core/schema.py` — complete workflow schema: StepSchema, WorkflowSchema (with validators), format_validation_error, load_workflow
- `flowagent/agents/__init__.py` — re-exports BaseAgent, AgentContext, AgentResult
- `flowagent/agents/base.py` — BaseAgent ABC, AgentContext dataclass, AgentResult dataclass
- `flowagent/observe/__init__.py` — package placeholder for Phase 1 Plan 04

## Decisions Made

- Used `extra='forbid'` on both StepSchema and WorkflowSchema — prevents YAML typos (e.g. `depens_on`) from being silently ignored, consistent with CONTEXT.md "清晰错误信息" requirement
- Split validation into two separate `@model_validator` methods (unique ids / depends_on refs) — each raises a distinct error message with clear attribution
- Pre-reserved `schema_version` field on WorkflowSchema with default `"1"` — satisfies STATE.md blocker noting "schema_version 字段需在 Phase 1 schema.py 中预留迁移器接口"
- Used `TYPE_CHECKING` guard for `SharedState` forward reference in `base.py` — cleanly avoids the circular import between agents and core packages
- `load_workflow` raises `ValueError` wrapping the formatted message rather than propagating `ValidationError` directly — callers get the human-readable string without needing to import Pydantic

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Fixed setuptools build-backend identifier**
- **Found during:** Task 1 (pip install -e .)
- **Issue:** `pyproject.toml` used `setuptools.backends.legacy:build` which does not exist in the installed setuptools version, causing `BackendUnavailable` error
- **Fix:** Changed to the correct `setuptools.build_meta` backend identifier
- **Files modified:** `pyproject.toml`
- **Verification:** `pip install -e .` succeeded without error
- **Committed in:** `f2c1c71` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Single build-backend fix required for installation to succeed. No scope creep.

## Issues Encountered

- setuptools build backend name differed between setuptools versions — `setuptools.backends.legacy:build` is not a valid entry point; correct value is `setuptools.build_meta`.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `WorkflowSchema` and `BaseAgent` are ready for import by Plan 02 (SharedState) and Plan 03 (AgentRegistry + Engine)
- `flowagent` package installs cleanly via `pip install -e .`
- All CORE-01, CORE-05, AGNT-01 requirements satisfied

---
*Phase: 01-skeleton-engine-core*
*Completed: 2026-03-15*
