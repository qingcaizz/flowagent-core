"""FlowAgent agents package.

Built-in agents (rule, notify) are imported here to trigger @register_agent
side-effects so they are available whenever the agents package is imported.

LLMAgent (llm.py) is NOT imported here to avoid forcing openai as a hard
dependency — users who only use rule/notify agents should not need it.
"""

from flowagent.agents.base import BaseAgent, AgentContext, AgentResult

# Import built-in agents to trigger @register_agent('rule') / @register_agent('notify')
# rule.py depends only on stdlib + flowagent internals — always safe to import
# notify.py depends on httpx + jinja2 (already required by other flowagent components)
import flowagent.agents.rule as _rule_agent  # noqa: F401
import flowagent.agents.notify as _notify_agent  # noqa: F401

__all__ = ["BaseAgent", "AgentContext", "AgentResult"]
