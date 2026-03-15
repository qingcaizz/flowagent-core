"""Mermaid DAG visualization for FlowAgent workflows.

Provides generate_mermaid() which converts a WorkflowSchema into a Mermaid
flowchart TD string with optional node status coloring.
"""

from __future__ import annotations

from flowagent.core.schema import WorkflowSchema


def generate_mermaid(
    schema: WorkflowSchema,
    succeeded: set[str] | None = None,
    failed: set[str] | None = None,
    skipped: set[str] | None = None,
) -> str:
    """从 WorkflowSchema 生成 Mermaid flowchart 字符串。

    Args:
        schema:    已验证的工作流 schema。
        succeeded: 成功执行的 step ID 集合。
        failed:    失败的 step ID 集合。
        skipped:   跳过的 step ID 集合。

    Returns:
        可直接嵌入 Markdown 或输出到文件的 Mermaid 字符串。
    """
    succeeded = succeeded or set()
    failed = failed or set()
    skipped = skipped or set()

    lines = ["flowchart TD"]
    lines.append("    classDef success fill:#22c55e,stroke:#16a34a,color:#fff")
    lines.append("    classDef failed  fill:#ef4444,stroke:#dc2626,color:#fff")
    lines.append("    classDef skipped fill:#f59e0b,stroke:#d97706,color:#fff")
    lines.append("    classDef pending fill:#6b7280,stroke:#4b5563,color:#fff")
    lines.append("")

    # Mermaid node ID 不能含连字符（会被解析为边语法），替换为下划线
    def safe_id(step_id: str) -> str:
        return step_id.replace("-", "_")

    for step in schema.steps:
        sid = step.id
        safe = safe_id(sid)
        label = f"{sid}\\n[{step.agent}]"
        lines.append(f'    {safe}["{label}"]')

    lines.append("")

    for step in schema.steps:
        safe = safe_id(step.id)
        for dep in step.depends_on:
            lines.append(f"    {safe_id(dep)} --> {safe}")

    lines.append("")

    for step in schema.steps:
        sid = step.id
        safe = safe_id(sid)
        if sid in failed:
            lines.append(f"    class {safe} failed")
        elif sid in skipped:
            lines.append(f"    class {safe} skipped")
        elif sid in succeeded:
            lines.append(f"    class {safe} success")
        else:
            lines.append(f"    class {safe} pending")

    return "\n".join(lines)
