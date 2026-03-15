---
phase: 05-hotreload-viz-examples
plan: 01
subsystem: hotreload
tags: [watchdog, ruamel.yaml, asyncio, threading, hot-reload, file-watcher]

# Dependency graph
requires:
  - phase: 01-skeleton-engine-core
    provides: WorkflowSchema and load_workflow used by HotReloadConfig._reload()
provides:
  - HotReloadConfig: thread-safe config object with MD5 hash dedup and RLock
  - FileWatcher: watchdog Observer lifecycle manager with 200ms debounce
  - _DebouncedHandler: watchdog event handler bridging to asyncio Queue
  - flowagent/hotreload/ package importable as top-level module
affects: [05-02-visualize, 05-03-dev-command, 05-04-anti-scam-example]

# Tech tracking
tech-stack:
  added: [watchdog>=6.0]
  patterns:
    - "HotReloadConfig pattern: thread-safe config object, get_schema() returns latest, reload() dedupes via MD5"
    - "asyncio bridge pattern: loop.call_soon_threadsafe(queue.put_nowait, signal) from watchdog thread"
    - "debounce pattern: threading.Timer cancel+restart on each event, 200ms window"

key-files:
  created:
    - flowagent/hotreload/__init__.py
    - flowagent/hotreload/watcher.py
  modified:
    - pyproject.toml

key-decisions:
  - "HotReloadConfig._reload() raises ValueError on Pydantic validation failure; reload() (public) catches and logs, returns False — separation of internal throw vs external resilience"
  - "RLock (not Lock) used for _schema/_hash — allows same thread to re-acquire without deadlock during recursive reload scenarios"
  - "FileWatcher.stop() uses try/finally for observer.join(timeout=5.0) — ensures join always executes even if stop() raises"
  - "watchdog>=6.0 added to pyproject.toml; already installed locally as 6.0.0"

patterns-established:
  - "Pattern: thread->asyncio bridge via call_soon_threadsafe + asyncio.Queue"
  - "Pattern: double dedup guard (debounce timer + MD5 hash) for Windows multi-event file saves"

requirements-completed: [HOT-01, HOT-02]

# Metrics
duration: 1min
completed: 2026-03-15
---

# Phase 05 Plan 01: Hotreload Watcher Summary

**watchdog-based YAML hot-reload with MD5 dedup, 200ms debounce, and asyncio Queue bridge via loop.call_soon_threadsafe()**

## Performance

- **Duration:** 1 min
- **Started:** 2026-03-15T08:04:22Z
- **Completed:** 2026-03-15T08:05:50Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- HotReloadConfig class: loads WorkflowSchema from YAML, MD5 hash deduplication prevents redundant reloads, RLock ensures thread-safe access
- FileWatcher + _DebouncedHandler: watchdog Observer running in background thread, 200ms debounce timer cancels+restarts on each filesystem event
- asyncio bridge: `loop.call_soon_threadsafe(queue.put_nowait, "reload")` safely pushes reload signals from watchdog thread to asyncio event loop
- pyproject.toml updated with `watchdog>=6.0` formal dependency declaration

## Task Commits

Each task was committed atomically:

1. **Task 1: 创建 hotreload 包及 watcher.py 核心实现** - `60922f8` (feat)
2. **Task 2: 在 pyproject.toml 添加 watchdog 依赖** - `f98f61e` (chore)

**Plan metadata:** (docs commit — see final_commit below)

## Files Created/Modified

- `flowagent/hotreload/__init__.py` - Package entry: exports HotReloadConfig and FileWatcher
- `flowagent/hotreload/watcher.py` - Core implementation: HotReloadConfig, FileWatcher, _DebouncedHandler
- `pyproject.toml` - Added `watchdog>=6.0` to dependencies list

## Decisions Made

- `_reload()` raises ValueError internally; `reload()` public method catches + logs, returns False — separates internal strictness from external resilience
- RLock chosen over Lock to allow same-thread re-entry without deadlock
- `observer.join(timeout=5.0)` in try/finally block ensures cleanup even if stop() raises (prevents OSError on process exit)
- watchdog already installed (6.0.0); pyproject.toml addition is purely a formal declaration for reproducible installs

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

Minor: `watchdog.__version__` attribute does not exist in watchdog 6.0.0. Verification adapted to use `from watchdog.observers import Observer` as functional import check instead. No code changes required.

## User Setup Required

None - no external service configuration required. watchdog is pure Python with no API keys.

## Next Phase Readiness

- `flowagent.hotreload` package is ready for use by 05-02 (visualize), 05-03 (dev command), and 05-04 (anti-scam example)
- HOT-01 (file change monitoring) and HOT-02 (non-interrupting reload) requirements are complete
- FileWatcher requires a running asyncio event loop — dev command (05-03) provides this context

---
*Phase: 05-hotreload-viz-examples*
*Completed: 2026-03-15*

## Self-Check: PASSED

- flowagent/hotreload/__init__.py: FOUND
- flowagent/hotreload/watcher.py: FOUND
- .planning/phases/05-hotreload-viz-examples/05-01-SUMMARY.md: FOUND
- commit 60922f8 (Task 1): FOUND
- commit f98f61e (Task 2): FOUND
