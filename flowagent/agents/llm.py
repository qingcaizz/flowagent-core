"""LLMAgent — AsyncOpenAI + Jinja2 SandboxedEnvironment agent for FlowAgent.

Provides:
    LLMAgent — registered as "llm" in the global agent registry

Security:
    - Prompt rendering uses Jinja2 SandboxedEnvironment (prevents SSTI attacks)
    - LLM output is cleaned via clean_llm_output before consumption
    - JSON parsing is wrapped in try_parse_json for resilient error handling

Configuration keys (in workflow step config):
    model        (str, required)  — model identifier, e.g. "gpt-4o", "deepseek-chat"
    prompt       (str)            — inline Jinja2 prompt template (mutually exclusive with prompt_file)
    prompt_file  (str)            — path to external .j2 template file relative to workflow_dir
    api_key      (str, optional)  — OpenAI API key; falls back to OPENAI_API_KEY env var
    base_url     (str, optional)  — override API base URL for Zhipu/DeepSeek/etc.
    system_prompt(str, optional)  — optional system message prepended to messages list
    temperature  (float, default=0.7)
    max_retries  (int,   default=3)   — SDK-level retry count
    timeout      (float, default=60.0) — request timeout in seconds
    vars         (dict,  optional)  — extra variables injected into the Jinja2 template

Template variables available in prompts:
    state — the SharedState object (access step results via state.step_id.field)
    **vars — any extra variables from cfg["vars"]
"""

from __future__ import annotations

import os
from typing import Any

from jinja2.sandbox import SandboxedEnvironment
from jinja2 import FileSystemLoader

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent
from flowagent.core.security import clean_llm_output, try_parse_json


@register_agent("llm")
class LLMAgent(BaseAgent):
    """Agent that calls an OpenAI-compatible LLM API.

    Supports both inline prompt templates and external .j2 prompt files.
    Uses Jinja2 SandboxedEnvironment to prevent Server-Side Template Injection.
    LLM output is cleaned (think tags + markdown fences stripped) and optionally
    parsed as JSON before being stored in SharedState.

    Example workflow step config::

        steps:
          - id: generate_summary
            type: llm
            config:
              model: gpt-4o
              prompt: |
                Summarize the following text:
                {{ state.fetch.output }}
              temperature: 0.3
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        """Execute the LLM call and return a structured result.

        Args:
            ctx: Execution context with step_id, config, shared state,
                 and workflow_dir for resolving prompt file paths.

        Returns:
            AgentResult with:
              - output: parsed JSON dict if LLM returned valid JSON,
                        otherwise {"output": cleaned_string}
              - status: "success"
              - raw: original LLM response content
              - metadata: model name and token usage info

        Raises:
            ValueError: if neither "prompt" nor "prompt_file" is in config.
            openai.OpenAIError: on unrecoverable API errors (after max_retries).
        """
        from openai import AsyncOpenAI

        cfg: dict[str, Any] = ctx.config

        # ------------------------------------------------------------------
        # 1. Jinja2 prompt rendering (SEC-01: SandboxedEnvironment for SSTI)
        # ------------------------------------------------------------------
        env = SandboxedEnvironment(
            loader=FileSystemLoader(ctx.workflow_dir),
            keep_trailing_newline=True,
        )

        if "prompt_file" in cfg:
            template = env.get_template(cfg["prompt_file"])
        elif "prompt" in cfg:
            template = env.from_string(cfg["prompt"])
        else:
            raise ValueError(
                f"Step '{ctx.step_id}': LLMAgent requires either 'prompt' "
                "or 'prompt_file' in config, but neither was provided."
            )

        rendered_prompt: str = template.render(
            state=ctx.state,
            **cfg.get("vars", {}),
        )

        # ------------------------------------------------------------------
        # 2. AsyncOpenAI client — created inside run() to avoid event loop
        #    binding issues when the same agent class is reused across loops
        #    (Pitfall 6 from RESEARCH.md).
        # ------------------------------------------------------------------
        client = AsyncOpenAI(
            api_key=cfg.get("api_key") or os.environ.get("OPENAI_API_KEY"),
            base_url=cfg.get("base_url"),  # None uses the default OpenAI endpoint
            max_retries=cfg.get("max_retries", 3),
            timeout=cfg.get("timeout", 60.0),
        )

        # ------------------------------------------------------------------
        # 3. Build messages list
        # ------------------------------------------------------------------
        messages: list[dict[str, str]] = []
        if system_prompt := cfg.get("system_prompt"):
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": rendered_prompt})

        # ------------------------------------------------------------------
        # 4. API call
        # ------------------------------------------------------------------
        response = await client.chat.completions.create(
            model=cfg["model"],
            messages=messages,  # type: ignore[arg-type]
            temperature=cfg.get("temperature", 0.7),
        )

        # ------------------------------------------------------------------
        # 5. Output processing (SEC-03: clean + parse)
        # ------------------------------------------------------------------
        raw_content: str = response.choices[0].message.content or ""
        cleaned: str = clean_llm_output(raw_content)
        parsed, _ = try_parse_json(cleaned)

        # Use parsed dict if JSON, otherwise wrap string in a standard envelope
        output: dict[str, Any] = parsed if isinstance(parsed, dict) else {"output": cleaned}

        # Capture usage metadata (may be None if streaming or provider omits it)
        usage = response.usage
        metadata: dict[str, Any] = {
            "model": response.model,
            "usage": {
                "prompt_tokens": usage.prompt_tokens if usage else None,
                "completion_tokens": usage.completion_tokens if usage else None,
                "total_tokens": usage.total_tokens if usage else None,
            },
        }

        return AgentResult(
            output=output,
            status="success",
            raw=raw_content,
            metadata=metadata,
        )
