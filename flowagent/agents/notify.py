"""NotifyAgent — Webhook 通知 Agent，支持 Jinja2 payload 模板和失败策略。

NotifyAgent 通过 httpx.AsyncClient 向指定 URL 发送 HTTP POST 请求。
payload 字符串值支持 Jinja2 模板（SandboxedEnvironment），可引用 state 数据。
失败策略通过 on_failure 配置：
  - "warn"（默认）：记录错误到 metadata，返回 success，不中断工作流
  - "fail"：重新抛出异常，引擎层 fail-fast 处理

YAML 配置示例::

    config:
      url: "https://hooks.example.com/webhook"
      payload:
        text: "Result: {{ state.step1.output }}"
      headers:
        Authorization: "Bearer token"
      timeout: 10.0
      on_failure: "warn"

注册名称: "notify"
"""

from __future__ import annotations

from typing import Any

import httpx
from jinja2.sandbox import SandboxedEnvironment

from flowagent.agents.base import AgentContext, AgentResult, BaseAgent
from flowagent.core.registry import register_agent


def _render_payload(
    env: SandboxedEnvironment,
    raw_payload: Any,
    template_ctx: dict[str, Any],
) -> Any:
    """递归渲染 payload 中的 Jinja2 模板字符串。

    只渲染 dict 中的字符串值；非字符串值（数值、列表、嵌套 dict 等）递归处理。

    Args:
        env:          SandboxedEnvironment 实例，用于渲染模板。
        raw_payload:  原始 payload，可以是 dict、list、str 或其他类型。
        template_ctx: Jinja2 模板上下文变量（通常包含 state 对象）。

    Returns:
        渲染后的 payload，结构与输入相同。
    """
    if isinstance(raw_payload, dict):
        return {
            key: _render_payload(env, value, template_ctx)
            for key, value in raw_payload.items()
        }
    if isinstance(raw_payload, list):
        return [_render_payload(env, item, template_ctx) for item in raw_payload]
    if isinstance(raw_payload, str):
        return env.from_string(raw_payload).render(**template_ctx)
    return raw_payload


@register_agent("notify")
class NotifyAgent(BaseAgent):
    """通过 httpx AsyncClient 向 Webhook URL 发送 POST 通知的 Agent。

    payload 支持 Jinja2 SandboxedEnvironment 模板渲染，防止 SSTI 攻击。
    失败策略可选 warn（不中断工作流）或 fail（触发 fail-fast）。
    """

    async def run(self, ctx: AgentContext) -> AgentResult:
        """发送 Webhook 通知，返回状态码或错误信息。

        Args:
            ctx: 包含 step_id、config（含 url、payload、headers、timeout、
                 on_failure）和共享 state 的执行上下文。

        Returns:
            成功时：AgentResult(output={"status_code": ..., "url": ...}, status="success")
            warn 失败时：AgentResult(output={"error": ..., "url": ...}, status="success",
                         metadata={"webhook_failed": True, "error": ...})

        Raises:
            Exception: 若 on_failure == "fail" 且 HTTP 请求失败，重新抛出异常。
        """
        cfg: dict[str, Any] = ctx.config
        url: str = cfg["url"]
        on_failure: str = cfg.get("on_failure", "warn")

        # 渲染 payload 中的 Jinja2 模板
        raw_payload: Any = cfg.get("payload", {})
        env = SandboxedEnvironment()
        template_ctx = {"state": ctx.state}
        payload = _render_payload(env, raw_payload, template_ctx)

        try:
            async with httpx.AsyncClient(timeout=cfg.get("timeout", 10.0)) as client:
                resp = await client.post(
                    url,
                    json=payload,
                    headers=cfg.get("headers", {}),
                )
                resp.raise_for_status()

            return AgentResult(
                output={"status_code": resp.status_code, "url": url},
                status="success",
            )

        except Exception as exc:
            if on_failure == "fail":
                raise
            # on_failure == "warn"：不中断工作流，记录错误到 metadata
            return AgentResult(
                output={"error": str(exc), "url": url},
                status="success",
                metadata={"webhook_failed": True, "error": str(exc)},
            )
