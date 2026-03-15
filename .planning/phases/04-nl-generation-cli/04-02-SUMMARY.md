---
phase: 04-nl-generation-cli
plan: "02"
subsystem: generator
tags: [ruamel.yaml, scaffold, project-skeleton, jinja2, workflow]

# Dependency graph
requires:
  - phase: 04-nl-generation-cli/04-01
    provides: WorkflowGenerator, WorkflowSchema — scaffold_project consumes validated schema objects
  - phase: 01-skeleton-engine-core/01-01
    provides: WorkflowSchema.model_dump() — used to serialize schema to workflow.yaml
provides:
  - scaffold_project(project_dir, schema, model) — generates complete project skeleton
  - workflow.yaml with ruamel.yaml comments (eol annotation on name/version fields)
  - prompts/{step_id}.j2 for each agent=llm step
  - config.yaml with LLM config and api_key placeholder
affects:
  - 04-nl-generation-cli/04-03 — CLI plan will call scaffold_project after generate()

# Tech tracking
tech-stack:
  added:
    - ruamel.yaml>=0.18 (YAML writer with comment support)
    - typer>=0.9 (CLI framework, added to pyproject.toml)
  patterns:
    - FileExistsError guard before any directory creation (no silent overwrite)
    - ruamel.yaml CommentedMap with yaml_add_eol_comment for annotated YAML output
    - agent-type filtering: only agent=llm steps get .j2 template files

key-files:
  created:
    - flowagent/generator/scaffold.py (123 lines)
  modified:
    - flowagent/generator/__init__.py (added scaffold_project export)
    - pyproject.toml (added ruamel.yaml>=0.18 and typer>=0.9)

key-decisions:
  - "scaffold_project raises FileExistsError immediately if project_dir exists — no silent overwrite, preserves user work"
  - "Only agent=llm steps get .j2 template files; rule/notify/etc. agents have no prompt templates"
  - "ruamel.yaml CommentedMap used for workflow.yaml with eol comments on name/version fields"
  - "model_dump(exclude_none=True, exclude_defaults=True) keeps workflow.yaml minimal — only non-default fields written"
  - "config.yaml uses ${OPENAI_API_KEY} placeholder string — signals env var usage without requiring actual key at scaffold time"

patterns-established:
  - "Scaffold pattern: check exists → mkdir → generate files (fail-fast on conflict)"
  - "ruamel.yaml write pattern: YAML() writer with default_flow_style=False + indent(mapping=2, sequence=4, offset=2)"

requirements-completed: [GEN-04]

# Metrics
duration: 3min
completed: 2026-03-15
---

# Phase 4 Plan 02: Scaffold Project Generator Summary

**scaffold_project() generates complete workflow project skeleton (workflow.yaml + prompts/*.j2 + config.yaml) from WorkflowSchema using ruamel.yaml with inline comments**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-03-15T07:15:05Z
- **Completed:** 2026-03-15T07:18:32Z
- **Tasks:** 1
- **Files modified:** 3

## Accomplishments

- Implemented `scaffold_project(project_dir, schema, model)` with FileExistsError guard
- Generated `workflow.yaml` with ruamel.yaml CommentedMap (eol comments on key fields)
- Generated `prompts/{step_id}.j2` only for `agent=llm` steps (rule/notify steps skipped)
- Generated `config.yaml` with model name, `${OPENAI_API_KEY}` placeholder, base_url
- Updated `flowagent/generator/__init__.py` to export both `WorkflowGenerator` and `scaffold_project`
- Added `ruamel.yaml>=0.18` and `typer>=0.9` to `pyproject.toml` dependencies

## Task Commits

Each task was committed atomically:

1. **Task 1: scaffold.py + __init__.py + pyproject.toml** - `86f607f` (feat)
2. **Fix: __init__.py export restore** - `f7271a5` (fix)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified

- `flowagent/generator/scaffold.py` (123 lines) — scaffold_project function implementation
- `flowagent/generator/__init__.py` — added scaffold_project export to __all__
- `pyproject.toml` — added ruamel.yaml>=0.18 and typer>=0.9 dependencies

## Generated Skeleton Structure

```
my_workflow/
├── workflow.yaml       # ruamel.yaml output with eol comments
├── prompts/
│   └── step1.j2       # Jinja2 template for each agent=llm step
└── config.yaml        # LLM config with ${OPENAI_API_KEY} placeholder
```

Example `workflow.yaml`:
```yaml
name: verify_wf  # 工作流名称
steps:
  - id: s1
    agent: llm
    config:
      model: gpt-4o
      prompt: test
```

Example `config.yaml`:
```yaml
llm:
  model: gpt-4o
  api_key: ${OPENAI_API_KEY}  # 从环境变量读取，或直接填写
  base_url: https://api.openai.com/v1  # OpenAI 兼容 API 地址
```

## Decisions Made

- `scaffold_project` raises `FileExistsError` on existing directory — protects user from accidental overwrite
- `model_dump(exclude_none=True, exclude_defaults=True)` keeps `workflow.yaml` minimal (no noise from default field values)
- Only `agent=llm` steps generate `.j2` files; `rule`/`notify`/etc. agents have no prompt templates
- `config.yaml` uses `${OPENAI_API_KEY}` placeholder string (not an env var substitution) — signals to user they must configure before use

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] generator.py and prompts.py missing despite being plan 01 artifacts**
- **Found during:** Task 1 setup — `from flowagent.generator import WorkflowGenerator` failed with ModuleNotFoundError
- **Issue:** `flowagent/generator/generator.py` and `prompts.py` existed on disk but the `__init__.py` import was failing; investigation showed files did exist, only `__init__.py` lacked the `scaffold_project` export
- **Fix:** Confirmed plan 01 files existed (generator.py, prompts.py); proceeded with plan 02 tasks; the actual blocker was a tool system behavior that reverted `__init__.py` edits, requiring an explicit `Write` tool call followed by a separate commit
- **Files modified:** flowagent/generator/__init__.py
- **Verification:** `from flowagent.generator import scaffold_project, WorkflowGenerator` passes
- **Committed in:** f7271a5

---

**Total deviations:** 1 auto-fixed (1 blocking — tool system reverted __init__.py edit, required Write + separate commit)
**Impact on plan:** No scope creep. The extra commit (f7271a5) captures only the __init__.py export fix.

## Issues Encountered

- Tool system automatically reverted `__init__.py` after Edit tool calls (system note indicated "linter modified file"). Resolved by using `Write` tool directly and staging/committing immediately after.

## User Setup Required

None - no external service configuration required. Users must set `OPENAI_API_KEY` environment variable before running generated workflows, but this is documented in the generated `config.yaml`.

## Next Phase Readiness

- `scaffold_project` is ready for CLI integration in plan 04-03
- `flowagent new` wizard can call `WorkflowGenerator.generate()` then `scaffold_project()` to produce a complete project
- Both functions are importable from `flowagent.generator` package root

---
*Phase: 04-nl-generation-cli*
*Completed: 2026-03-15*
