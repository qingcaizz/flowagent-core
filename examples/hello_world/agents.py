"""hello_world example agents.

Provides:
    EchoAgent — simple agent that echoes its config.message and any upstream
                step results it received via the shared state.

Register by importing this module (the @register_agent decorator runs at
import time).
"""

from __future__ import annotations

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent


@register_agent("echo")
class EchoAgent(BaseAgent):
    """Echoes the configured message and any upstream dependency results.

    Config keys:
        message (str): The message to echo. Defaults to "(no message)".

    The agent also reports what it received from upstream dependencies by
    reading each ``depends_on`` step's raw state entry, truncated to 200
    characters for display clarity.
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        message: str = ctx.config.get("message", "(no message)")

        # Collect upstream dependency results from shared state.
        received_from_upstream: dict[str, str] = {}
        # We rely on state.get_raw() which returns None for steps not yet set.
        store = ctx.state.to_dict()
        for step_id, data in store.items():
            received_from_upstream[step_id] = str(data)[:200]

        output = {
            "message": message,
            "step_id": ctx.step_id,
            "received_from_upstream": received_from_upstream,
        }

        return AgentResult(output=output, status="success")
