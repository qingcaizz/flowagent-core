"""WorkflowGenerator: natural language → WorkflowSchema via LLM.

Provides:
    WorkflowGenerator  — async generator class with error-feedback retry

Usage::

    gen = WorkflowGenerator(model="gpt-4o", api_key="sk-...")
    schema = await gen.generate("先摘要文章，再翻译成英文")
    # schema is a validated WorkflowSchema instance
"""

from __future__ import annotations

import yaml
from openai import AsyncOpenAI
from pydantic import ValidationError

from flowagent.core.schema import WorkflowSchema, format_validation_error
from flowagent.core.security import clean_llm_output
from flowagent.generator.prompts import build_system_prompt


class WorkflowGenerator:
    """Generate WorkflowSchema from natural language descriptions using LLM.

    Implements an error-feedback retry loop: if the LLM output fails YAML
    parsing or Pydantic validation, the error is appended back to the
    conversation and the LLM is asked to correct it. This repeats up to
    MAX_RETRIES times before raising ValueError.

    Args:
        model:       OpenAI model name (default: "gpt-4o").
        api_key:     OpenAI API key. If None, uses OPENAI_API_KEY env var.
        base_url:    Custom API base URL (e.g. for Azure or local proxies).
        temperature: Sampling temperature (default: 0.2 for determinism).

    Example::

        import asyncio
        gen = WorkflowGenerator(model="gpt-4o")
        schema = asyncio.run(gen.generate("并行分析情感和关键词，最后汇总"))
    """

    MAX_RETRIES: int = 3

    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.2,
    ) -> None:
        # Store config; do NOT create AsyncOpenAI client here.
        # Client is created inside generate() to avoid event loop binding issues
        # (same pattern as LLMAgent — see Decision 02-02).
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.temperature = temperature

    async def generate(self, description: str) -> WorkflowSchema:
        """Generate a validated WorkflowSchema from a natural language description.

        Args:
            description: Natural language description of the desired workflow,
                         e.g. "先摘要文章，再将摘要翻译成英文".

        Returns:
            A validated WorkflowSchema instance.

        Raises:
            ValueError: If after MAX_RETRIES attempts the LLM still produces
                        invalid YAML or schema that fails Pydantic validation.
        """
        # Create client inside generate() — avoids event loop binding problems
        # when generate() is called from different event loops (e.g. tests).
        client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )

        messages: list[dict[str, str]] = [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": description},
        ]

        last_error: str = ""

        for attempt in range(self.MAX_RETRIES):
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self.temperature,
            )
            raw: str = response.choices[0].message.content or ""
            cleaned: str = clean_llm_output(raw)

            try:
                data = yaml.safe_load(cleaned)
                return WorkflowSchema.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                if isinstance(exc, ValidationError):
                    last_error = format_validation_error(exc)
                else:
                    last_error = str(exc)

                # Append assistant's bad attempt and error feedback to conversation
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"上面的 YAML 有以下错误，请修正：\n{last_error}\n"
                            "只输出修正后的 YAML，不加任何说明。"
                        ),
                    }
                )

        raise ValueError(
            f"经过 {self.MAX_RETRIES} 次重试仍无法生成合法配置。"
            f"最后一次错误：\n{last_error}"
        )
