---
phase: 04-nl-generation-cli
plan: "01"
subsystem: generator
tags: [openai, pydantic, yaml, llm, few-shot, error-feedback-retry]

requires:
  - phase: 01-skeleton-engine-core
    provides: WorkflowSchema, format_validation_error, load_workflow
  - phase: 02-builtin-agents-conditions
    provides: clean_llm_output from security.py

provides:
  - flowagent/generator/ package with WorkflowGenerator class
  - build_system_prompt() with injected JSON Schema and few-shot examples
  - error-feedback retry loop (up to 3 attempts)

affects: [04-02-scaffold, 04-03-cli, future-phases-using-generator]

tech-stack:
  added: [openai AsyncOpenAI, yaml.safe_load for LLM output parsing]
  patterns:
    - AsyncOpenAI client created per-call (not in __init__) to avoid event loop binding
    - error-feedback retry: append (assistant, user-error) pairs to conversation
    - few-shot YAML as plain string constants (not f-strings) to avoid double-escaping

key-files:
  created:
    - flowagent/generator/__init__.py
    - flowagent/generator/prompts.py
    - flowagent/generator/generator.py
  modified: []

key-decisions:
  - "AsyncOpenAI client created inside generate() per-call — avoids event loop binding (same pattern as LLMAgent from 02-02)"
  - "few-shot YAML examples as plain string constants (not f-strings) — prevents Jinja2 {{ }} double-escaping issues in Python f-string context"
  - "error-feedback retry appends raw LLM output as assistant message then error as user message — provides full context for LLM self-correction"
  - "clean_llm_output() called before yaml.safe_load() — strips think tags and markdown fences, reusing existing security.py implementation"
  - "format_validation_error() used for ValidationError messages — human-readable Pydantic errors fed back to LLM for targeted correction"

patterns-established:
  - "Generator retry pattern: for attempt in range(MAX_RETRIES) with messages.append feedback loop"
  - "System prompt composition: role + constraints + JSON Schema + few-shot examples"

requirements-completed: [GEN-01, GEN-02, GEN-03]

duration: 2min
completed: 2026-03-15
---

# Phase 04 Plan 01: WorkflowGenerator Summary

**AsyncOpenAI-backed WorkflowGenerator with JSON Schema injection, 2 few-shot examples, and 3-attempt error-feedback retry loop converting natural language to validated WorkflowSchema**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-03-15T07:14:55Z
- **Completed:** 2026-03-15T07:16:32Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Created `flowagent/generator/` package with proper `__init__.py` re-export
- Implemented `build_system_prompt()` injecting WorkflowSchema JSON Schema (via `model_json_schema()`) + 2 few-shot examples; prompt length 6261 chars
- Implemented `WorkflowGenerator.generate()` as async method with error-feedback retry loop (MAX_RETRIES=3), using `clean_llm_output()` + `WorkflowSchema.model_validate()`

## Task Commits

Each task was committed atomically:

1. **Task 1: generator package + prompts.py** - `7f4de55` (feat)
2. **Task 2: generator.py WorkflowGenerator** - `f70ec47` (feat)

## Files Created/Modified

- `flowagent/generator/__init__.py` (3 lines) — package entry, re-exports WorkflowGenerator
- `flowagent/generator/prompts.py` (134 lines) — build_system_prompt() with schema injection and few-shot examples
- `flowagent/generator/generator.py` (123 lines) — WorkflowGenerator class with async generate() and error-feedback retry

## Decisions Made

- **Client per-call:** AsyncOpenAI created inside `generate()`, not `__init__()` — avoids event loop binding issues across test runs (same pattern as LLMAgent from Decision 02-02)
- **Plain string few-shot examples:** Defined as module-level string constants (not f-strings) to avoid the double-escaping problem with Jinja2 `{{ }}` inside Python f-string context
- **Error-feedback retry:** On YAML parse or Pydantic validation failure, append raw LLM response as assistant message and error details as user message — gives LLM full context to self-correct
- **Reuse not reinvent:** `clean_llm_output()` from `security.py` and `format_validation_error()` from `schema.py` are imported directly, no duplication

## build_system_prompt() Structure

```
[Role definition]
[Output constraints: YAML only, no fences, no think tags]
[WorkflowSchema JSON Schema — 6261 chars total including schema and examples]
[Field explanations]
[Example 1: sequential 2-step LLM workflow]
[Example 2: parallel-merge pattern with depends_on]
[Notes on Jinja2 {{ state.step_id.output }} usage]
```

## error-feedback retry Implementation

```
messages = [system_prompt, user_description]
for attempt in range(3):
    raw = LLM(messages)
    cleaned = clean_llm_output(raw)      # strip think tags + fences
    data = yaml.safe_load(cleaned)
    return WorkflowSchema.model_validate(data)  # validated or raises
  except (YAMLError, ValidationError):
    messages += [assistant(raw), user(error_details)]
raise ValueError(f"3 retries exhausted: {last_error}")
```

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `__init__.py` imports `generator.py` at module load time, so Task 1 verification required Task 2 to exist first. Both tasks were implemented before running verification. Not a deviation — normal Python package import chain.

## Next Phase Readiness

- `WorkflowGenerator` is ready for use by `04-02-scaffold` (file writing) and `04-03-cli` (`flowagent new` wizard)
- No external service configuration needed (API key handled via environment variable at runtime)

---
*Phase: 04-nl-generation-cli*
*Completed: 2026-03-15*
