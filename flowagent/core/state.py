"""SharedState — thread-safe shared state container for inter-agent data exchange.

Provides dot-notation access to step results via asyncio.Lock-protected writes.

Exports:
    SharedState — the main shared state class

Example::

    state = SharedState()
    await state.set('step1', {'output': 'hello', 'score': 0.9})
    print(state.step1.output)   # 'hello'
    print(state.step1.score)    # 0.9
"""

from __future__ import annotations

import asyncio
from typing import Any


class _StepResult:
    """Wraps a step result dict to support dot-notation attribute access.

    Nested dicts are automatically wrapped as _StepResult instances,
    enabling deep dot-notation traversal (e.g. state.step.nested.field).
    """

    def __init__(self, data: dict[str, Any]) -> None:
        # Use object.__setattr__ to bypass our custom __getattr__/__setattr__
        # and avoid infinite recursion on _data assignment.
        object.__setattr__(self, "_data", data)

    def __getattr__(self, name: str) -> Any:
        data: dict = object.__getattribute__(self, "_data")
        if name not in data:
            raise AttributeError(
                f"Step result has no attribute '{name}'. "
                f"Available: {list(data.keys())}"
            )
        value = data[name]
        # Recursively wrap nested dicts for continued dot-notation access.
        if isinstance(value, dict):
            return _StepResult(value)
        return value

    def __repr__(self) -> str:  # pragma: no cover
        data: dict = object.__getattribute__(self, "_data")
        return f"_StepResult({data!r})"


class SharedState:
    """Concurrent-safe shared state for passing data between workflow steps.

    Write operations are protected by an asyncio.Lock to prevent races when
    parallel steps both write results at the same time.

    Usage::

        state = SharedState()

        # In an async context (agent run):
        await state.set('step1', {'output': 'hello', 'score': 0.9})

        # In any context (reading after await):
        result = state.step1.output     # 'hello'
        raw    = state.get_raw('step1') # {'output': 'hello', 'score': 0.9}
        snap   = state.to_dict()        # full snapshot for debugging
    """

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}
        self._lock: asyncio.Lock = asyncio.Lock()

    def __getattr__(self, step_id: str) -> _StepResult:
        # Private/dunder attributes must fall through to the real attribute
        # lookup so that asyncio internals and pickle don't break.
        if step_id.startswith("_"):
            return object.__getattribute__(self, step_id)  # type: ignore[return-value]
        store: dict = object.__getattribute__(self, "_store")
        if step_id not in store:
            raise AttributeError(
                f"No result for step '{step_id}'. "
                f"Steps with results: {list(store.keys())}"
            )
        return _StepResult(store[step_id])

    async def set(self, step_id: str, data: dict[str, Any]) -> None:
        """Write (or overwrite) a step result under *step_id*.

        This is the only mutating operation; it is protected by asyncio.Lock
        so concurrent coroutines cannot interleave partial writes.
        """
        async with self._lock:
            self._store[step_id] = data

    def get_raw(self, step_id: str) -> dict[str, Any] | None:
        """Return the raw dict for *step_id*, or None if not yet set.

        Intended for trace-writing code that needs the plain dict, not the
        _StepResult wrapper.
        """
        return self._store.get(step_id)

    def to_dict(self) -> dict[str, dict[str, Any]]:
        """Return a shallow snapshot of the entire store for debugging."""
        return dict(self._store)
