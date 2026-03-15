"""Hot-reload core: HotReloadConfig + FileWatcher + _DebouncedHandler.

Implements watchdog-based file monitoring with:
- Thread-safe config object (HotReloadConfig) holding latest WorkflowSchema
- MD5 hash deduplication to prevent redundant reloads
- 200ms debounce via threading.Timer
- asyncio bridge via loop.call_soon_threadsafe()
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import threading
from pathlib import Path

from ruamel.yaml import YAML
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from flowagent.core.schema import WorkflowSchema

logger = logging.getLogger(__name__)


class HotReloadConfig:
    """Thread-safe configuration object holding the latest WorkflowSchema.

    Loads the YAML file on init, validates with Pydantic, and provides
    a reload() method for external triggers. MD5 hash deduplication
    prevents redundant reloads when file content hasn't changed.

    Args:
        yaml_path: Path to the workflow.yaml file to monitor.
    """

    def __init__(self, yaml_path: str) -> None:
        self._path = yaml_path
        self._lock = threading.RLock()
        self._schema: WorkflowSchema | None = None
        self._hash: str | None = None
        self._reload()

    def _reload(self) -> bool:
        """Load YAML and validate with Pydantic, using MD5 for deduplication.

        Returns:
            True if the schema was updated (content changed), False otherwise.

        Raises:
            ValueError: If the YAML content fails Pydantic schema validation.
        """
        yaml = YAML()
        with open(self._path, encoding="utf-8") as f:
            content = f.read()

        new_hash = hashlib.md5(content.encode()).hexdigest()
        if new_hash == self._hash:
            return False

        data = yaml.load(content)
        # ruamel.yaml returns CommentedMap; dict() converts it for Pydantic
        try:
            schema = WorkflowSchema.model_validate(dict(data))
        except Exception as exc:
            raise ValueError(
                f"workflow.yaml validation failed: {exc}"
            ) from exc

        with self._lock:
            self._schema = schema
            self._hash = new_hash

        return True

    def get_schema(self) -> WorkflowSchema:
        """Return the latest validated WorkflowSchema (thread-safe).

        Returns:
            The most recently loaded and validated WorkflowSchema.
        """
        with self._lock:
            return self._schema  # type: ignore[return-value]

    def reload(self) -> bool:
        """Public interface to trigger a reload attempt.

        Calls _reload() and catches ValueError on validation failure,
        logging the error rather than propagating it.

        Returns:
            True if content changed and schema was updated, False otherwise.
        """
        try:
            return self._reload()
        except ValueError as exc:
            logger.error("Hot-reload failed: %s", exc)
            return False


class _DebouncedHandler(FileSystemEventHandler):
    """watchdog event handler with 200ms debounce and asyncio bridge.

    Filters events to the target file only, cancels and restarts the
    debounce timer on each event, then pushes "reload" to the asyncio
    queue via call_soon_threadsafe when the timer fires.

    Args:
        target_path:      Absolute path of the file to monitor.
        loop:             The running asyncio event loop.
        queue:            asyncio.Queue to receive reload signals.
        debounce_seconds: Debounce interval in seconds (default: 0.2).
    """

    def __init__(
        self,
        target_path: str,
        loop: asyncio.AbstractEventLoop,
        queue: "asyncio.Queue[str]",
        debounce_seconds: float = 0.2,
    ) -> None:
        self._target = str(Path(target_path).resolve())
        self._loop = loop
        self._queue = queue
        self._debounce = debounce_seconds
        self._timer: threading.Timer | None = None

    def on_modified(self, event: object) -> None:
        """Handle a file system modified event.

        Skips directory events and events for files other than the target.
        Cancels any pending debounce timer and restarts it.
        """
        if getattr(event, "is_directory", False):
            return
        src_path = getattr(event, "src_path", "")
        if str(Path(src_path).resolve()) != self._target:
            return  # only watch the target file

        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._debounce, self._fire)
        self._timer.start()

    def _fire(self) -> None:
        """Push a reload signal from the watchdog thread into the asyncio loop."""
        self._loop.call_soon_threadsafe(self._queue.put_nowait, "reload")


class FileWatcher:
    """Manages the watchdog Observer lifecycle.

    Creates a _DebouncedHandler and schedules it with a watchdog Observer
    to monitor the directory containing the target YAML file.

    Args:
        yaml_path: Path to the workflow.yaml file to monitor.
        loop:      The running asyncio event loop.
        queue:     asyncio.Queue to receive "reload" signals.
    """

    def __init__(
        self,
        yaml_path: str,
        loop: asyncio.AbstractEventLoop,
        queue: "asyncio.Queue[str]",
    ) -> None:
        self._path = yaml_path
        self._handler = _DebouncedHandler(yaml_path, loop, queue)
        self._observer = Observer()
        self._observer.schedule(
            self._handler,
            str(Path(yaml_path).parent),
            recursive=False,
        )

    def start(self) -> None:
        """Start the watchdog Observer background thread."""
        self._observer.start()

    def stop(self) -> None:
        """Stop the watchdog Observer and wait for it to fully exit.

        Always calls join() after stop() to prevent OSError on process exit.
        """
        try:
            self._observer.stop()
        finally:
            self._observer.join(timeout=5.0)
