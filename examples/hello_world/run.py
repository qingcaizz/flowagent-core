"""hello_world example runner.

Run from the project root::

    python examples/hello_world/run.py

This script:
1. Loads agents.py (triggering @register_agent('echo') registration).
2. Creates a DAGEngine pointed at workflow.yaml in the same directory.
3. Runs the workflow end-to-end and prints the returned summary dict.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Make the flowagent package importable when running as a top-level script
# (handles the case where the project was not installed via `pip install -e .`)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ---------------------------------------------------------------------------
# Load agents.py — this executes @register_agent('echo') as a side-effect.
# ---------------------------------------------------------------------------
AGENTS_PATH = Path(__file__).parent / "agents.py"
spec = importlib.util.spec_from_file_location("hello_world_agents", AGENTS_PATH)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)  # type: ignore[union-attr]

# ---------------------------------------------------------------------------
# Run the workflow
# ---------------------------------------------------------------------------
from flowagent.core.engine import DAGEngine  # noqa: E402 (import after path setup)

WORKFLOW_PATH = Path(__file__).parent / "workflow.yaml"


async def main() -> None:
    engine = DAGEngine(str(WORKFLOW_PATH))
    summary = await engine.run()
    print("\nSummary dict:", summary)


if __name__ == "__main__":
    asyncio.run(main())
