"""E2E: Parallel execution path — same-layer steps run concurrently."""
import time
import pytest
from flowagent.core.engine import DAGEngine


@pytest.mark.asyncio
async def test_parallel_execution(make_workflow):
    """Two independent steps should both succeed."""
    wf = make_workflow("""
        name: test_parallel
        version: "1.0"
        steps:
          - id: step_a
            agent: fake_counter
            config:
              value: 1
          - id: step_b
            agent: fake_counter
            config:
              value: 2
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["succeeded"] == 2, f"Expected 2 succeeded, got: {result}"
    assert result["failed"] == 0


@pytest.mark.asyncio
async def test_max_concurrency_respected(make_workflow):
    """max_concurrency=1 forces sequential-like execution but all steps succeed."""
    wf = make_workflow("""
        name: test_concurrency
        version: "1.0"
        max_concurrency: 1
        steps:
          - id: step_a
            agent: fake_counter
            config:
              value: 10
          - id: step_b
            agent: fake_counter
            config:
              value: 20
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["succeeded"] == 2
    assert result["failed"] == 0
