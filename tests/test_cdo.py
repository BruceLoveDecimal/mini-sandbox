"""Tests for CommandDispatchOrchestrator – task lifecycle, atomicity, concurrency, cleanup."""
import json
import threading
import time
from pathlib import Path

import pytest

from core.cdo import CommandDispatchOrchestrator
from core.models import SandboxConfig, TaskRequest
from core.policy import PolicyError, SandboxPolicy
from runtime.local import LocalRuntime


@pytest.fixture
def config(tmp_path):
    return SandboxConfig(workspace_root=tmp_path, max_concurrent_tasks=2)


@pytest.fixture
def cdo(config):
    policy = SandboxPolicy(config)
    runtime = LocalRuntime(config, policy)
    return CommandDispatchOrchestrator(config, runtime, policy)


# ---------------------------------------------------------------------------
# Basic task lifecycle
# ---------------------------------------------------------------------------

def test_successful_task(cdo):
    req = TaskRequest(command=["echo", "hi"], timeout_seconds=5)
    record = cdo.submit(req)
    assert record.status == "succeeded"
    assert record.result is not None
    assert record.result.exit_code == 0
    assert "hi" in record.result.stdout


def test_failed_task_nonzero_exit(cdo):
    req = TaskRequest(command=["false"], timeout_seconds=5)
    record = cdo.submit(req)
    assert record.status == "failed"
    assert record.result.exit_code != 0


def test_policy_rejection_raises(cdo):
    req = TaskRequest(command=["rm", "-rf", "/"], timeout_seconds=5)
    with pytest.raises(PolicyError):
        cdo.submit(req)


def test_task_id_is_unique(cdo):
    req = TaskRequest(command=["true"], timeout_seconds=5)
    r1 = cdo.submit(req)
    r2 = cdo.submit(req)
    assert r1.task_id != r2.task_id


# ---------------------------------------------------------------------------
# get_task / list_tasks
# ---------------------------------------------------------------------------

def test_get_task_from_memory(cdo):
    req = TaskRequest(command=["echo", "x"], timeout_seconds=5)
    record = cdo.submit(req)
    fetched = cdo.get_task(record.task_id)
    assert fetched.task_id == record.task_id


def test_get_task_from_disk(cdo, config):
    req = TaskRequest(command=["echo", "disk"], timeout_seconds=5)
    record = cdo.submit(req)
    # Evict from in-memory cache
    cdo._tasks.clear()
    fetched = cdo.get_task(record.task_id)
    assert fetched.status == "succeeded"


def test_get_unknown_task_raises(cdo):
    with pytest.raises(KeyError, match="unknown task_id"):
        cdo.get_task("nonexistent")


def test_list_tasks_returns_all(cdo):
    for _ in range(3):
        cdo.submit(TaskRequest(command=["true"], timeout_seconds=5))
    tasks = cdo.list_tasks()
    assert len(tasks) == 3


def test_list_tasks_empty(cdo):
    assert cdo.list_tasks() == []


# ---------------------------------------------------------------------------
# Atomic write – task.json integrity
# ---------------------------------------------------------------------------

def test_task_json_is_valid_after_submit(cdo, config):
    req = TaskRequest(command=["echo", "atomic"], timeout_seconds=5)
    record = cdo.submit(req)
    task_file = Path(record.job_dir) / "task.json"
    assert task_file.exists()
    payload = json.loads(task_file.read_text(encoding="utf-8"))
    assert payload["task_id"] == record.task_id
    assert payload["status"] == "succeeded"


def test_no_tmp_files_left_after_submit(cdo, config):
    req = TaskRequest(command=["true"], timeout_seconds=5)
    record = cdo.submit(req)
    tmp_files = list(Path(record.job_dir).glob("*.tmp"))
    assert tmp_files == []


# ---------------------------------------------------------------------------
# Concurrency – semaphore limits parallel execution
# ---------------------------------------------------------------------------

def test_concurrent_tasks_complete(cdo):
    results = []
    errors = []

    def run():
        try:
            r = cdo.submit(TaskRequest(command=["sleep", "0.05"], timeout_seconds=10))
            results.append(r)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert errors == [], f"Unexpected errors: {errors}"
    assert len(results) == 4
    assert all(r.status == "succeeded" for r in results)


# ---------------------------------------------------------------------------
# cleanup_old_jobs
# ---------------------------------------------------------------------------

def test_cleanup_removes_old_jobs(cdo, config):
    req = TaskRequest(command=["true"], timeout_seconds=5)
    record = cdo.submit(req)
    job_dir = Path(record.job_dir)
    assert job_dir.exists()

    # Pass ttl=0 so everything is "old enough"
    removed = cdo.cleanup_old_jobs(ttl_seconds=0)
    assert removed >= 1
    assert not job_dir.exists()


def test_cleanup_keeps_recent_jobs(cdo):
    req = TaskRequest(command=["true"], timeout_seconds=5)
    record = cdo.submit(req)
    job_dir = Path(record.job_dir)

    # Use a large TTL – nothing should be removed
    removed = cdo.cleanup_old_jobs(ttl_seconds=9999)
    assert removed == 0
    assert job_dir.exists()


def test_cleanup_evicts_memory_cache(cdo):
    req = TaskRequest(command=["true"], timeout_seconds=5)
    record = cdo.submit(req)
    assert record.task_id in cdo._tasks

    cdo.cleanup_old_jobs(ttl_seconds=0)
    assert record.task_id not in cdo._tasks
