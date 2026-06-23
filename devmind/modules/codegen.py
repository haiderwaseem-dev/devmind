"""Code generation module."""

from devmind.models import TaskType
from devmind.modules.base import BaseModule


class CodeGenModule(BaseModule):
    task_type = TaskType.CODEGEN
    prompt_file = "codegen.yaml"
