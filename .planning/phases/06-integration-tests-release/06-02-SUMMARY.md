---
phase: 06-integration-tests-release
plan: "02"
subsystem: infra
tags: [pypi, packaging, ci, github-actions, pytest, ruff, mypy, readme]

requires:
  - phase: 05-hotreload-viz-examples
    provides: complete flowagent package with all agents and CLI commands

provides:
  - pyproject.toml with full PyPI metadata (classifiers, keywords, license, readme, project.urls)
  - dev optional-dependencies for pytest/ruff/mypy/build/twine
  - pytest asyncio_mode=auto config (required by 06-01 E2E tests)
  - ruff and mypy tool configuration
  - README.md as PyPI landing page (114 lines)
  - MIT LICENSE file
  - .gitignore covering Python/build/test artifacts
  - GitHub Actions CI pipeline (lint -> typecheck -> test matrix 3.10/3.11/3.12)

affects:
  - 06-01-integration-tests (depends on asyncio_mode=auto in pyproject.toml)
  - PyPI release (metadata, README, LICENSE all ready)

tech-stack:
  added:
    - pytest>=8.0
    - pytest-asyncio>=0.24
    - pytest-cov>=5.0
    - ruff>=0.4
    - mypy>=1.10
    - build>=1.0
    - twine>=5.0
  patterns:
    - optional-dependencies.dev pattern for separating runtime vs dev deps
    - GitHub Actions 3-job pipeline (lint -> typecheck -> test)
    - asyncio_mode=auto for pytest-asyncio (no per-test decorators needed)

key-files:
  created:
    - README.md
    - LICENSE
    - .gitignore
    - .github/workflows/ci.yml
  modified:
    - pyproject.toml

key-decisions:
  - "ruff.lint section (not ruff.select at top level) required by ruff>=0.4 API — select/ignore moved under [tool.ruff.lint]"
  - "asyncio_mode=auto under [tool.pytest.ini_options] parsed as tool.pytest.ini_options by tomllib (not tool['pytest.ini_options'])"
  - "CI test job depends_on both lint and typecheck — prevents wasted test matrix runs if lint/types fail"
  - "README includes YAML reference section for workflow schema — doubles as developer documentation"

patterns-established:
  - "Pattern: pip install -e .[dev] installs all dev tools from optional-dependencies"
  - "Pattern: CI gates — lint must pass before typecheck, both must pass before test matrix"

requirements-completed: []

duration: 2min
completed: 2026-03-15
---

# Phase 06 Plan 02: PyPI Packaging + CI Pipeline Summary

**pyproject.toml enriched with full PyPI metadata, asyncio_mode=auto pytest config, and GitHub Actions CI pipeline (lint/typecheck/test matrix 3.10-3.12) established for automated quality gates**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-03-15T08:47:04Z
- **Completed:** 2026-03-15T08:48:29Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- pyproject.toml extended with classifiers, keywords, license, readme, project.urls, optional-dependencies.dev, and tool configs for pytest/ruff/mypy
- pytest `asyncio_mode = "auto"` written — 06-01 E2E tests depend on this to run without per-test `@pytest.mark.asyncio`
- README.md (114 lines) covering features, install, quick start, CLI commands, and YAML reference
- MIT LICENSE file created for PyPI compliance
- .gitignore covering all Python/build/test/IDE artifacts
- GitHub Actions CI with 3-job pipeline: lint (ruff check + format) -> typecheck (mypy) -> test (3x Python matrix)

## Task Commits

Each task was committed atomically:

1. **Task 1: 补全 pyproject.toml 元数据 + 工具链配置** - `f6f3561` (chore)
2. **Task 2: 创建 README.md + LICENSE + .gitignore + CI 流水线** - `0eda891` (chore)

## Files Created/Modified

- `pyproject.toml` - Extended with PyPI metadata, dev deps, pytest/ruff/mypy config
- `README.md` - 114-line project documentation and PyPI landing page
- `LICENSE` - MIT License 2024 FlowAgent Contributors
- `.gitignore` - Python/build/test/IDE artifact exclusions
- `.github/workflows/ci.yml` - GitHub Actions: lint -> typecheck -> test (3.10/3.11/3.12 matrix)

## Decisions Made

- `[tool.ruff.lint]` subsection used for `select`/`ignore` (ruff>=0.4 moved these out of `[tool.ruff]` top level)
- `asyncio_mode = "auto"` is critical for 06-01; without it every async test needs `@pytest.mark.asyncio`
- CI `test` job `needs: [lint, typecheck]` — avoids running 3x Python matrix when code has obvious issues
- README YAML reference section added (not in plan) to make README self-contained as developer docs; Rule 2 auto-add (missing critical documentation content)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] ruff lint config placed under [tool.ruff.lint] not [tool.ruff]**
- **Found during:** Task 1 (pyproject.toml tool config)
- **Issue:** ruff>=0.4 deprecated `select`/`ignore` at `[tool.ruff]` top level; they belong under `[tool.ruff.lint]`
- **Fix:** Used `[tool.ruff.lint]` section for `select` and `ignore` fields
- **Files modified:** pyproject.toml
- **Verification:** TOML parses correctly, ruff config structure matches current ruff docs
- **Committed in:** f6f3561 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical — ruff API compatibility)
**Impact on plan:** Fix necessary for ruff>=0.4 compatibility. No scope creep.

## Issues Encountered

None — plan executed cleanly. TOML key path for pytest config (`tool.pytest.ini_options` parsed as `data['tool']['pytest']['ini_options']` by tomllib, not `data['tool']['pytest.ini_options']`) was a verification script nuance, not a file issue.

## User Setup Required

None - no external service configuration required. GitHub Actions will run automatically on push/PR to main/master.

## Next Phase Readiness

- 06-01 E2E integration tests can now run: `asyncio_mode=auto` is in place, `pip install -e ".[dev]"` installs all test deps
- CI will validate every PR: `ruff check`, `mypy`, `pytest --cov`
- For actual PyPI release: update `project.urls` with real GitHub org, run `python -m build`, `twine upload dist/*`

---
*Phase: 06-integration-tests-release*
*Completed: 2026-03-15*
