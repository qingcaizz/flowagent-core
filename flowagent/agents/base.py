"""BaseAgent abstract class and supporting data structures for FlowAgent.

Provides:
    AgentContext  — execution context passed to each agent's run() method
    AgentResult   — structured result returned by each agent's run() method
    BaseAgent     — abstract base class enforcing the run() interface
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flowagent.core.state import SharedState


@dataclass
class AgentContext:
    """Execution context passed to BaseAgent.run().

    Attributes:
        step_id      — the unique id of the current workflow step
        config       — the step's inline config dict from workflow.yaml
        state        — shared state object for inter-agent data exchange
        workflow_dir — directory containing workflow.yaml, used to resolve
                       relative prompt file paths
    """

    step_id: str
    config: dict[str, Any]
    state: "SharedState"
    workflow_dir: str


@dataclass
class AgentResult:
    """Structured result returned by BaseAgent.run().

    Attributes:
        output   — the agent's primary output value (any serializable type)
        status   — execution status: "success" | "failed" | "skipped"
        error    — error message string if status is "failed", else None
        raw      — raw LLM response payload (None in Phase 1, populated by
                   LLMAgent in Phase 2)
        metadata — additional key-value metadata (timing, token counts, etc.)
    """

    output: Any
    status: str
    error: str | None = None
    raw: Any = None
    metadata: dict = field(default_factory=dict)


class BaseAgent(ABC):
    """Abstract base class for all FlowAgent agents.

    Subclasses must implement the async run() method. Attempting to
    instantiate a subclass that does not implement run() will raise
    TypeError at construction time.

    Example::

        class MyAgent(BaseAgent):
            async def run(self, ctx: AgentContext) -> AgentResult:
                result = do_work(ctx.config)
                return AgentResult(output=result, status="success")
    """

    @abstractmethod
    async def run(self, ctx: AgentContext) -> AgentResult:
        """Execute the agent logic and return a structured result.

        Args:
            ctx: The execution context containing step_id, config, shared
                 state, and the workflow directory path.

        Returns:
            An AgentResult with output, status, and optional error/metadata.
        """
        ...
