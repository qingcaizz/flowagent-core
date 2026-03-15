"""RuleAgent — JSON 规则匹配引擎，无 LLM 的逻辑分支能力。

RuleAgent 按规则列表顺序遍历，对每条规则的 condition 表达式调用 safe_eval
进行求值，第一个返回 truthy 的规则短路返回其 output。若无匹配则返回
default_output（若配置，否则 output=None）。

YAML 配置示例::

    config:
      rules:
        - condition: "state.classify.output == 'high'"
          action: "escalate"
          output: {"priority": "high", "route": "escalate"}
        - condition: "state.classify.score < 0.5"
          action: "reject"
          output: {"priority": "low", "route": "reject"}
      default_output: {"priority": "normal", "route": "continue"}

注册名称: "rule"

Raises:
    ValueError: 当 condition 表达式不在 AST 白名单内时，由 safe_eval 抛出，
                引擎层 fail-fast 处理（与 01-04 锁定决策一致）。
"""

from __future__ import annotations

from typing import Any

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent
from flowagent.core.security import safe_eval


@register_agent("rule")
class RuleAgent(BaseAgent):
    """按规则列表顺序匹配条件，第一个匹配返回对应 output 的 Agent。

    规则匹配基于 safe_eval（AST 白名单评估），不使用 LLM，适合纯逻辑分支场景。
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        """执行规则匹配，返回第一个匹配规则的 output。

        Args:
            ctx: 包含 step_id、config（含 rules 列表）、共享 state 的执行上下文。

        Returns:
            AgentResult，output 为匹配规则的 output 字典，metadata 包含
            matched_condition（匹配的条件表达式或 None）。

        Raises:
            ValueError: 若某条 condition 表达式被 AST 白名单拒绝（unsafe 表达式），
                        由 safe_eval 抛出，不在此捕获（fail-fast）。
        """
        cfg: dict[str, Any] = ctx.config

        # 构建评估上下文：将 SharedState 暴露为 state 变量
        eval_ctx: dict[str, Any] = {"state": ctx.state}

        rules: list[dict[str, Any]] = cfg.get("rules", [])

        for rule in rules:
            condition: str = rule["condition"]
            # safe_eval 抛出 ValueError 时不捕获，让引擎层触发 fail-fast
            matched = safe_eval(condition, eval_ctx)
            if matched:
                # 第一个匹配的规则短路返回
                output = rule.get("output", {"action": rule.get("action", "matched")})
                return AgentResult(
                    output=output,
                    status="success",
                    metadata={"matched_condition": condition},
                )

        # 无匹配：检查 default_output
        default_output = cfg.get("default_output")
        return AgentResult(
            output=default_output,
            status="success",
            metadata={"matched_condition": None},
        )
