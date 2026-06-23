"""Routes a Task to the correct module based on its TaskType.

This is the single entry point the CLI and dashboard call through —
neither needs to know which module class handles which TaskType.
"""

from __future__ import annotations

from devmind.client import ClaudeClient
from devmind.models import Result, Task, TaskType
from devmind.modules.codegen import CodeGenModule
from devmind.modules.docwriter import DocWriterModule
from devmind.modules.review import ReviewModule
from devmind.modules.testwriter import TestWriterModule


class Orchestrator:
    def __init__(self, client: ClaudeClient | None = None):
        self.client = client or ClaudeClient()
        self._modules = {
            TaskType.CODEGEN: CodeGenModule(self.client),
            TaskType.REVIEW: ReviewModule(self.client),
            TaskType.TESTWRITER: TestWriterModule(self.client),
            TaskType.DOCWRITER: DocWriterModule(self.client),
        }

    def run(self, task: Task) -> Result:
        module = self._modules.get(task.type)
        if module is None:
            return Result(
                task_id=task.id,
                task_type=task.type,
                prompt_strategy=task.prompt_strategy,
                output_text="",
                error=f"No module registered for task type {task.type}",
            )
        return module.run(task)
