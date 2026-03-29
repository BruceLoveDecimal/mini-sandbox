import json
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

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
        self._semaphore = threading.Semaphore(config.max_concurrent_tasks)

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

        acquired = self._semaphore.acquire(timeout=request.timeout_seconds)
        if not acquired:
            record.status = "failed"
            record.error = (
                f"max concurrent tasks ({self.config.max_concurrent_tasks}) reached; "
                "timed out waiting for a slot"
            )
            record.updated_at = utc_now_iso()
            self._persist_task(record)
            return record

        try:
            runtime_result = self.runtime.run(request=request, job_dir=job_dir)
            record.result = runtime_result
            record.status = "succeeded" if runtime_result.exit_code == 0 else "failed"
        except Exception as exc:  # noqa: BLE001
            record.status = "failed"
            record.error = str(exc)
        finally:
            self._semaphore.release()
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

    def list_tasks(self) -> List[TaskRecord]:
        """Return all task records ordered by modification time (oldest first)."""
        records: List[TaskRecord] = []
        if not self.jobs_root.exists():
            return records
        dirs = sorted(
            (d for d in self.jobs_root.iterdir() if d.is_dir()),
            key=lambda d: d.stat().st_mtime,
        )
        for job_dir in dirs:
            try:
                records.append(self.get_task(job_dir.name))
            except Exception:  # noqa: BLE001
                pass
        return records

    def cleanup_old_jobs(self, ttl_seconds: Optional[int] = None) -> int:
        """Delete job directories older than ttl_seconds. Returns the number removed."""
        ttl = ttl_seconds if ttl_seconds is not None else self.config.job_ttl_seconds
        cutoff = datetime.now(timezone.utc).timestamp() - ttl
        removed = 0
        for job_dir in list(self.jobs_root.iterdir()):
            if job_dir.is_dir() and job_dir.stat().st_mtime < cutoff:
                shutil.rmtree(job_dir, ignore_errors=True)
                self._tasks.pop(job_dir.name, None)
                removed += 1
        return removed

    def _persist_task(self, record: TaskRecord) -> None:
        """Atomically write task metadata to task.json using a temp-file + os.replace."""
        if not record.job_dir:
            return
        target = Path(record.job_dir) / "task.json"
        content = json.dumps(record.to_dict(), ensure_ascii=False, indent=2)
        tmp_fd, tmp_path = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.replace(tmp_path, target)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
