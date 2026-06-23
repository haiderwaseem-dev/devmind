"""Core data models shared across all DevMind modules.

Every AI task flows through the same shape: a Task goes in, a Result
comes out. This uniformity is what makes the evaluator and the
benchmarking system able to treat codegen, review, test-writing, and
doc-writing identically.
"""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class TaskType(str, Enum):
    CODEGEN = "codegen"
    REVIEW = "review"
    TESTWRITER = "testwriter"
    DOCWRITER = "docwriter"


class PromptStrategy(str, Enum):
    """Prompt engineering techniques under evaluation.

    Each module's prompt template library defines a YAML variant for
    every strategy, so the same task can be run through all of them
    and compared apples-to-apples.
    """

    ZERO_SHOT = "zero_shot"
    FEW_SHOT = "few_shot"
    CHAIN_OF_THOUGHT = "chain_of_thought"
    ROLE_PROMPTING = "role_prompting"
    STRUCTURED_OUTPUT = "structured_output"


class Task(BaseModel):
    """A unit of work submitted to any DevMind module."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    type: TaskType
    prompt_strategy: PromptStrategy = PromptStrategy.ZERO_SHOT
    input_text: str
    language: str = "python"
    context: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens

    def cost_usd(self, input_rate: float, output_rate: float) -> float:
        """Cost in USD given per-million-token rates."""
        return (self.input_tokens / 1_000_000) * input_rate + (
            self.output_tokens / 1_000_000
        ) * output_rate


class Result(BaseModel):
    """Output of a single AI task execution, ready for evaluation."""

    task_id: str
    task_type: TaskType
    prompt_strategy: PromptStrategy
    output_text: str
    raw_response: Optional[str] = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    model: str = ""
    timestamp: float = Field(default_factory=time.time)
    error: Optional[str] = None

    @property
    def succeeded(self) -> bool:
        return self.error is None


class EvalScore(BaseModel):
    """Structured evaluation of a single Result.

    Combines an LLM-judged quality score with objective, code-derived
    metrics (does it run, do tests pass) and cost/latency data already
    present on the Result. This is the row that gets written to the
    benchmark database.
    """

    result_task_id: str
    quality_score: Optional[float] = None  # 1-10, LLM-judged
    quality_rationale: Optional[str] = None
    runs_successfully: Optional[bool] = None  # for codegen/testwriter
    tests_passed: Optional[int] = None
    tests_failed: Optional[int] = None
    latency_ms: float = 0.0
    total_tokens: int = 0
    cost_usd: float = 0.0
    pass_rate: Optional[float] = None  # tests_passed / (passed+failed)
