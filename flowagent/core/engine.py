"""DAGEngine — Kahn topological sort + sequential execution + fail-fast strategy.

Provides:
    kahn_sort   — Kahn BFS topological sort returning an ordered list of step ids
    DAGEngine   — async workflow executor integrating schema, state, registry, trace
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from rich.console import Console

from flowagent.agents.base import AgentContext, AgentResult
from flowagent.core.registry import registry
from flowagent.core.schema import StepSchema, load_workflow
from flowagent.core.state import SharedState
from flowagent.observe.trace import TraceWriter, create_run_dir

console = Console()


def kahn_sort(steps: list[StepSchema]) -> list[str]:
    """Topologically sort workflow steps using Kahn's BFS algorithm.

    Initialises all nodes with in_degree=0 first (to include isolated nodes
    that have no dependencies), then increments for each declared dependency.
    This avoids the pitfall of omitting isolated nodes that happen to appear
    only on the right-hand side of a depends_on declaration.

    Args:
        steps: List of StepSchema objects from a validated WorkflowSchema.

    Returns:
        A list of step ids in a valid execution order (dependencies before
        dependents).

    Raises:
        ValueError: If the dependency graph contains a cycle, with a clear
                    message listing the nodes involved in the cycle.
    """
    # Build a mapping from id -> step and initialise every node's in_degree to 0.
    step_map: dict[str, StepSchema] = {s.id: s for s in steps}
    in_degree: dict[str, int] = {s.id: 0 for s in steps}
    # adjacency list: parent -> list of children
    children: dict[str, list[str]] = {s.id: [] for s in steps}

    # Populate in_degree and adjacency list from depends_on declarations.
    for step in steps:
        for dep in step.depends_on:
            in_degree[step.id] += 1
            children[dep].append(step.id)

    # Start BFS from nodes with no dependencies.
    queue: list[str] = [sid for sid, deg in in_degree.items() if deg == 0]
    order: list[str] = []

    while queue:
        # Sort to make the output deterministic for nodes at the same level.
        queue.sort()
        node = queue.pop(0)
        order.append(node)
        for child in children[node]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    # If not all nodes were visited, there is a cycle.
    if len(order) != len(steps):
        cycle_nodes = sorted(sid for sid, deg in in_degree.items() if deg > 0)
        raise ValueError(
            f"workflow.yaml 存在循环依赖: {cycle_nodes}"
        )

    return order


class DAGEngine:
    """Executes a workflow defined by a YAML file as a directed acyclic graph.

    Responsibilities:
      - Load and validate the workflow schema via ``load_workflow``.
      - Topologically sort steps with :func:`kahn_sort`.
      - Execute each step in order, passing a shared state between steps.
      - Apply fail-fast: if any step fails, remaining steps are skipped.
      - Write per-step ``stepN.json`` files and a ``run.jsonl`` trace via
        :class:`~flowagent.observe.trace.TraceWriter`.
      - Display colour-coded status lines (Rich) and a run summary.

    Args:
        workflow_path: Absolute or resolvable path to the ``workflow.yaml`` file.
    """

    def __init__(self, workflow_path: str) -> None:
        self.workflow_path = str(workflow_path)

    async def run(self) -> dict[str, Any]:
        """Execute the workflow end-to-end and return an execution summary dict.

        Returns:
            A dict with keys: workflow_name, succeeded, failed, skipped,
            total_steps, total_elapsed, run_dir.
        """
        run_start = time.perf_counter()

        # ── 1. Load and validate schema ─────────────────────────────────────
        workflow = load_workflow(self.workflow_path)
        workflow_dir = str(Path(self.workflow_path).parent)

        # ── 2. Create isolated run directory ────────────────────────────────
        run_dir = create_run_dir(workflow.name, workflow_dir)

        # ── 3. Topological sort ──────────────────────────────────────────────
        execution_order = kahn_sort(workflow.steps)
        step_map = {s.id: s for s in workflow.steps}

        # ── 4. Set up shared state and trace writer ──────────────────────────
        state = SharedState()
        tracer = TraceWriter(run_dir)

        # ── 5. Execute steps ─────────────────────────────────────────────────
        succeeded = 0
        failed = 0
        skipped_count = 0
        skipped: set[str] = set()
        failed_flag = False

        for step_index, step_id in enumerate(execution_order):
            step = step_map[step_id]

            # Check if any dependency was skipped → skip this node too (fail-fast propagation).
            dep_skipped = any(dep in skipped for dep in step.depends_on)

            if failed_flag or dep_skipped:
                # Mark as skipped — write a minimal trace entry.
                skip_result = AgentResult(output=None, status="skipped")
                await tracer.write_step(
                    step_index=step_index,
                    step_id=step_id,
                    input_data={},
                    result=skip_result,
                    elapsed_seconds=0.0,
                )
                skipped.add(step_id)
                skipped_count += 1
                console.print(
                    f"[yellow]SKIPPED[/yellow]  {step_id}"
                )
                continue

            # ── Collect upstream outputs as input_data ───────────────────────
            input_data: dict[str, Any] = {}
            for dep in step.depends_on:
                raw = state.get_raw(dep)
                if raw is not None:
                    # Summarise to first 200 chars to keep traces readable.
                    summary = str(raw)[:200]
                    input_data[dep] = summary

            # ── Instantiate and run agent ─────────────────────────────────────
            agent_cls = registry.get(step.agent)
            agent = agent_cls()
            ctx = AgentContext(
                step_id=step_id,
                config=step.config,
                state=state,
                workflow_dir=workflow_dir,
            )

            step_start = time.perf_counter()
            try:
                result: AgentResult = await agent.run(ctx)
                elapsed = time.perf_counter() - step_start

                # Update shared state with the step's output.
                if result.output is not None:
                    await state.set(step_id, result.output if isinstance(result.output, dict) else {"output": result.output})

                await tracer.write_step(
                    step_index=step_index,
                    step_id=step_id,
                    input_data=input_data,
                    result=result,
                    elapsed_seconds=elapsed,
                )

                succeeded += 1
                console.print(
                    f"[green]OK      [/green] {step_id}  [dim]({elapsed:.3f}s)[/dim]"
                )

            except Exception:
                elapsed = time.perf_counter() - step_start
                # Inline Rich traceback — shows error type and traceback without locals.
                console.print_exception(show_locals=False)

                error_result = AgentResult(
                    output=None,
                    status="failed",
                    error=f"Step '{step_id}' raised an exception — see traceback above",
                )
                await tracer.write_step(
                    step_index=step_index,
                    step_id=step_id,
                    input_data=input_data,
                    result=error_result,
                    elapsed_seconds=elapsed,
                )

                failed += 1
                failed_flag = True  # Activate fail-fast for remaining steps.
                skipped.add(step_id)  # Treat the failed node itself as "done but failed".
                console.print(
                    f"[red]FAILED  [/red] {step_id}  [dim]({elapsed:.3f}s)[/dim]"
                )

        # ── 6. Write run summary ─────────────────────────────────────────────
        total_elapsed = time.perf_counter() - run_start
        await tracer.write_summary(
            workflow_name=workflow.name,
            total_steps=len(execution_order),
            succeeded=succeeded,
            failed=failed,
            skipped=skipped_count,
            total_elapsed=total_elapsed,
        )

        # ── 7. Display Rich run summary ──────────────────────────────────────
        console.rule("[bold]Run Summary[/bold]")
        console.print(
            f"  Workflow : [cyan]{workflow.name}[/cyan]\n"
            f"  Steps    : {len(execution_order)} total\n"
            f"  [green]Succeeded[/green]: {succeeded}\n"
            f"  [red]Failed   [/red]: {failed}\n"
            f"  [yellow]Skipped  [/yellow]: {skipped_count}\n"
            f"  Elapsed  : {total_elapsed:.3f}s\n"
            f"  Traces   : {run_dir}"
        )

        return {
            "workflow_name": workflow.name,
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped_count,
            "total_steps": len(execution_order),
            "total_elapsed": round(total_elapsed, 4),
            "run_dir": str(run_dir),
        }
