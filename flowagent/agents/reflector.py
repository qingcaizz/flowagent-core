"""ReflectorAgent — post-execution hook agent for workflow self-reflection.

**IMPORTANT**: ReflectorAgent must NOT appear in user workflow.yaml steps.
It is automatically invoked by DAGEngine after workflow completion when
``reflect: true`` is set in the workflow configuration.

Registered as "reflector" in the agent registry.

Reads the current run's run.jsonl execution trace, calls an LLM to analyse
the execution chain, and atomically updates .flowagent/capabilities.md with
the analysis results split across named sections.

Configuration keys (injected by DAGEngine._run_reflector, not user-configured):
    run_jsonl     (str, required) — path to the run.jsonl file for this run
    workflow_dir  (str, required) — workflow directory (used by CapabilitiesManager)
    model         (str, required) — LLM model identifier (from workflow.reflect_config)
    api_key       (str, optional) — API key; falls back to OPENAI_API_KEY env var
    base_url      (str, optional) — override API base URL for compatible providers
    prompt        (str, optional) — override the default analysis prompt template
"""

from __future__ import annotations

import os
import re
from typing import Any

import aiofiles

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent
from flowagent.memory.capabilities import CapabilitiesManager

_DEFAULT_PROMPT_TEMPLATE = """\
你是一个工作流分析助手。以下是本次工作流执行的链路摘要：
{execution_summary}

请分析执行模式，提取关键洞察，输出以下格式（每个区域 2-4 句话）：
=== Execution Patterns ===
[描述节点执行顺序、并行度、依赖关系等模式]

=== Performance Insights ===
[描述耗时分布、超时情况、瓶颈节点]

=== Reliability Notes ===
[描述失败、跳过、超时节点及原因]"""


def _parse_sections(analysis: str) -> dict[str, str]:
    """Parse LLM output into a dict of {section_name: section_content}.

    Splits on ``=== Section Name ===`` delimiters.  Sections with empty
    content are excluded from the result.

    Args:
        analysis: Raw LLM output string.

    Returns:
        A dict mapping section names (stripped) to their content (stripped).
    """
    parts = re.split(r"===\s*(.+?)\s*===", analysis)
    # parts[0] is the prefix text (before first ===); then alternating name/content
    sections: dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        section_name = parts[i].strip()
        section_content = parts[i + 1].strip()
        if section_name and section_content:
            sections[section_name] = section_content
    return sections


@register_agent("reflector")
class ReflectorAgent(BaseAgent):
    """Post-execution hook agent that analyses a workflow run and updates capabilities.md.

    Reads run.jsonl (skipping the summary line), builds an execution summary,
    calls an OpenAI-compatible LLM, parses the ``=== Section ===`` formatted
    response, and writes each section to .flowagent/capabilities.md via
    CapabilitiesManager.update_section().

    Reflection is best-effort: any failure (missing run.jsonl, LLM error,
    write error) returns a "failed" AgentResult instead of raising an exception,
    so the main workflow return value is never affected.
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        """Execute reflection: read trace → analyse → update capabilities.

        Args:
            ctx: Execution context.  Expected config keys: run_jsonl, workflow_dir,
                 model, api_key (optional), base_url (optional), prompt (optional).

        Returns:
            AgentResult with:
              - output: {"updated_sections": [list of section names written]}
              - status: "success" | "failed"
              - error: error message string if failed
        """
        cfg: dict[str, Any] = ctx.config

        # ── 1. Read run.jsonl ─────────────────────────────────────────────────
        run_jsonl_path: str = cfg.get("run_jsonl", "")
        if not run_jsonl_path:
            return AgentResult(
                output=None,
                status="failed",
                error="ReflectorAgent: 'run_jsonl' not provided in config",
            )

        try:
            async with aiofiles.open(run_jsonl_path, encoding="utf-8") as f:
                raw_lines = await f.readlines()
        except FileNotFoundError:
            return AgentResult(
                output=None,
                status="failed",
                error=f"ReflectorAgent: run.jsonl not found at '{run_jsonl_path}'",
            )
        except Exception as exc:
            return AgentResult(
                output=None,
                status="failed",
                error=f"ReflectorAgent: failed to read run.jsonl — {exc!r}",
            )

        # ── 2. Parse trace lines (exclude type='summary') ────────────────────
        import json

        step_records: list[dict[str, Any]] = []
        for line in raw_lines:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("type") == "summary":
                continue
            step_records.append(record)

        if not step_records:
            return AgentResult(
                output=None,
                status="failed",
                error="ReflectorAgent: no step records found in run.jsonl",
            )

        # ── 3. Build execution summary text ──────────────────────────────────
        summary_lines: list[str] = []
        for rec in step_records:
            step_id = rec.get("step_id", "?")
            status = rec.get("status", "?")
            elapsed = rec.get("elapsed_seconds")
            error = rec.get("error")
            line_parts = [f"step={step_id}", f"status={status}"]
            if elapsed is not None:
                line_parts.append(f"elapsed={elapsed:.3f}s")
            if error:
                line_parts.append(f"error={error!r}")
            summary_lines.append(", ".join(line_parts))

        execution_summary = "\n".join(summary_lines)

        # ── 4. Build analysis prompt ──────────────────────────────────────────
        prompt_template = cfg.get("prompt", _DEFAULT_PROMPT_TEMPLATE)
        prompt = prompt_template.format(execution_summary=execution_summary)

        # ── 5. Call LLM ───────────────────────────────────────────────────────
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(
                api_key=cfg.get("api_key") or os.environ.get("OPENAI_API_KEY", "placeholder"),
                base_url=cfg.get("base_url"),
            )
            response = await client.chat.completions.create(
                model=cfg["model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            analysis: str = response.choices[0].message.content or ""
        except Exception as exc:
            return AgentResult(
                output=None,
                status="failed",
                error=f"ReflectorAgent: LLM call failed — {exc!r}",
            )

        # ── 6. Parse LLM output into sections ────────────────────────────────
        sections = _parse_sections(analysis)
        if not sections:
            return AgentResult(
                output=None,
                status="failed",
                error=(
                    "ReflectorAgent: LLM output contained no '=== Section ===' "
                    f"markers — raw output: {analysis[:200]!r}"
                ),
            )

        # ── 7. Atomically write each section to capabilities.md ──────────────
        workflow_dir = cfg.get("workflow_dir", ".")
        capabilities = CapabilitiesManager(workflow_dir)
        updated_sections: list[str] = []

        try:
            for section_name, section_content in sections.items():
                capabilities.update_section(section_name, section_content)
                updated_sections.append(section_name)
        except Exception as exc:
            return AgentResult(
                output=None,
                status="failed",
                error=f"ReflectorAgent: failed to write capabilities.md — {exc!r}",
            )

        return AgentResult(
            output={"updated_sections": updated_sections},
            status="success",
        )
