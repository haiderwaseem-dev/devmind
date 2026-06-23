"""Unit tests covering logic that doesn't require live API calls:
model validation, prompt template rendering, code-execution checking,
and report aggregation. Run with: pytest
"""

from __future__ import annotations

import pytest

from devmind.evaluator import Evaluator, _strip_fences
from devmind.models import PromptStrategy, Result, Task, TaskType, TokenUsage
from devmind.modules.codegen import CodeGenModule
from devmind.report import summarize_by_strategy


class FakeClient:
    """Stand-in for ClaudeClient so module tests don't hit the network."""

    model = "claude-sonnet-4-6"

    def complete(self, system, user, max_tokens=4096, temperature=0.7):
        return "def foo():\n    return 42\n", TokenUsage(input_tokens=10, output_tokens=5), 123.4

    def cost_usd(self, usage: TokenUsage) -> float:
        return usage.cost_usd(3.00, 15.00)


def test_task_defaults():
    task = Task(type=TaskType.CODEGEN, input_text="write a function")
    assert task.prompt_strategy == PromptStrategy.ZERO_SHOT
    assert task.language == "python"
    assert len(task.id) == 8


def test_token_usage_cost():
    usage = TokenUsage(input_tokens=1_000_000, output_tokens=1_000_000)
    assert usage.cost_usd(3.0, 15.0) == 18.0


def test_codegen_module_renders_all_strategies():
    module = CodeGenModule(client=FakeClient())
    for strategy in PromptStrategy:
        task = Task(type=TaskType.CODEGEN, input_text="a function that adds two numbers",
                    prompt_strategy=strategy)
        result = module.run(task)
        assert result.succeeded
        assert result.output_text


def test_strip_fences():
    fenced = "```python\ndef f():\n    pass\n```"
    assert _strip_fences(fenced) == "def f():\n    pass"


def test_check_runs_valid_code():
    ok, err = Evaluator.check_runs("x = 1 + 1\nassert x == 2\n")
    assert ok is True
    assert err is None


def test_check_runs_invalid_code():
    ok, err = Evaluator.check_runs("this is not valid python(((")
    assert ok is False
    assert err


def test_run_tests_all_pass():
    source = "def add(a, b):\n    return a + b\n"
    tests = (
        "from solution import add\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n"
    )
    passed, failed, err = Evaluator.run_tests(source, tests)
    assert passed == 1
    assert failed == 0


def test_run_tests_with_failure():
    source = "def add(a, b):\n    return a - b\n"  # intentionally wrong
    tests = (
        "from solution import add\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n"
    )
    passed, failed, err = Evaluator.run_tests(source, tests)
    assert failed == 1


def test_summarize_by_strategy_empty():
    assert summarize_by_strategy([]) == []


def test_summarize_by_strategy_aggregates():
    rows = [
        {"prompt_strategy": "zero_shot", "quality_score": 8.0, "latency_ms": 100.0,
         "total_tokens": 50, "cost_usd": 0.001, "error": None},
        {"prompt_strategy": "zero_shot", "quality_score": 6.0, "latency_ms": 200.0,
         "total_tokens": 60, "cost_usd": 0.002, "error": None},
    ]
    summary = summarize_by_strategy(rows)
    assert len(summary) == 1
    assert summary[0]["strategy"] == "zero_shot"
    assert summary[0]["count"] == 2
    assert summary[0]["avg_quality"] == 7.0


def test_evaluator_accepts_separate_judge_client():
    """Evaluator should use judge_client for quality scoring, not client."""
    judge = FakeClient()
    task_client = FakeClient()
    evaluator = Evaluator(client=task_client, judge_client=judge)
    assert evaluator.judge_client is judge
    assert evaluator.client is task_client


def test_evaluator_default_judge_is_haiku():
    """When no judge_client is given, Evaluator defaults to Haiku model."""
    from devmind.client import DEFAULT_JUDGE_MODEL
    assert "haiku" in DEFAULT_JUDGE_MODEL
