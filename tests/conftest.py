"""Shared pytest fixtures and fake agent registrations for E2E tests."""
from __future__ import annotations

import textwrap
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent


# ---------------------------------------------------------------------------
# Fake agents — registered at module load, available across all test files
# ---------------------------------------------------------------------------

@register_agent("fake_echo")
class FakeEchoAgent(BaseAgent):
    """Returns config.message as output. Used in sequential/parallel tests."""

    async def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            output={"echo": ctx.config.get("message", "ok")},
            status="success",
        )


@register_agent("fake_counter")
class FakeCounterAgent(BaseAgent):
    """Increments a counter stored in config. Used in parallel tests."""

    async def run(self, ctx: AgentContext) -> AgentResult:
        value = int(ctx.config.get("value", 1))
        return AgentResult(output={"value": value}, status="success")


@register_agent("fake_rule")
class FakeRuleAgent(BaseAgent):
    """Evaluates config.pass_through to succeed/fail. Used in conditional tests."""

    async def run(self, ctx: AgentContext) -> AgentResult:
        if ctx.config.get("pass_through", True):
            return AgentResult(output={"result": "passed"}, status="success")
        return AgentResult(output={"result": "failed"}, status="failure")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def make_workflow(tmp_path: Path):
    """Factory fixture: write YAML content to a temp file and return its path."""

    def _factory(yaml_content: str) -> Path:
        wf = tmp_path / "workflow.yaml"
        wf.write_text(textwrap.dedent(yaml_content), encoding="utf-8")
        return wf

    return _factory
