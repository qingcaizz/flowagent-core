"""E2E: Conditional branch path — condition gate routes execution."""
import pytest
from flowagent.core.engine import DAGEngine


@pytest.mark.asyncio
async def test_condition_true_branch_executes(make_workflow):
    """Step with condition=True executes normally."""
    wf = make_workflow("""
        name: test_condition_true
        version: "1.0"
        steps:
          - id: step_a
            agent: fake_echo
            config:
              message: "base"
          - id: step_b
            agent: fake_echo
            depends_on: [step_a]
            condition: "True"
            config:
              message: "conditional"
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["succeeded"] == 2, f"Expected 2 succeeded, got: {result}"
    assert result["skipped"] == 0


@pytest.mark.asyncio
async def test_condition_false_branch_skipped(make_workflow):
    """Step with condition=False is skipped, not failed."""
    wf = make_workflow("""
        name: test_condition_false
        version: "1.0"
        steps:
          - id: step_a
            agent: fake_echo
            config:
              message: "base"
          - id: step_b
            agent: fake_echo
            depends_on: [step_a]
            condition: "False"
            config:
              message: "should_skip"
    """)
    engine = DAGEngine(str(wf))
    result = await engine.run()
    assert result["succeeded"] == 1
    assert result["skipped"] == 1
    assert result["failed"] == 0
