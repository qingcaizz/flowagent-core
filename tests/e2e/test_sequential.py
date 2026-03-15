"""E2E: Sequential execution path — two steps with depends_on."""
import pytest
from flowagent.core.engine import DAGEngine


@pytest.mark.asyncio
async def test_sequential_execution(make_workflow):
    wf = make_workflow("""
        name: test_sequential
        version: "1.0"
        steps:
          - id: step_a
            agent: fake_echo
            config:
              message: "hello"
          - id: step_b
            agent: fake_echo
            depends_on: [step_a]
            config:
              message: "world"
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["succeeded"] == 2, f"Expected 2 succeeded, got: {result}"
    assert result["failed"] == 0
    assert result["skipped"] == 0


@pytest.mark.asyncio
async def test_sequential_fail_fast(make_workflow):
    """Fail-fast: second step skipped when first step agent not found."""
    wf = make_workflow("""
        name: test_fail_fast
        version: "1.0"
        steps:
          - id: step_a
            agent: nonexistent_agent
          - id: step_b
            agent: fake_echo
            depends_on: [step_a]
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["failed"] >= 1
    assert result["skipped"] >= 1
