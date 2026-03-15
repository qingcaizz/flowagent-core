---
phase: 02-builtin-agents-conditions
plan: "04"
subsystem: security
tags: [ast, security, condition-evaluation, whitelist, expression-safety]

# Dependency graph
requires:
  - phase: 02-builtin-agents-conditions
    provides: "security.py with clean_llm_output and try_parse_json (02-02)"
  - phase: 02-builtin-agents-conditions
    provides: "DAGEngine with _evaluate_condition placeholder (02-01)"
provides:
  - "is_safe_expr() — AST whitelist validator for expression strings"
  - "safe_eval() — restricted expression evaluator with empty __builtins__"
  - "evaluate_condition() — engine-level condition evaluation interface"
  - "engine._evaluate_condition() wired to real implementation (no longer NotImplementedError)"
affects: [02-05, RuleAgent, condition-based routing, workflow branching]

# Tech tracking
tech-stack:
  added: [ast (stdlib)]
  patterns:
    - "AST whitelist validation: frozenset of allowed node types, explicit dunder block"
    - "Empty __builtins__: eval(compiled, {'__builtins__': {}}, context) isolates execution"
    - "Thin wrapper: condition.py wraps safe_eval, engine delegates to condition.py"

key-files:
  created:
    - flowagent/core/condition.py
  modified:
    - flowagent/core/security.py
    - flowagent/core/engine.py

key-decisions:
  - "_SAFE_AST_NODES frozenset includes ast.List and ast.Tuple to allow 'x in [a, b]' patterns"
  - "ast.Call not in whitelist blocks __import__() and all function invocations"
  - "Dunder attribute check (node.attr.startswith('_')) blocks __class__.__bases__ SSTI chain"
  - "evaluate_condition propagates ValueError/AttributeError as fail-fast signals — no try/except"
  - "condition.py is a thin wrapper (no logic) so RuleAgent can reuse safe_eval directly"

patterns-established:
  - "Whitelist pattern: define frozenset of allowed types, reject anything not in it"
  - "Fail-fast pattern: condition errors are not swallowed, they propagate to engine layer"
  - "Isolation pattern: eval with empty __builtins__ prevents any builtin function access"

requirements-completed: [CORE-03, SEC-02]

# Metrics
duration: 5min
completed: 2026-03-15
---

# Phase 2 Plan 04: AST Whitelist Condition Evaluator Summary

**AST-whitelist expression evaluator (SEC-02) added to security.py with empty-builtins eval isolation, plus engine-wired condition.py for safe workflow branch routing.**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-03-15T00:00:00Z
- **Completed:** 2026-03-15T00:05:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Added `_SAFE_AST_NODES` frozenset + `is_safe_expr()` validator that blocks Call nodes, dunder attributes, and syntax errors
- Added `safe_eval()` with `{"__builtins__": {}}` isolation, blocking all built-in functions at eval time
- Created `condition.py` providing `evaluate_condition(expr, state)` engine-level interface
- Replaced `NotImplementedError` placeholder in `engine._evaluate_condition` with real delegation to `evaluate_condition()`

## Task Commits

Each task was committed atomically:

1. **Task 1: security.py 追加 AST 白名单评估器** - `4b56598` (feat)
2. **Task 2: condition.py 引擎级条件评估封装** - `372f9c6` (feat)

**Plan metadata:** (docs commit to follow)

## Files Created/Modified

- `flowagent/core/security.py` - Added `_SAFE_AST_NODES`, `is_safe_expr()`, `safe_eval()` (SEC-02 implementation)
- `flowagent/core/condition.py` - New: `evaluate_condition(expr, state)` thin wrapper for engine use
- `flowagent/core/engine.py` - Replaced `_evaluate_condition` NotImplementedError with `evaluate_condition()` delegation

## Decisions Made

- `ast.List` and `ast.Tuple` included in whitelist because `in ['a', 'b']` is a common and safe pattern
- `ast.Call` excluded from whitelist (not listed) — this is the primary attack vector blocker
- Dunder check via `node.attr.startswith("_")` is explicit and catches `__class__`, `__bases__`, `__globals__`
- `evaluate_condition` intentionally does not catch exceptions — fail-fast is a locked design decision from 01-04

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Condition evaluation is fully operational and wired into DAGEngine
- `evaluate_condition` is importable by RuleAgent (02-05) for reuse
- Engine can now route conditional edges: `True` → execute, `False` → SKIPPED
- Ready to proceed to 02-05 (RuleAgent implementation)

---
*Phase: 02-builtin-agents-conditions*
*Completed: 2026-03-15*

## Self-Check: PASSED

- FOUND: flowagent/core/security.py
- FOUND: flowagent/core/condition.py
- FOUND: .planning/phases/02-builtin-agents-conditions/02-04-SUMMARY.md
- FOUND commit: 4b56598 (Task 1)
- FOUND commit: 372f9c6 (Task 2)
