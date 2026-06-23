"""Test-writing module."""

from devmind.models import TaskType
from devmind.modules.base import BaseModule


class TestWriterModule(BaseModule):
    task_type = TaskType.TESTWRITER
    prompt_file = "testwriter.yaml"
