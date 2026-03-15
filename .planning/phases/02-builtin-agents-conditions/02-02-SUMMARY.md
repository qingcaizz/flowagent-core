---
phase: 02-builtin-agents-conditions
plan: "02"
subsystem: agents
tags: [llm, openai, jinja2, security, async, sandboxed-template]

requires:
  - phase: 01-skeleton-engine-core
    provides: BaseAgent, AgentContext, AgentResult, AgentRegistry, register_agent decorator

provides:
  - LLMAgent class registered as "llm" — AsyncOpenAI + Jinja2 SandboxedEnvironment
  - flowagent.core.security module with clean_llm_output and try_parse_json
  - SEC-03 LLM output cleaning pipeline (think tags + markdown fence stripping)
  - Inline prompt and prompt_file (.j2) dual-mode template rendering

affects:
  - 02-03 (EchoAgent/HttpAgent will follow same agent pattern)
  - 02-04 (security.py will be extended with is_safe_expr / safe_eval)
  - 02-05 (integration tests will use LLMAgent)

tech-stack:
  added:
    - openai (AsyncOpenAI client with built-in retry)
    - jinja2 (SandboxedEnvironment for SSTI-safe rendering)
  patterns:
    - AsyncOpenAI client created inside run() — avoids event loop binding across reuse
    - SandboxedEnvironment over default Environment — enforced for all LLM prompts
    - (result, error) tuple from try_parse_json — never raises, always safe to consume

key-files:
  created:
    - flowagent/agents/llm.py
    - flowagent/core/security.py
  modified: []

key-decisions:
  - "AsyncOpenAI client instantiated inside run() not __init__ — prevents event loop binding issues on multi-loop reuse"
  - "SandboxedEnvironment mandatory for prompt rendering — blocks SSTI from untrusted workflow configs"
  - "try_parse_json returns (result, error) tuple never raises — safe consumption pattern for LLM outputs"
  - "security.py docstring pre-documents SEC-01/02 (is_safe_expr, safe_eval) as future additions in 02-04"

patterns-established:
  - "Agent async client creation: create inside run() not module-level or __init__"
  - "LLM output pipeline: raw -> clean_llm_output -> try_parse_json -> dict or {output: str}"
  - "Prompt config: prompt XOR prompt_file — raise ValueError if neither provided"

requirements-completed: [AGNT-02, AGNT-03, SEC-01, SEC-03]

duration: 2min
completed: 2026-03-15
---

# Phase 02 Plan 02: LLMAgent + Security Cleaning Pipeline Summary

**AsyncOpenAI-backed LLMAgent with Jinja2 SandboxedEnvironment prompt rendering and SEC-03 think-tag/markdown-fence cleaning pipeline**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-15T04:47:53Z
- **Completed:** 2026-03-15T04:49:34Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `flowagent/core/security.py` with `clean_llm_output` (think tags + markdown fences) and `try_parse_json` (resilient JSON parse with error capture)
- `flowagent/agents/llm.py` with `LLMAgent` registered as "llm", using Jinja2 `SandboxedEnvironment` for SSTI protection
- Dual prompt mode: inline `prompt` string or external `prompt_file` (.j2), mutually exclusive with clear ValueError
- AsyncOpenAI client created inside `run()` avoiding event loop binding across reuse (documented Pitfall 6 from RESEARCH.md)

## Task Commits

Each task was committed atomically:

1. **Task 1: security.py LLM 输出清洗管线** - `422f4d7` (feat)
2. **Task 2: LLMAgent 完整实现** - `b10ca00` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `flowagent/core/security.py` - SEC-03 clean_llm_output + try_parse_json; docstring pre-documents SEC-01/02 for 02-04
- `flowagent/agents/llm.py` - LLMAgent @register_agent("llm"), SandboxedEnvironment, AsyncOpenAI, output cleaning pipeline

## Decisions Made

- AsyncOpenAI client instantiated inside `run()` not at class/module level — prevents event loop binding issues when agent class is reused across different async loops
- `SandboxedEnvironment` (not default `Environment`) is mandatory for prompt rendering — blocks SSTI from potentially untrusted workflow YAML configs
- `try_parse_json` follows (result, error) tuple pattern — never raises, always safe to consume regardless of LLM output format
- `security.py` module docstring pre-documents the SEC-01/02 functions (`is_safe_expr`, `safe_eval`) that will be added in plan 02-04 — maintains coherent module story

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

LLMAgent requires an OpenAI-compatible API key at runtime. Configure via:
- `OPENAI_API_KEY` environment variable (standard OpenAI)
- `cfg["api_key"]` in workflow step config (per-step override)
- `cfg["base_url"]` for Zhipu/DeepSeek endpoints

No additional setup needed to import or register the agent.

## Next Phase Readiness

- `flowagent.core.security` ready for 02-04 to append `is_safe_expr` + `safe_eval`
- `LLMAgent` ready for 02-05 integration tests (end-to-end with real API key)
- Registry pattern established — EchoAgent/HttpAgent (02-03) follow the same `@register_agent` pattern

---
*Phase: 02-builtin-agents-conditions*
*Completed: 2026-03-15*

## Self-Check: PASSED

- FOUND: flowagent/core/security.py
- FOUND: flowagent/agents/llm.py
- FOUND: .planning/phases/02-builtin-agents-conditions/02-02-SUMMARY.md
- FOUND commit: 422f4d7 (security.py)
- FOUND commit: b10ca00 (llm.py)
