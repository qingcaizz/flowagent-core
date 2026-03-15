"""DAGEngine — Kahn topological sort + layered parallel execution + fail-fast strategy.

Provides:
    kahn_sort       — Kahn BFS topological sort returning an ordered list of step ids
                      (retained for backward compatibility)
    get_dag_layers  — Kahn BFS returning list[list[str]] where each inner list is a
                      topological layer whose nodes can execute concurrently
    DAGEngine       — async workflow executor with per-layer asyncio.gather parallelism
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any

from rich.console import Console

import flowagent.agents  # noqa: F401 — triggers @register_agent for built-in agents (rule, notify)
from flowagent.agents.base import AgentContext, AgentResult
from flowagent.core.condition import evaluate_condition
from flowagent.core.heartbeat import HeartbeatMonitor
from flowagent.core.registry import registry
from flowagent.core.schema import StepSchema, WorkflowSchema, load_workflow
from flowagent.core.state import SharedState
from flowagent.observe.trace import TraceWriter, create_run_dir

console = Console()


def kahn_sort(steps: list[StepSchema]) -> list[str]:
    """Topologically sort workflow steps using Kahn's BFS algorithm.

    Initialises all nodes with in_degree=0 first (to include isolated nodes
    that have no dependencies), then increments for each declared dependency.
    This avoids the pitfall of omitting isolated nodes that happen to appear
    only on the right-hand side of a depends_on declaration.

    Retained for backward compatibility — DAGEngine.run() now uses get_dag_layers.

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


def get_dag_layers(steps: list[StepSchema]) -> list[list[str]]:
    """Topologically sort workflow steps into concurrent execution layers.

    Uses Kahn's BFS algorithm but groups nodes that share the same topological
    depth into a single layer.  All nodes within a layer have no dependency on
    each other and can therefore run concurrently.

    The algorithm:
      1. Initialise every node's in_degree to 0.
      2. Increment in_degree for each declared dependency.
      3. Start BFS from all zero-in_degree nodes (first layer).
      4. After processing each layer, collect all newly-zero nodes as the next layer.

    Args:
        steps: List of StepSchema objects from a validated WorkflowSchema.

    Returns:
        A list of layers, where each layer is a sorted list of step ids that
        can be executed concurrently.  Example for a→c, b→c DAG:
        [["a", "b"], ["c"]]

    Raises:
        ValueError: If the dependency graph contains a cycle.
    """
    in_degree: dict[str, int] = {s.id: 0 for s in steps}
    children: dict[str, list[str]] = {s.id: [] for s in steps}

    for step in steps:
        for dep in step.depends_on:
            in_degree[step.id] += 1
            children[dep].append(step.id)

    # Seed the first layer with all zero-in_degree nodes.
    current_layer: list[str] = sorted(
        sid for sid, deg in in_degree.items() if deg == 0
    )
    layers: list[list[str]] = []
    total_processed = 0

    while current_layer:
        layers.append(current_layer)
        total_processed += len(current_layer)
        next_layer: list[str] = []
        for node in current_layer:
            for child in children[node]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    next_layer.append(child)
        current_layer = sorted(next_layer)

    if total_processed != len(steps):
        cycle_nodes = sorted(sid for sid, deg in in_degree.items() if deg > 0)
        raise ValueError(
            f"workflow.yaml 存在循环依赖: {cycle_nodes}"
        )

    return layers


def _evaluate_condition(expr: str, state: SharedState) -> bool:
    """Evaluate a condition expression against the current SharedState.

    Delegates to :func:`~flowagent.core.condition.evaluate_condition` which
    uses the AST whitelist evaluator (SEC-02) for safe execution.

    Args:
        expr:  The condition expression string from StepSchema.condition.
        state: The current SharedState instance.

    Returns:
        ``True`` if the condition is met, ``False`` otherwise.

    Raises:
        ValueError: If *expr* contains blocked/unsafe constructs.
        AttributeError: If *expr* references a non-existent state field.
    """
    return evaluate_condition(expr, state)


class DAGEngine:
    """Executes a workflow defined by a YAML file as a directed acyclic graph.

    Responsibilities:
      - Load and validate the workflow schema via ``load_workflow``.
      - Compute per-layer topological order with :func:`get_dag_layers`.
      - Execute each layer concurrently via asyncio.gather (wait-all semantics).
      - Limit concurrent steps via asyncio.Semaphore(workflow.max_concurrency).
      - Apply fail-fast: if any step in a layer fails, all subsequent layers skip.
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

        Execution model:
          - Steps are grouped into topological layers by get_dag_layers.
          - All steps in the same layer are launched concurrently with asyncio.gather.
          - A per-run asyncio.Semaphore(workflow.max_concurrency) limits parallelism.
          - If any step in a layer fails, all steps in subsequent layers are skipped.
          - gather uses return_exceptions=True (wait-all): the full layer finishes
            before failure propagation is checked.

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

        # ── 3. Compute layered execution order ───────────────────────────────
        layers = get_dag_layers(workflow.steps)
        step_map = {s.id: s for s in workflow.steps}

        # ── 4. Set up shared state, trace writer and concurrency semaphore ───
        state = SharedState()
        tracer = TraceWriter(run_dir)
        # Semaphore is created per run to avoid cross-run state leakage.
        sem = asyncio.Semaphore(workflow.max_concurrency)
        # HeartbeatMonitor tracks per-node status in memory.
        monitor = HeartbeatMonitor(str(run_dir))

        # ── 5. Execute layers ─────────────────────────────────────────────────
        succeeded = 0
        failed = 0
        skipped_count = 0
        timed_out_count = 0
        failed_nodes: set[str] = set()   # nodes that raised an exception
        skipped_nodes: set[str] = set()  # nodes marked as skipped
        layer_failed = False             # True after any layer contains a failure

        # Global step index for trace continuity across layers.
        step_index = 0

        for layer in layers:
            if layer_failed:
                # Skip all nodes in this layer and every subsequent layer.
                for step_id in layer:
                    skip_result = AgentResult(output=None, status="skipped")
                    await tracer.write_step(
                        step_index=step_index,
                        step_id=step_id,
                        input_data={},
                        result=skip_result,
                        elapsed_seconds=0.0,
                    )
                    skipped_nodes.add(step_id)
                    skipped_count += 1
                    step_index += 1
                    console.print(f"[yellow]SKIPPED[/yellow]  {step_id}")
                continue

            # Run all nodes in this layer concurrently.
            results = await self._run_layer(
                layer=layer,
                step_map=step_map,
                state=state,
                tracer=tracer,
                workflow_dir=workflow_dir,
                sem=sem,
                skipped_nodes=skipped_nodes,
                step_index_start=step_index,
                workflow=workflow,
                monitor=monitor,
            )

            # Process results: each entry is (step_id, AgentResult | Exception, elapsed).
            layer_has_failure = False
            # Collect successful outputs to write after the gather (avoid race).
            pending_writes: list[tuple[str, Any]] = []

            for step_id, result_or_exc, elapsed in results:
                if isinstance(result_or_exc, BaseException):
                    # Step raised — record as failed.
                    error_result = AgentResult(
                        output=None,
                        status="failed",
                        error=f"Step '{step_id}' raised an exception: {result_or_exc!r}",
                    )
                    await tracer.write_step(
                        step_index=step_index,
                        step_id=step_id,
                        input_data={},
                        result=error_result,
                        elapsed_seconds=elapsed,
                    )
                    failed_nodes.add(step_id)
                    skipped_nodes.add(step_id)  # treat failed as "done but failed"
                    failed += 1
                    layer_has_failure = True
                    console.print(
                        f"[red]FAILED  [/red] {step_id}  [dim]({elapsed:.3f}s)[/dim]"
                    )
                elif (
                    isinstance(result_or_exc, AgentResult)
                    and result_or_exc.status == "timeout"
                ):
                    # Step timed out — apply on_timeout policy.
                    on_timeout = workflow.on_timeout
                    console.print(
                        f"[bold red]TIMEOUT [/bold red] {step_id}  "
                        f"[dim]({elapsed:.3f}s, policy={on_timeout})[/dim]",
                        file=sys.stderr,
                    )
                    # Write heartbeat_timeout record to run.jsonl.
                    await tracer.write_heartbeat_timeout(
                        step_id=step_id,
                        elapsed_seconds=elapsed,
                        timeout_seconds=result_or_exc.metadata.get("timeout_seconds", 0),
                        on_timeout=on_timeout,
                    )
                    # Write step record with timeout status.
                    await tracer.write_step(
                        step_index=step_index,
                        step_id=step_id,
                        input_data={},
                        result=result_or_exc,
                        elapsed_seconds=elapsed,
                    )
                    timed_out_count += 1
                    if on_timeout == "abort":
                        failed_nodes.add(step_id)
                        skipped_nodes.add(step_id)
                        failed += 1
                        layer_has_failure = True
                    elif on_timeout == "skip":
                        # Dependent steps will be skipped; others continue.
                        skipped_nodes.add(step_id)
                        skipped_count += 1
                    else:  # "continue"
                        # Workflow continues uninterrupted; count as succeeded.
                        succeeded += 1
                elif result_or_exc is None:
                    # Step was skipped inside _run_one (dep-failed propagation).
                    skipped_nodes.add(step_id)
                    skipped_count += 1
                else:
                    # Successful AgentResult.
                    agent_result: AgentResult = result_or_exc
                    if agent_result.output is not None:
                        output_val = (
                            agent_result.output
                            if isinstance(agent_result.output, dict)
                            else {"output": agent_result.output}
                        )
                        pending_writes.append((step_id, output_val))
                    await tracer.write_step(
                        step_index=step_index,
                        step_id=step_id,
                        input_data=self._collect_input_data(step_map[step_id], state),
                        result=agent_result,
                        elapsed_seconds=elapsed,
                    )
                    succeeded += 1
                    console.print(
                        f"[green]OK      [/green] {step_id}  [dim]({elapsed:.3f}s)[/dim]"
                    )
                step_index += 1

            # Write all successful outputs after gather (sequential, no race).
            for step_id, output_val in pending_writes:
                await state.set(step_id, output_val)

            if layer_has_failure:
                layer_failed = True

        # ── 6. Write run summary ─────────────────────────────────────────────
        total_steps = sum(len(layer) for layer in layers)
        total_elapsed = time.perf_counter() - run_start
        monitor_status = monitor.get_status()
        await tracer.write_summary(
            workflow_name=workflow.name,
            total_steps=total_steps,
            succeeded=succeeded,
            failed=failed,
            skipped=skipped_count,
            total_elapsed=total_elapsed,
            timed_out=monitor_status["timed_out"],
        )

        # ── 7. Run post-execution reflection (if enabled) ───────────────────
        if workflow.reflect:
            await self._run_reflector(workflow, run_dir, workflow_dir)

        # ── 8. Display Rich run summary ──────────────────────────────────────
        console.rule("[bold]Run Summary[/bold]")
        console.print(
            f"  Workflow : [cyan]{workflow.name}[/cyan]\n"
            f"  Steps    : {total_steps} total\n"
            f"  [green]Succeeded[/green]: {succeeded}\n"
            f"  [red]Failed   [/red]: {failed}\n"
            f"  [yellow]Skipped  [/yellow]: {skipped_count}\n"
            f"  [bold yellow]Timed out[/bold yellow]: {monitor_status['timed_out']}\n"
            f"  Elapsed  : {total_elapsed:.3f}s\n"
            f"  Traces   : {run_dir}"
        )

        return {
            "workflow_name": workflow.name,
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped_count,
            "timed_out": monitor_status["timed_out"],
            "total_steps": total_steps,
            "total_elapsed": round(total_elapsed, 4),
            "run_dir": str(run_dir),
        }

    async def _run_layer(
        self,
        layer: list[str],
        step_map: dict[str, StepSchema],
        state: SharedState,
        tracer: TraceWriter,
        workflow_dir: str,
        sem: asyncio.Semaphore,
        skipped_nodes: set[str],
        step_index_start: int,
        workflow: WorkflowSchema,
        monitor: HeartbeatMonitor,
    ) -> list[tuple[str, AgentResult | BaseException | None, float]]:
        """Run all nodes in a single DAG layer concurrently.

        Uses asyncio.gather with return_exceptions=True (wait-all semantics):
        all nodes complete before any failure is propagated.

        Args:
            layer:            Sorted list of step ids in this layer.
            step_map:         Mapping from step id to StepSchema.
            state:            Shared workflow state.
            tracer:           Trace writer (not used inside here; writes happen
                              after gather in run() for ordering guarantees).
            workflow_dir:     Workflow directory for agent context.
            sem:              Per-run concurrency semaphore.
            skipped_nodes:    Set of already-skipped/failed step ids.
            step_index_start: Global step index offset for this layer.
            workflow:         Validated WorkflowSchema (provides default_timeout, on_timeout).
            monitor:          HeartbeatMonitor to push on_start/on_complete events.

        Returns:
            List of (step_id, result_or_exception_or_None, elapsed) tuples,
            one per layer node, in the same order as ``layer``.
        """
        async def _run_one(step_id: str) -> tuple[str, AgentResult | BaseException | None, float]:
            step = step_map[step_id]

            # Check if any dependency was skipped or failed → skip this node.
            dep_failed = any(dep in skipped_nodes for dep in step.depends_on)
            if dep_failed:
                skip_result = AgentResult(output=None, status="skipped")
                await tracer.write_step(
                    step_index=step_index_start + layer.index(step_id),
                    step_id=step_id,
                    input_data={},
                    result=skip_result,
                    elapsed_seconds=0.0,
                )
                console.print(f"[yellow]SKIPPED[/yellow]  {step_id}")
                return step_id, None, 0.0

            # Evaluate condition: None → run, True → run, False → skip, error → fail-fast.
            if step.condition is not None:
                cond_result = _evaluate_condition(step.condition, state)
                if not cond_result:
                    skip_result = AgentResult(output=None, status="skipped")
                    await tracer.write_step(
                        step_index=step_index_start + layer.index(step_id),
                        step_id=step_id,
                        input_data={},
                        result=skip_result,
                        elapsed_seconds=0.0,
                    )
                    console.print(f"[yellow]SKIPPED[/yellow]  {step_id}  [dim](condition=False)[/dim]")
                    return step_id, None, 0.0

            # Notify monitor that this step is starting.
            await monitor.on_start(step_id)

            # Acquire semaphore before running the agent.
            # timeout_secs is initialised before the try block so that it is
            # accessible in the asyncio.TimeoutError handler even if the
            # exception is raised inside wait_for.
            timeout_secs: float | None = step.config.get("timeout") or workflow.default_timeout
            async with sem:
                t0 = time.perf_counter()
                try:
                    input_data = self._collect_input_data(step, state)
                    agent_cls = registry.get(step.agent)
                    agent = agent_cls()
                    ctx = AgentContext(
                        step_id=step_id,
                        config=step.config,
                        state=state,
                        workflow_dir=workflow_dir,
                    )
                    if timeout_secs is not None:
                        result: AgentResult = await asyncio.wait_for(
                            agent.run(ctx), timeout=timeout_secs
                        )
                    else:
                        result = await agent.run(ctx)
                    elapsed = time.perf_counter() - t0
                    await monitor.on_complete(step_id, "success", elapsed)
                    return step_id, result, elapsed
                except asyncio.TimeoutError:
                    elapsed = time.perf_counter() - t0
                    timeout_result = AgentResult(
                        output=None,
                        status="timeout",
                        error=f"Step '{step_id}' timed out after {timeout_secs}s",
                        metadata={"timeout_seconds": timeout_secs},
                    )
                    await monitor.on_complete(step_id, "timeout", elapsed)
                    return step_id, timeout_result, elapsed
                except Exception as exc:
                    elapsed = time.perf_counter() - t0
                    await monitor.on_complete(step_id, "failed", elapsed)
                    console.print_exception(show_locals=False)
                    return step_id, exc, elapsed

        tasks = [_run_one(step_id) for step_id in layer]
        raw = await asyncio.gather(*tasks, return_exceptions=True)
        # asyncio.gather with return_exceptions=True should not itself raise.
        # Each inner _run_one already catches exceptions and returns them as values.
        # Cast to the expected type for type checkers.
        return list(raw)  # type: ignore[return-value]

    @staticmethod
    def _collect_input_data(step: StepSchema, state: SharedState) -> dict[str, Any]:
        """Collect upstream step outputs as input_data for a step.

        Args:
            step:  The StepSchema whose depends_on list is consulted.
            state: The current SharedState.

        Returns:
            A dict mapping dependency step ids to their summarised outputs
            (truncated to 200 chars for trace readability).
        """
        input_data: dict[str, Any] = {}
        for dep in step.depends_on:
            raw = state.get_raw(dep)
            if raw is not None:
                input_data[dep] = str(raw)[:200]
        return input_data

    async def _run_reflector(
        self,
        workflow: WorkflowSchema,
        run_dir: Path,
        workflow_dir: str,
    ) -> None:
        """Post-execution hook: run ReflectorAgent if workflow.reflect is True.

        Uses a local import of registry to avoid circular import issues at
        module load time.  All exceptions are caught so that reflection
        failure never affects the main workflow return value.

        Args:
            workflow:     Validated WorkflowSchema (provides reflect_config).
            run_dir:      Path to the current run directory (contains run.jsonl).
            workflow_dir: Workflow directory passed to CapabilitiesManager.
        """
        # Local import avoids potential circular dependency at module level.
        from flowagent.agents.base import AgentContext  # noqa: F401 (already imported at top)

        try:
            agent_cls = registry.get("reflector")
        except KeyError:
            console.print(
                "[yellow]WARNING[/yellow] 'reflector' agent not registered, skipping reflection"
            )
            return

        reflect_cfg: dict[str, Any] = {
            **workflow.reflect_config,
            "run_jsonl": str(run_dir / "run.jsonl"),
            "workflow_dir": workflow_dir,
        }
        ctx = AgentContext(
            step_id="__reflector__",
            config=reflect_cfg,
            state=SharedState(),
            workflow_dir=workflow_dir,
        )
        agent = agent_cls()
        try:
            result = await agent.run(ctx)
            if result.status == "success":
                updated = (
                    result.output.get("updated_sections", []) if result.output else []
                )
                console.print(
                    f"[dim]Reflection complete — updated sections: {updated}[/dim]"
                )
            else:
                console.print(f"[yellow]Reflection failed: {result.error}[/yellow]")
        except Exception as exc:
            # Reflection is best-effort; never fail the main workflow.
            console.print(f"[yellow]Reflection error (non-fatal): {exc}[/yellow]")
