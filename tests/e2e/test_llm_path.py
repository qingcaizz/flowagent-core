"""E2E: LLM path — patches LLMAgent.run to avoid real API calls in CI."""
from unittest.mock import AsyncMock, patch
import pytest
from flowagent.agents.base import AgentResult
from flowagent.core.engine import DAGEngine


@pytest.mark.asyncio
async def test_llm_path_mocked(make_workflow):
    """LLMAgent step succeeds with mocked run(), no real API call."""
    mock_result = AgentResult(
        output={"response": "mocked llm output"},
        status="success",
    )
    wf = make_workflow("""
        name: test_llm_mocked
        version: "1.0"
        steps:
          - id: llm_step
            agent: llm
            config:
              model: gpt-4o-mini
              prompt_template: "Say hello"
    """)
    with patch(
        "flowagent.agents.llm.LLMAgent.run",
        new_callable=AsyncMock,
        return_value=mock_result,
    ):
        engine = DAGEngine(str(wf))
        result = await engine.run()

    assert result["succeeded"] == 1, f"Expected 1 succeeded, got: {result}"
    assert result["failed"] == 0


@pytest.mark.asyncio
async def test_llm_preceded_by_rule(make_workflow):
    """LLM step after a fake_echo step — tests cross-agent-type DAG."""
    mock_result = AgentResult(
        output={"response": "processed"},
        status="success",
    )
    wf = make_workflow("""
        name: test_llm_chain
        version: "1.0"
        steps:
          - id: preprocess
            agent: fake_echo
            config:
              message: "input data"
          - id: llm_step
            agent: llm
            depends_on: [preprocess]
            config:
              model: gpt-4o-mini
              prompt_template: "Analyze: {{ state.preprocess.echo }}"
    """)
    with patch(
        "flowagent.agents.llm.LLMAgent.run",
        new_callable=AsyncMock,
        return_value=mock_result,
    ):
        engine = DAGEngine(str(wf))
        result = await engine.run()

    assert result["succeeded"] == 2
    assert result["failed"] == 0
