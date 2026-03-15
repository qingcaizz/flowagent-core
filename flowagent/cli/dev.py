"""FlowAgent CLI — dev command (CLI-04).

Implements `flowagent dev <workflow.yaml>`: watches the YAML file for changes
and hot-reloads it in real time.  Does **not** execute the workflow — only
monitors and reloads.

Windows note: signal handlers via loop.add_signal_handler() are unsupported on
Windows.  KeyboardInterrupt is caught in dev_command() instead.
"""

import asyncio
from pathlib import Path

import typer
from rich.console import Console

console = Console()


async def _dev_loop(yaml_path: str) -> None:
    """Main async monitoring loop for the dev command.

    Waits for file-change signals from the watchdog FileWatcher, triggers a
    reload, and prints the result to the console.  Runs until cancelled.

    Args:
        yaml_path: Path to the workflow.yaml file to monitor.
    """
    # Lazy import keeps CLI startup fast (avoids loading watchdog/ruamel at --help)
    from flowagent.hotreload.watcher import HotReloadConfig, FileWatcher

    config = HotReloadConfig(yaml_path)
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    watcher = FileWatcher(yaml_path, loop, queue)
    watcher.start()

    schema = config.get_schema()
    console.print(f"[bold cyan]flowagent dev 监控:[/bold cyan] {yaml_path}")
    console.print(
        f"[green]已加载[/green] {schema.name}（{len(schema.steps)} 步骤）"
    )
    console.print("[dim]修改 workflow.yaml 后自动重新加载，Ctrl+C 退出[/dim]")

    try:
        while True:
            try:
                await asyncio.wait_for(queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            changed = config.reload()
            schema = config.get_schema()
            if changed:
                console.print(
                    f"[yellow]RELOADED[/yellow] {schema.name}（{len(schema.steps)} 步骤）"
                )
            else:
                console.print("[dim]文件变更但内容相同，跳过重载[/dim]")
    finally:
        watcher.stop()


def dev_command(
    workflow: str = typer.Argument(..., help="workflow.yaml 文件路径"),
) -> None:
    """开发模式：监控 workflow.yaml 变更并实时重新加载（热加载）"""
    yaml_path = Path(workflow)
    if not yaml_path.exists():
        console.print(
            f"[red]文件不存在：{workflow}[/red]"
        )
        raise typer.Exit(code=1)

    try:
        asyncio.run(_dev_loop(str(yaml_path)))
    except KeyboardInterrupt:
        console.print("[dim]dev 模式已退出[/dim]")
