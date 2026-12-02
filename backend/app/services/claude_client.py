"""Thin wrapper around the Anthropic SDK. Only the backend talks to Claude."""

from dataclasses import dataclass
from typing import Any, Protocol

from app.schemas.fit_result import SUBMIT_FIT_RESULT_TOOL

MIN_MAX_TOKENS = 16000


class ClaudeUnavailableError(RuntimeError):
    """Network error, overload, timeout — worth one retry."""


class ClaudeRequestError(RuntimeError):
    """The request itself is wrong (bad model name, too large…) — no retry."""


@dataclass
class ClaudeCall:
    tool_input: dict[str, Any] | None
    tokens_in: int
    tokens_out: int
    stop_reason: str | None


class ClaudeClient(Protocol):
    async def submit_fit(
        self,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
    ) -> ClaudeCall: ...


class AnthropicClaudeClient:
    def __init__(self, api_key: str, timeout: float = 90.0) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=1)

    async def submit_fit(
        self,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
    ) -> ClaudeCall:
        a = self._anthropic
        # `temperature` is no longer sent: anthropic SDK 1.x removed it and current
        # models reject non-default sampling. Forced tool_choice ("tool"/"any") is
        # rejected by current models too, so the system prompt asks for the tool
        # and "auto" lets the model call it. Thinking is always on and counts
        # against max_tokens, hence the floor.
        try:
            msg = await self._client.messages.create(
                model=model,
                system=system,
                max_tokens=max(max_tokens, MIN_MAX_TOKENS),
                tools=[SUBMIT_FIT_RESULT_TOOL],
                tool_choice={"type": "auto"},
                messages=[{"role": "user", "content": content}],
            )
        except (a.APIConnectionError, a.APITimeoutError, a.RateLimitError,
                a.InternalServerError) as exc:
            raise ClaudeUnavailableError(type(exc).__name__) from exc
        except a.APIStatusError as exc:
            if exc.status_code in (529, 503, 502):
                raise ClaudeUnavailableError(f"status {exc.status_code}") from exc
            raise ClaudeRequestError(f"status {exc.status_code}: {exc.message}") from exc

        tool_input = next(
            (
                block.input
                for block in msg.content
                if block.type == "tool_use" and block.name == SUBMIT_FIT_RESULT_TOOL["name"]
            ),
            None,
        )
        return ClaudeCall(
            tool_input=dict(tool_input) if isinstance(tool_input, dict) else None,
            tokens_in=msg.usage.input_tokens,
            tokens_out=msg.usage.output_tokens,
            stop_reason=msg.stop_reason,
        )
