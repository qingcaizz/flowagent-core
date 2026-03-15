"""AgentRegistry — decorator-based registration and importlib dynamic loading.

Provides:
    AgentRegistry   — the registry class
    registry        — global singleton instance
    register_agent  — @register_agent('name') decorator shorthand

Example::

    # In an agent module:
    from flowagent.core.registry import register_agent
    from flowagent.agents.base import BaseAgent, AgentContext, AgentResult

    @register_agent('echo')
    class EchoAgent(BaseAgent):
        async def run(self, ctx: AgentContext) -> AgentResult:
            return AgentResult(output=ctx.config.get('msg', 'echo'), status='success')

    # Elsewhere:
    from flowagent.core.registry import registry
    cls = registry.get('echo')
    agent = cls()
    result = await agent.run(ctx)
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Type

if TYPE_CHECKING:
    from flowagent.agents.base import BaseAgent


class AgentRegistry:
    """Central registry mapping string names to BaseAgent subclasses.

    Supports three registration paths:
      1. Decorator: ``@register_agent('name')`` (recommended, Flask-style)
      2. Explicit:  ``registry.register('name', MyAgent)``
      3. Dynamic:   ``registry.load_module('/abs/path/to/agents.py')``
                    — the module's ``@register_agent`` decorators run on import.
    """

    def __init__(self) -> None:
        self._agents: dict[str, Type["BaseAgent"]] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, name: str, cls: Type["BaseAgent"]) -> None:
        """Register *cls* under *name*.

        Raises:
            ValueError: if *name* is already registered (prevents silent
                        override of an existing agent in long-running processes).
        """
        if name in self._agents:
            raise ValueError(
                f"Agent '{name}' is already registered. "
                f"Use a different name or remove the existing registration first."
            )
        self._agents[name] = cls

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get(self, name: str) -> Type["BaseAgent"]:
        """Return the agent class registered under *name*.

        Raises:
            KeyError: if *name* is not registered, with a helpful list of
                      currently registered agent names.
        """
        if name not in self._agents:
            raise KeyError(
                f"Unknown agent type: '{name}'. "
                f"Registered agents: {self.list_agents()}"
            )
        return self._agents[name]

    def has(self, name: str) -> bool:
        """Return True if *name* is currently registered."""
        return name in self._agents

    def list_agents(self) -> list[str]:
        """Return a sorted list of all registered agent names."""
        return sorted(self._agents.keys())

    # ------------------------------------------------------------------
    # Dynamic loading
    # ------------------------------------------------------------------

    def load_module(self, file_path: str, module_name: str | None = None) -> Any:
        """Load a Python module from *file_path* without polluting sys.path.

        Uses ``importlib.util.spec_from_file_location`` so the module is
        loaded in-process without adding its parent directory to sys.path.
        Any ``@register_agent`` decorators in the module execute during import,
        automatically registering the agent classes into this registry.

        Args:
            file_path:   Absolute (or resolvable) path to the .py file.
            module_name: Optional dotted name to use in sys.modules. Defaults
                         to the file stem (e.g. ``"my_agents"`` for
                         ``/path/to/my_agents.py``).

        Returns:
            The loaded module object.

        Raises:
            FileNotFoundError: if *file_path* does not exist.
            ImportError: if the module cannot be loaded (e.g. syntax error).
        """
        path = Path(file_path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Agent module not found: {file_path}")

        if module_name is None:
            module_name = path.stem

        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot create module spec for: {file_path}")

        module = importlib.util.module_from_spec(spec)
        # Register in sys.modules so intra-module imports resolve correctly,
        # but we use a namespaced key to avoid collision with real packages.
        sys.modules.setdefault(f"_flowagent_dynamic.{module_name}", module)
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        return module


# ---------------------------------------------------------------------------
# Global singleton — one registry for the entire process lifetime
# ---------------------------------------------------------------------------

registry: AgentRegistry = AgentRegistry()


# ---------------------------------------------------------------------------
# Decorator shorthand
# ---------------------------------------------------------------------------

def register_agent(name: str) -> Callable[[Type["BaseAgent"]], Type["BaseAgent"]]:
    """Class decorator that registers an agent class into the global registry.

    The decorated class is returned **unchanged** — the decorator purely has
    the side-effect of calling ``registry.register(name, cls)``.

    Usage::

        @register_agent('my_agent')
        class MyAgent(BaseAgent):
            ...
    """
    def decorator(cls: Type["BaseAgent"]) -> Type["BaseAgent"]:
        registry.register(name, cls)
        return cls
    return decorator
