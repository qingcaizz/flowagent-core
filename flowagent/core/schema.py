"""Pydantic v2 workflow schema definitions for FlowAgent.

Provides:
    WorkflowSchema  — top-level workflow configuration model
    StepSchema      — individual step configuration model
    load_workflow   — load and validate a workflow.yaml file
    format_validation_error — convert ValidationError to human-readable string
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class StepSchema(BaseModel):
    """Schema for a single workflow step.

    Fields:
        id          — unique step identifier
        agent       — registered agent type name
        depends_on  — list of step ids this step depends on (default: empty)
        prompt      — relative path to prompt template file (optional)
        condition   — optional condition expression; if set, step is skipped when
                      the expression evaluates to False (evaluation implemented in
                      02-04 ConditionEvaluator; currently reserved)
        config      — inline step configuration dict (model, temperature, etc.)
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    agent: str
    depends_on: list[str] = Field(default_factory=list)
    prompt: str | None = None
    condition: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowSchema(BaseModel):
    """Schema for a complete workflow definition.

    Fields:
        name             — human-readable workflow name
        version          — workflow config version string (default: "1.0")
        schema_version   — reserved for future schema migration (default: "1")
        max_concurrency  — global upper bound on concurrent step execution
                           (default: 10, enforced via asyncio.Semaphore in DAGEngine)
        default_timeout  — global per-step timeout in seconds (default: 30.0, None = no timeout).
                           Individual steps can override via step.config['timeout'].
        on_timeout       — strategy when a step times out:
                           "abort"    — treat timeout as failure; subsequent layers skip (fail-fast)
                           "skip"     — mark step as skipped; dependent steps skip; others continue
                           "continue" — mark step as timed_out; workflow continues uninterrupted
        reflect          — if True, automatically run ReflectorAgent after workflow completes
                           (reserved for Phase 03 reflection; default: False)
        reflect_config   — LLM configuration passed to ReflectorAgent (default: empty dict).
                           Example keys: model, api_key, base_url.
                           Only used when reflect=True.
        steps            — ordered list of workflow steps
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    version: str = "1.0"
    schema_version: str = "1"
    max_concurrency: int = 10
    default_timeout: float | None = 30.0
    on_timeout: Literal["abort", "skip", "continue"] = "continue"
    reflect: bool = False
    reflect_config: dict[str, Any] = Field(default_factory=dict)
    steps: list[StepSchema]

    @model_validator(mode="after")
    def validate_unique_step_ids(self) -> "WorkflowSchema":
        """Ensure all step ids are unique within the workflow."""
        seen: set[str] = set()
        for step in self.steps:
            if step.id in seen:
                raise ValueError(
                    f"Duplicate step id '{step.id}' — each step must have a unique id"
                )
            seen.add(step.id)
        return self

    @model_validator(mode="after")
    def validate_depends_on_references(self) -> "WorkflowSchema":
        """Ensure all depends_on references point to existing step ids."""
        step_ids = {s.id for s in self.steps}
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in step_ids:
                    raise ValueError(
                        f"Step '{step.id}' depends_on unknown step '{dep}' "
                        f"— available ids: {sorted(step_ids)}"
                    )
        return self


def format_validation_error(e: ValidationError) -> str:
    """Convert a Pydantic ValidationError to a human-readable string.

    Output format:
        workflow.yaml 配置错误（共 N 处）：
          - field.path: error message (收到: <value>)

    Args:
        e: The ValidationError raised by Pydantic model validation.

    Returns:
        A formatted, human-readable error string with location information.
    """
    error_count = e.error_count()
    lines = [f"workflow.yaml 配置错误（共 {error_count} 处）："]
    for err in e.errors():
        loc_parts = [str(x) for x in err["loc"]]
        loc = ".".join(loc_parts) if loc_parts else "(root)"
        msg = err["msg"]
        input_val = err.get("input", "<unknown>")
        lines.append(f"  - {loc}: {msg} (收到: {input_val!r})")
    return "\n".join(lines)


def load_workflow(yaml_path: str) -> WorkflowSchema:
    """Load and validate a workflow.yaml file.

    Reads the YAML file, parses it with yaml.safe_load, then validates
    the resulting dict against WorkflowSchema. On validation failure,
    raises a ValueError with a human-readable error message.

    Args:
        yaml_path: Path to the workflow.yaml file.

    Returns:
        A validated WorkflowSchema instance.

    Raises:
        FileNotFoundError: If the yaml_path does not exist.
        ValueError: If the YAML content fails schema validation.
    """
    path = Path(yaml_path)
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    try:
        return WorkflowSchema.model_validate(raw)
    except ValidationError as e:
        raise ValueError(format_validation_error(e)) from e
