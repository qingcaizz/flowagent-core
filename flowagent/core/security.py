"""Security layer for FlowAgent.

This module provides the complete security infrastructure for safe LLM integration:

  SEC-01 (Jinja2 SSTI protection):
      Enforced in LLMAgent via SandboxedEnvironment. Not a standalone function here.

  SEC-02 (AST-based expression evaluation):
      is_safe_expr(expr)  — whitelist-based AST validator
      safe_eval(expr, context) — restricted expression evaluator
      These are added in Phase 2 Plan 04 (conditions).

  SEC-03 (LLM output cleaning):
      clean_llm_output(raw) — strip think tags and markdown fences
      try_parse_json(text)  — resilient JSON parser with error capture

Imports:
    from flowagent.core.security import clean_llm_output, try_parse_json
    from flowagent.core.security import is_safe_expr, safe_eval  # added in 02-04
"""

from __future__ import annotations

import json
import re


# ---------------------------------------------------------------------------
# SEC-03: LLM output cleaning pipeline
# ---------------------------------------------------------------------------


def clean_llm_output(raw: str) -> str:
    """Strip DeepSeek R1 think tags and markdown code fences from LLM output.

    Processing steps (applied in order):
      1. Remove ``<think>...</think>`` blocks (DeepSeek R1 chain-of-thought).
      2. Remove opening markdown code fence: ```[lang]
      3. Remove closing markdown code fence: ```

    Args:
        raw: Raw string content from LLM response.

    Returns:
        Cleaned string with think tags and fences removed, stripped of
        leading/trailing whitespace.

    Example::

        clean_llm_output('<think>reasoning</think>\\n{"result": "ok"}')
        # => '{"result": "ok"}'

        clean_llm_output('```json\\n{"score": 0.9}\\n```')
        # => '{"score": 0.9}'
    """
    # Step 1: Remove <think>...</think> blocks (DeepSeek R1 reasoning traces)
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)

    # Step 2: Remove opening markdown code fence (```lang or ``` alone)
    cleaned = re.sub(r"^```[a-z]*\s*\n?", "", cleaned.strip(), flags=re.MULTILINE)

    # Step 3: Remove closing markdown code fence
    cleaned = re.sub(r"\n?```\s*$", "", cleaned.strip(), flags=re.MULTILINE)

    return cleaned.strip()


def try_parse_json(text: str) -> tuple[dict | None, str | None]:
    """Attempt to parse *text* as JSON, returning a (result, error) tuple.

    This function never raises. It is designed for safe consumption of LLM
    outputs that may or may not be valid JSON.

    Args:
        text: String to attempt to parse as JSON.

    Returns:
        A 2-tuple:
          - On success: ``(parsed_dict, None)``
          - On failure: ``(None, error_message)``

    Example::

        parsed, err = try_parse_json('{"key": "value"}')
        # => ({"key": "value"}, None)

        parsed, err = try_parse_json('not json')
        # => (None, "Expecting value: line 1 column 1 (char 0)")
    """
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result, None
        # JSON parsed but not a dict (e.g. a list or scalar) — treat as non-dict output
        return result, None  # type: ignore[return-value]
    except json.JSONDecodeError as exc:
        return None, str(exc)
