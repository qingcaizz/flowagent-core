"""Project scaffold generator for FlowAgent.

Provides:
    scaffold_project(project_dir, schema, model) — generate a complete project
    skeleton from a WorkflowSchema, including workflow.yaml, prompts/*.j2,
    and config.yaml.

Usage::

    from pathlib import Path
    from flowagent.generator.scaffold import scaffold_project
    from flowagent.core.schema import WorkflowSchema

    scaffold_project(Path("./my_workflow"), schema, model="gpt-4o")
"""

from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from flowagent.core.schema import WorkflowSchema


def scaffold_project(
    project_dir: Path,
    schema: WorkflowSchema,
    model: str = "gpt-4o",
) -> None:
    """Generate a complete project skeleton in *project_dir* from *schema*.

    Creates the following directory structure::

        project_dir/
        ├── workflow.yaml          # workflow definition with ruamel.yaml comments
        ├── prompts/
        │   └── {step_id}.j2       # Jinja2 templates for each agent=llm step
        └── config.yaml            # LLM configuration with api_key placeholder

    Args:
        project_dir: Target directory path. Must NOT already exist; if it does,
                     FileExistsError is raised immediately to prevent silent
                     overwrite of existing work.
        schema:      Validated WorkflowSchema instance (from WorkflowGenerator
                     or load_workflow).
        model:       LLM model name to embed in config.yaml (default: "gpt-4o").

    Raises:
        FileExistsError: If *project_dir* already exists.
    """
    # Guard: refuse to overwrite existing directory
    if project_dir.exists():
        raise FileExistsError(
            f"目录已存在：{project_dir}，请先删除或选择其他名称"
        )

    # Create directory structure
    project_dir.mkdir(parents=True)
    prompts_dir = project_dir / "prompts"
    prompts_dir.mkdir()

    # Set up ruamel.yaml writer (preserves comments, block style)
    yaml_writer = YAML()
    yaml_writer.default_flow_style = False
    yaml_writer.indent(mapping=2, sequence=4, offset=2)

    # ------------------------------------------------------------------
    # Generate workflow.yaml
    # ------------------------------------------------------------------
    data = schema.model_dump(exclude_none=True, exclude_defaults=True)
    workflow_cm = CommentedMap(data)

    # Add end-of-line comments for key fields
    if "name" in workflow_cm:
        workflow_cm.yaml_add_eol_comment("工作流名称", "name")
    if "version" in workflow_cm:
        workflow_cm.yaml_add_eol_comment("配置版本", "version")

    with open(project_dir / "workflow.yaml", "w", encoding="utf-8", newline="\n") as f:
        yaml_writer.dump(workflow_cm, f)

    # ------------------------------------------------------------------
    # Generate prompts/{step_id}.j2 for each agent=llm step
    # ------------------------------------------------------------------
    for step in schema.steps:
        if step.agent != "llm":
            # Only generate prompt templates for LLM steps;
            # rule/notify/etc. agents don't use Jinja2 templates.
            continue

        # Use the prompt from config if available, otherwise use a default template
        default_prompt = f"请处理以下内容：{{{{ input }}}}"
        prompt_content = step.config.get("prompt", default_prompt)

        j2_content = (
            f"# {step.id} — 自动生成的 prompt 模板\n"
            f"# 可在此修改 prompt，使用 {{{{ state.<step_id>.output }}}} 引用前驱步骤输出\n"
            f"\n"
            f"{prompt_content}\n"
        )
        (prompts_dir / f"{step.id}.j2").write_text(j2_content, encoding="utf-8")

    # ------------------------------------------------------------------
    # Generate config.yaml
    # ------------------------------------------------------------------
    config_data = CommentedMap(
        {
            "llm": CommentedMap(
                {
                    "model": model,
                    "api_key": "${OPENAI_API_KEY}",
                    "base_url": "https://api.openai.com/v1",
                }
            )
        }
    )
    config_data["llm"].yaml_add_eol_comment("从环境变量读取，或直接填写", "api_key")
    config_data["llm"].yaml_add_eol_comment("OpenAI 兼容 API 地址", "base_url")

    with open(project_dir / "config.yaml", "w", encoding="utf-8", newline="\n") as f:
        yaml_writer.dump(config_data, f)
