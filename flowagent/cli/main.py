"""FlowAgent CLI — Typer-based command-line interface.

Three sub-commands:
  new       — interactive wizard: NL description → workflow project skeleton
  run       — execute a workflow.yaml file via DAGEngine
  validate  — validate a workflow.yaml file (schema check only, no LLM)

Windows asyncio compatibility is established at module import time so that
``asyncio.run()`` works correctly on Windows under Python 3.10+.
"""

import sys
import asyncio

# ── Windows asyncio compatibility ────────────────────────────────────────────
# Must be set before any asyncio.run() call.  SelectorEventLoop is required
# for subprocess support on Windows; ProactorEventLoop (the new default) is
# incompatible with some third-party libraries.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# ── Standard imports ──────────────────────────────────────────────────────────
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# ── App + console initialisation ─────────────────────────────────────────────
app = typer.Typer(
    name="flowagent",
    help="FlowAgent — YAML 驱动的多 Agent 工作流引擎",
    no_args_is_help=True,
)
console = Console()


# ── new command (CLI-01) ──────────────────────────────────────────────────────

@app.command()
def new() -> None:
    """交互式引导创建工作流项目（自然语言 → workflow.yaml）"""
    console.print(Panel("[bold cyan]FlowAgent 工作流生成向导[/bold cyan]", expand=False))

    name: str = typer.prompt("项目名称（将作为目录名）")
    description: str = typer.prompt("用自然语言描述你的工作流")
    model: str = typer.prompt("使用的 LLM 模型", default="gpt-4o")
    api_key: str = typer.prompt(
        "API Key（留空使用环境变量 OPENAI_API_KEY）",
        default="",
        show_default=False,
    )
    base_url: str = typer.prompt(
        "API Base URL（留空使用默认）",
        default="",
        show_default=False,
    )

    # Empty string → None (use env var / library default)
    resolved_api_key: str | None = api_key or None
    resolved_base_url: str | None = base_url or None

    confirmed = typer.confirm(f"\n确认创建项目 '{name}'？", default=True)
    if not confirmed:
        raise typer.Abort()

    project_dir = Path(name)

    # Delayed import: avoids triggering openai initialisation on --help
    from flowagent.generator.generator import WorkflowGenerator
    from flowagent.generator.scaffold import scaffold_project

    try:
        with console.status("[bold green]正在调用 LLM 生成工作流配置..."):
            generator = WorkflowGenerator(
                model=model,
                api_key=resolved_api_key,
                base_url=resolved_base_url,
            )
            schema = asyncio.run(generator.generate(description))

        scaffold_project(project_dir, schema, model=model)

        # Success summary table
        table = Table(show_header=False, box=None)
        table.add_row("[green]✓[/green]", f"workflow.yaml ({len(schema.steps)} 个步骤)")
        table.add_row("[green]✓[/green]", "prompts/  (Jinja2 prompt 模板)")
        table.add_row("[green]✓[/green]", "config.yaml (LLM 配置)")

        console.print(Panel(
            table,
            title=f"[bold green]项目 '{name}' 创建成功",
            subtitle=f"运行：flowagent run {name}/workflow.yaml",
        ))

    except FileExistsError as e:
        console.print(Panel(str(e), title="[red]目录已存在", border_style="red"))
        raise typer.Exit(code=1)
    except ValueError as e:
        # Generator retries exhausted or schema validation failed
        console.print(Panel(str(e), title="[red]生成失败", border_style="red"))
        raise typer.Exit(code=1)
    except Exception as e:
        console.print(
            Panel(f"{type(e).__name__}: {e}", title="[red]意外错误", border_style="red")
        )
        raise typer.Exit(code=1)


# ── run command (CLI-02) ──────────────────────────────────────────────────────

@app.command()
def run(
    workflow: str = typer.Argument(..., help="workflow.yaml 文件路径"),
) -> None:
    """执行 workflow.yaml 工作流"""
    # Delayed import: keeps --help fast
    from flowagent.core.engine import DAGEngine

    workflow_path = Path(workflow)
    if not workflow_path.exists():
        console.print(
            Panel(f"文件不存在：{workflow}", title="[red]加载失败", border_style="red")
        )
        raise typer.Exit(code=1)

    # DAGEngine accepts a file path string; engine.run() takes no arguments.
    engine = DAGEngine(str(workflow_path))

    with console.status("[bold green]正在执行工作流..."):
        result = asyncio.run(engine.run())

    # Display execution summary dict as a Rich table
    wf_name = result.get("workflow_name", workflow)
    table = Table(title=f"执行完成：{wf_name}", show_header=True)
    table.add_column("指标", style="cyan")
    table.add_column("数值", style="bold")

    failed_count: int = result.get("failed", 0)
    status_color = "green" if failed_count == 0 else "red"

    table.add_row("总步骤", str(result.get("total_steps", "?")))
    table.add_row("[green]成功[/green]", str(result.get("succeeded", 0)))
    table.add_row(f"[{status_color}]失败[/{status_color}]", str(failed_count))
    table.add_row("[yellow]跳过[/yellow]", str(result.get("skipped", 0)))
    table.add_row("耗时(s)", f"{result.get('total_elapsed', 0):.3f}")
    table.add_row("[dim]运行目录[/dim]", str(result.get("run_dir", "")))

    console.print(table)

    # Non-zero exit code when any step failed
    if failed_count > 0:
        raise typer.Exit(code=1)


# ── validate command (CLI-03) ─────────────────────────────────────────────────

@app.command()
def validate(
    workflow: str = typer.Argument(..., help="workflow.yaml 文件路径"),
) -> None:
    """校验 workflow.yaml 配置合法性"""
    from flowagent.core.schema import load_workflow

    try:
        schema = load_workflow(workflow)
        step_count = len(schema.steps)
        llm_steps = sum(1 for s in schema.steps if s.agent == "llm")

        detail = (
            f"[green]名称[/green]：{schema.name}\n"
            f"[green]版本[/green]：{schema.version}\n"
            f"[green]步骤数[/green]：{step_count}（LLM: {llm_steps}）"
        )
        console.print(Panel(
            detail,
            title="[bold green]✓ 验证通过",
            border_style="green",
        ))
    except FileNotFoundError as e:
        console.print(Panel(str(e), title="[red]文件不存在", border_style="red"))
        raise typer.Exit(code=1)
    except ValueError as e:
        console.print(Panel(str(e), title="[red]验证失败", border_style="red"))
        raise typer.Exit(code=1)


# ── dev command (CLI-04) ──────────────────────────────────────────────────────

@app.command()
def dev(
    workflow: str = typer.Argument(..., help="workflow.yaml 文件路径"),
) -> None:
    """开发模式：监控 workflow.yaml 变更并实时重新加载（热加载）"""
    from flowagent.cli.dev import dev_command
    dev_command(workflow=workflow)


# ── entry-point guard ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
