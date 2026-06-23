"""Code review module."""

from devmind.models import TaskType
from devmind.modules.base import BaseModule


class ReviewModule(BaseModule):
    task_type = TaskType.REVIEW
    prompt_file = "review.yaml"
