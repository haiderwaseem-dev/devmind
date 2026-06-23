"""Thin wrapper around the Anthropic API that captures everything the
evaluator needs: latency, token usage, and the raw response, every
single call, with no exceptions.
"""

from __future__ import annotations

import os
import time
from typing import Optional

from anthropic import Anthropic
from dotenv import load_dotenv

from devmind.models import TokenUsage

load_dotenv()

DEFAULT_MODEL = os.environ.get("DEVMIND_MODEL", "claude-sonnet-4-6")
DEFAULT_JUDGE_MODEL = os.environ.get("DEVMIND_JUDGE_MODEL", "claude-haiku-4-5-20251001")

# Per-million-token pricing, USD. Update if Anthropic's pricing changes.
PRICING = {
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-opus-4-7": {"input": 15.00, "output": 75.00},
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
}


class ClaudeClient:
    """Wraps anthropic.Anthropic to standardize timing + usage capture."""

    def __init__(self, model: str = DEFAULT_MODEL, api_key: Optional[str] = None):
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Copy .env.example to .env and "
                "add your key, or export it in your shell."
            )
        self.model = model
        self._client = Anthropic(api_key=key)

    def complete(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ) -> tuple[str, TokenUsage, float]:
        """Run a single completion. Returns (text, usage, latency_ms).

        Raises on API failure — callers (the modules) are responsible
        for catching and wrapping into a Result with `error` set, so a
        single failed call doesn't crash a whole benchmark run.
        """
        start = time.perf_counter()
        response = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user_message}],
        )
        latency_ms = (time.perf_counter() - start) * 1000

        text_parts = [block.text for block in response.content if block.type == "text"]
        text = "\n".join(text_parts)

        usage = TokenUsage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return text, usage, latency_ms

    def cost_usd(self, usage: TokenUsage) -> float:
        rates = PRICING.get(self.model, {"input": 3.00, "output": 15.00})
        return usage.cost_usd(rates["input"], rates["output"])
