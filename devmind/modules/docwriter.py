"""Documentation-writing module."""

from devmind.models import TaskType
from devmind.modules.base import BaseModule


class DocWriterModule(BaseModule):
    task_type = TaskType.DOCWRITER
    prompt_file = "docwriter.yaml"
