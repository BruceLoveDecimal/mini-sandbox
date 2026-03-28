from abc import ABC, abstractmethod
from pathlib import Path

from core.models import RuntimeResult, TaskRequest


class Runtime(ABC):
    @abstractmethod
    def run(self, request: TaskRequest, job_dir: Path) -> RuntimeResult:
        raise NotImplementedError
