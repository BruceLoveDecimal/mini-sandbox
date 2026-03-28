import json
import uuid
from pathlib import Path
from typing import Dict

from core.models import RuntimeResult, SandboxConfig, TaskRecord, TaskRequest, utc_now_iso
from core.policy import SandboxPolicy
from runtime.base import Runtime


class CommandDispatchOrchestrator:
    def __init__(self, config: SandboxConfig, runtime: Runtime, policy: SandboxPolicy) -> None:
        self.config = config
        self.runtime = runtime
        self.policy = policy
        self.jobs_root = self.config.workspace_root / "jobs"
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        self._tasks: Dict[str, TaskRecord] = {}

    def submit(self, request: TaskRequest) -> TaskRecord:
        self.policy.validate_command(request)
        task_id = uuid.uuid4().hex
        job_dir = self.jobs_root / task_id
        job_dir.mkdir(parents=True, exist_ok=True)

        record = TaskRecord(
            task_id=task_id,
            status="running",
            request=request,
            runtime=self.config.runtime_backend,
            job_dir=str(job_dir),
        )
        self._tasks[task_id] = record
        self._persist_task(record)

        try:
            runtime_result = self.runtime.run(request=request, job_dir=job_dir)
            record.result = runtime_result
            record.status = "succeeded" if runtime_result.exit_code == 0 else "failed"
        except Exception as exc:  # noqa: BLE001
            record.status = "failed"
            record.error = str(exc)
        finally:
            record.updated_at = utc_now_iso()
            self._persist_task(record)

        return record

    def get_task(self, task_id: str) -> TaskRecord:
        if task_id in self._tasks:
            return self._tasks[task_id]

        task_file = self.jobs_root / task_id / "task.json"
        if not task_file.exists():
            raise KeyError(f"unknown task_id: {task_id}")

        payload = json.loads(task_file.read_text(encoding="utf-8"))
        request = TaskRequest(**payload["request"])
        result = payload.get("result")
        record = TaskRecord(
            task_id=payload["task_id"],
            status=payload["status"],
            request=request,
            runtime=payload["runtime"],
            created_at=payload["created_at"],
            updated_at=payload["updated_at"],
            job_dir=payload.get("job_dir"),
            result=RuntimeResult(**result) if result else None,
            error=payload.get("error"),
        )
        self._tasks[task_id] = record
        return record

    def _persist_task(self, record: TaskRecord) -> None:
        if not record.job_dir:
            return
        path = Path(record.job_dir) / "task.json"
        path.write_text(
            json.dumps(record.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
