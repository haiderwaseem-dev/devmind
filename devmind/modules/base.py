"""Base class for AI task modules.

All four modules (codegen, review, testwriter, docwriter) follow an
identical shape: load a YAML prompt template for the requested
strategy, fill it in, call Claude, wrap the result. Putting that
shared logic here keeps each module file down to "what's my YAML
filename and my TaskType" — see modules/codegen.py for the thin
subclass.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from devmind.client import ClaudeClient
from devmind.models import PromptStrategy, Result, Task, TaskType

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


class BaseModule:
    task_type: TaskType
    prompt_file: str  # e.g. "codegen.yaml"

    def __init__(self, client: ClaudeClient | None = None):
        self.client = client or ClaudeClient()
        self._templates = self._load_templates()

    def _load_templates(self) -> dict:
        path = PROMPTS_DIR / self.prompt_file
        with open(path, "r") as f:
            return yaml.safe_load(f)

    def _render(self, task: Task) -> tuple[str, str]:
        """Fill the strategy's system/user template with task fields."""
        strategy_key = task.prompt_strategy.value
        if strategy_key not in self._templates:
            raise ValueError(
                f"No '{strategy_key}' template in {self.prompt_file}. "
                f"Available: {list(self._templates.keys())}"
            )
        tmpl = self._templates[strategy_key]
        system = tmpl["system"].format(language=task.language, input=task.input_text)
        user = tmpl["user"].format(language=task.language, input=task.input_text)
        if task.context:
            user = f"{user}\n\nAdditional context:\n{task.context}"
        return system, user

    def run(self, task: Task) -> Result:
        """Execute the task and return a Result. Never raises — API or
        template errors are captured into Result.error so a batch
        benchmark run can continue past individual failures.
        """
        try:
            system, user = self._render(task)
            text, usage, latency_ms = self.client.complete(system, user)
            return Result(
                task_id=task.id,
                task_type=self.task_type,
                prompt_strategy=task.prompt_strategy,
                output_text=text,
                usage=usage,
                latency_ms=latency_ms,
                model=self.client.model,
            )
        except Exception as exc:  # noqa: BLE001 - intentionally broad, see docstring
            return Result(
                task_id=task.id,
                task_type=self.task_type,
                prompt_strategy=task.prompt_strategy,
                output_text="",
                error=str(exc),
                model=self.client.model,
            )
