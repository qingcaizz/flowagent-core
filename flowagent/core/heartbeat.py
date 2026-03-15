"""HeartbeatMonitor — in-memory node status registry for FlowAgent.

Provides:
    NodeStatus       — dataclass tracking per-node execution state
    HeartbeatMonitor — thread-safe status registry with get_status() API

The monitor is *push-based*: DAGEngine calls on_start() and on_complete()
at the appropriate lifecycle points.  There is no background polling coroutine.

Usage::

    monitor = HeartbeatMonitor(str(run_dir))
    await monitor.on_start("step_a")
    await monitor.on_complete("step_a", "success", elapsed=1.23)
    status = monitor.get_status()
    # {"run_id": "...", "completed": 1, "failed": 0, ..., "nodes": {...}}
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class NodeStatus:
    """Per-node execution snapshot.

    Attributes:
        status:          One of "pending" | "running" | "success" |
                         "failed" | "skipped" | "timeout".
        started_at:      Unix timestamp when on_start() was called (None if not yet started).
        elapsed:         Wall-clock seconds from start to completion (None while running).
        last_heartbeat:  Unix timestamp of the most recent state change.
    """

    status: str
    started_at: float | None = None
    elapsed: float | None = None
    last_heartbeat: float = field(default_factory=time.time)


class HeartbeatMonitor:
    """In-memory status registry for a single workflow run.

    The registry is safe for concurrent access: all mutations are performed
    under an ``asyncio.Lock`` to prevent race conditions when multiple steps
    run in parallel within the same event loop.

    Args:
        run_id: Identifier for this run (typically the run_dir path string).
    """

    def __init__(self, run_id: str) -> None:
        self._run_id = run_id
        self._started_at: float = time.time()
        self._nodes: dict[str, NodeStatus] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Lifecycle hooks (called by DAGEngine)
    # ------------------------------------------------------------------

    async def on_start(self, step_id: str) -> None:
        """Record that *step_id* has started executing.

        Sets status to "running" and records the start timestamp.

        Args:
            step_id: The workflow step identifier.
        """
        async with self._lock:
            self._nodes[step_id] = NodeStatus(
                status="running",
                started_at=time.time(),
                last_heartbeat=time.time(),
            )

    async def on_complete(self, step_id: str, status: str, elapsed: float) -> None:
        """Record that *step_id* has finished (success, failed, timeout, skipped, etc.).

        Args:
            step_id: The workflow step identifier.
            status:  Final status string.
            elapsed: Wall-clock seconds from step start to completion.
        """
        async with self._lock:
            existing = self._nodes.get(step_id)
            started_at = existing.started_at if existing else None
            self._nodes[step_id] = NodeStatus(
                status=status,
                started_at=started_at,
                elapsed=elapsed,
                last_heartbeat=time.time(),
            )

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        """Return a two-level status snapshot for this run.

        The snapshot is computed from the current in-memory state without
        acquiring the lock (read-only access on CPython is atomic for dict
        iteration, and the lock is only needed for mutations).

        Returns:
            A dict with the following structure::

                {
                    "run_id":     str,          # identifier passed to __init__
                    "started_at": float,        # Unix timestamp of monitor creation
                    "completed":  int,          # nodes in success | timeout (on_timeout=continue)
                    "failed":     int,          # nodes in "failed"
                    "running":    int,          # nodes currently in "running"
                    "timed_out":  int,          # nodes in "timeout"
                    "skipped":    int,          # nodes in "skipped"
                    "nodes": {
                        step_id: {
                            "status":         str,
                            "elapsed":        float | None,
                            "last_heartbeat": float,
                        },
                        ...
                    }
                }
        """
        nodes_snapshot = dict(self._nodes)  # shallow copy for consistent iteration

        completed = sum(
            1 for ns in nodes_snapshot.values() if ns.status == "success"
        )
        failed = sum(
            1 for ns in nodes_snapshot.values() if ns.status == "failed"
        )
        running = sum(
            1 for ns in nodes_snapshot.values() if ns.status == "running"
        )
        timed_out = sum(
            1 for ns in nodes_snapshot.values() if ns.status == "timeout"
        )
        skipped = sum(
            1 for ns in nodes_snapshot.values() if ns.status == "skipped"
        )

        return {
            "run_id": self._run_id,
            "started_at": self._started_at,
            "completed": completed,
            "failed": failed,
            "running": running,
            "timed_out": timed_out,
            "skipped": skipped,
            "nodes": {
                step_id: {
                    "status": ns.status,
                    "elapsed": ns.elapsed,
                    "last_heartbeat": ns.last_heartbeat,
                }
                for step_id, ns in nodes_snapshot.items()
            },
        }
