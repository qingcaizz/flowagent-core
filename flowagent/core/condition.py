"""Condition evaluation interface for FlowAgent engine.

Provides a thin engine-level wrapper around the AST whitelist evaluator
(SEC-02) in security.py. This separation allows RuleAgent and other
components to reuse ``safe_eval`` directly while the engine uses the
higher-level ``evaluate_condition`` interface.

Exports:
    evaluate_condition -- evaluate a condition expression against SharedState

Example::

    from flowagent.core.condition import evaluate_condition
    from flowagent.core.state import SharedState

    state = SharedState()
    await state.set('classify', {'output': 'high', 'score': 0.9})

    result = evaluate_condition("state.classify.output == 'high'", state)
    # => True

    result = evaluate_condition("state.classify.score < 0.5", state)
    # => False
"""

from __future__ import annotations

from flowagent.core.security import safe_eval
from flowagent.core.state import SharedState


def evaluate_condition(expr: str, state: SharedState) -> bool:
    """Evaluate a condition expression against the current SharedState.

    Builds an evaluation context of ``{"state": state}`` and delegates to
    :func:`~flowagent.core.security.safe_eval` for AST-whitelist-validated
    execution.

    Errors are intentionally **not** caught here — they propagate to the
    engine layer as fail-fast signals:

    - ``ValueError`` — expression failed whitelist validation (unsafe expr)
    - ``AttributeError`` — expression referenced a non-existent state field

    Args:
        expr:  Python expression string, e.g. ``"state.step1.output == 'ok'"``.
        state: Current :class:`~flowagent.core.state.SharedState` instance.

    Returns:
        ``True`` if the condition is met, ``False`` otherwise.

    Raises:
        ValueError: If *expr* contains blocked constructs (via ``safe_eval``).
        AttributeError: If *expr* references a state field that does not exist.

    Example::

        evaluate_condition("state.classify.score > 0.5", state)
        # => True  (if score is 0.9)

        evaluate_condition("state.classify.output == 'low'", state)
        # => False  (if output is 'high')
    """
    context = {"state": state}
    result = safe_eval(expr, context)
    return bool(result)
