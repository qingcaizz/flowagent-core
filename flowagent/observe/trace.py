"""TraceWriter — per-step JSON and JSONL run log for FlowAgent observability.

Provides:
    TraceWriter      — writes stepN.json (per step) and appends to run.jsonl
    create_run_dir   — generates a timestamped, collision-resistant run directory
"""

from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import aiofiles

if TYPE_CHECKING:
    from flowagent.agents.base import AgentResult


def create_run_dir(workflow_name: str, base_dir: str) -> Path:
    """Create and return an isolated run directory for a single workflow execution.

    The directory structure is::

        {base_dir}/.flowagent/traces/{workflow_name}/{YYYYMMDD_HHMMSS}_{hex4}/

    The 4-character random hex suffix prevents collisions when two runs start
    within the same second.

    Args:
        workflow_name: Name of the workflow (used as a sub-directory).
        base_dir:      Root directory under which traces are stored (typically
                       the project working directory).

    Returns:
        The created :class:`~pathlib.Path` object.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = secrets.token_hex(2)  # 4-char hex
    run_dir = Path(base_dir) / ".flowagent" / "traces" / workflow_name / f"{timestamp}_{suffix}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


class TraceWriter:
    """Writes execution traces for a single workflow run.

    Each call to :meth:`write_step` produces a ``stepN.json`` file (where *N*
    is the ``step_index``) and appends one line to ``run.jsonl``.

    :meth:`write_summary` produces a ``summary.json`` and also appends a
    summary record to ``run.jsonl`` so the JSONL file contains a complete,
    self-contained audit trail.

    All I/O is performed asynchronously via :mod:`aiofiles` to avoid blocking
    the event loop during step execution.

    Args:
        run_dir: Directory that will contain all trace files for this run.
                 Created automatically if it does not exist.
    """

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.run_dir / "run.jsonl"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _dumps(obj: Any) -> str:
        """Serialize *obj* to a JSON string, falling back to str() for
        non-serializable values."""
        return json.dumps(obj, ensure_ascii=False, default=str)

    @staticmethod
    def _dumps_pretty(obj: Any) -> str:
        """Serialize *obj* to a pretty-printed JSON string."""
        return json.dumps(obj, indent=2, ensure_ascii=False, default=str)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def write_step(
        self,
        step_index: int,
        step_id: str,
        input_data: dict,
        result: "AgentResult",
        elapsed_seconds: float,
    ) -> None:
        """Write a single step trace to ``stepN.json`` and append to ``run.jsonl``.

        Args:
            step_index:      Zero-based index of the step in the workflow.
            step_id:         The step's ``id`` field from the workflow YAML.
            input_data:      Dict of inputs passed into the step (e.g. the
                             resolved config / state values).
            result:          The :class:`~flowagent.agents.base.AgentResult`
                             returned by the agent.
            elapsed_seconds: Wall-clock seconds taken by the step execution.
        """
        record: dict[str, Any] = {
            "step_index": step_index,
            "step_id": step_id,
            "status": result.status,
            "input": input_data,
            "output": result.output,
            "error": result.error,
            "elapsed_seconds": round(elapsed_seconds, 4),
            "timestamp": time.time(),
            "metadata": result.metadata,
        }

        step_path = self.run_dir / f"step{step_index}.json"
        async with aiofiles.open(step_path, "w", encoding="utf-8") as fh:
            await fh.write(self._dumps_pretty(record))

        async with aiofiles.open(self.jsonl_path, "a", encoding="utf-8") as fh:
            await fh.write(self._dumps(record) + "\n")

    async def write_heartbeat_timeout(
        self,
        step_id: str,
        elapsed_seconds: float,
        timeout_seconds: float,
        on_timeout: str,
    ) -> None:
        """Append a heartbeat_timeout record to ``run.jsonl``.

        Called by DAGEngine when a step exceeds its configured timeout.
        The record can be used by observability tools to detect slow steps
        and audit which timeout policy was applied.

        Args:
            step_id:         The step that timed out.
            elapsed_seconds: Actual elapsed time when the timeout was triggered.
            timeout_seconds: The configured timeout threshold.
            on_timeout:      The timeout policy that was applied ("abort"/"skip"/"continue").
        """
        record = {
            "type": "heartbeat_timeout",
            "step_id": step_id,
            "timeout_seconds": timeout_seconds,
            "elapsed_seconds": round(elapsed_seconds, 4),
            "on_timeout": on_timeout,
            "timestamp": time.time(),
        }
        async with aiofiles.open(self.jsonl_path, "a", encoding="utf-8") as fh:
            await fh.write(self._dumps(record) + "\n")

    async def write_summary(
        self,
        workflow_name: str,
        total_steps: int,
        succeeded: int,
        failed: int,
        skipped: int,
        total_elapsed: float,
        timed_out: int = 0,
    ) -> None:
        """Write a workflow-level summary to ``summary.json`` and ``run.jsonl``.

        The record written to JSONL carries ``"type": "summary"`` so consumers
        can easily distinguish step records from the summary record.

        Args:
            workflow_name:  Name of the workflow that was executed.
            total_steps:    Total number of steps attempted.
            succeeded:      Number of steps with ``status == "success"``.
            failed:         Number of steps with ``status == "failed"``.
            skipped:        Number of steps with ``status == "skipped"``.
            total_elapsed:  Total wall-clock seconds for the entire run.
            timed_out:      Number of steps that timed out (default: 0).
        """
        record: dict[str, Any] = {
            "type": "summary",
            "workflow_name": workflow_name,
            "total_steps": total_steps,
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped,
            "timed_out": timed_out,
            "total_elapsed": round(total_elapsed, 4),
            "timestamp": time.time(),
        }

        summary_path = self.run_dir / "summary.json"
        async with aiofiles.open(summary_path, "w", encoding="utf-8") as fh:
            await fh.write(self._dumps_pretty(record))

        async with aiofiles.open(self.jsonl_path, "a", encoding="utf-8") as fh:
            await fh.write(self._dumps(record) + "\n")
