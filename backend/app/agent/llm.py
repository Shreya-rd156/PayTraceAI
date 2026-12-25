"""Talks to the language model through one small function: chat.

RealLLM works with any provider that offers an OpenAI-compatible API.
MockLLM, in mock_llm.py, is free and always gives the same answers.
"""

import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol

from openai import OpenAI

from app.config import settings


@dataclass
class Reply:
    message: dict[str, Any]
    tokens: int
    cost_micro_usd: int


class LLM(Protocol):
    name: str

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        must_submit: bool,
    ) -> Reply: ...


def cost_of(input_tokens: int, output_tokens: int) -> int:
    """Work out the cost in micro-dollars, rounded up."""
    total = (
        input_tokens * settings.llm_input_price
        + output_tokens * settings.llm_output_price
    )
    return -(-total // 1_000_000)


class Pacer:
    """Spreads requests out, so we stay under the provider's limit per minute."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.next_start = 0.0
        self.total_waited = 0.0

    def wait(self) -> None:
        if settings.llm_requests_per_minute == 0:
            return
        gap = 60 / settings.llm_requests_per_minute
        # Reserve a time slot first, then sleep without blocking other threads.
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_start)
            self.next_start = start + gap
            self.total_waited += start - now
        time.sleep(start - now)


# Shared by every investigation in this program.
pacer = Pacer()


class RealLLM:
    def __init__(self) -> None:
        self.name = settings.llm_model
        # The library handles the timeout, and retries failed calls with a pause.
        self.client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        must_submit: bool,
    ) -> Reply:
        choice: Any = "auto"
        if must_submit:
            choice = {"type": "function", "function": {"name": "submit_finding"}}

        request: Any = {
            "model": self.name,
            "messages": messages,
            "tools": tools,
            "tool_choice": choice,
            "max_completion_tokens": 4_000,
        }
        pacer.wait()
        response = self.client.chat.completions.create(**request)
        answer = response.choices[0].message.model_dump(exclude_none=True)

        # Keep only the fields that every provider accepts back.
        message: dict[str, Any] = {
            "role": "assistant",
            "content": answer.get("content") or "",
        }
        if answer.get("tool_calls"):
            message["tool_calls"] = answer["tool_calls"]

        usage = response.usage
        input_tokens = usage.prompt_tokens if usage else 0
        # Some providers count hidden reasoning only in the total.
        output_tokens = usage.total_tokens - input_tokens if usage else 0
        return Reply(
            message=message,
            tokens=input_tokens + output_tokens,
            cost_micro_usd=cost_of(input_tokens, output_tokens),
        )


def get_llm() -> LLM:
    if settings.llm_provider == "real":
        return RealLLM()
    from app.agent.mock_llm import MockLLM

    return MockLLM()
