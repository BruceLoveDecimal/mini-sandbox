"""Integration tests for the Sandbox facade."""
import pytest

from core.models import SandboxConfig
from core.policy import PolicyError
from core.sandbox import Sandbox


@pytest.fixture
def sandbox(tmp_path):
    config = SandboxConfig(workspace_root=tmp_path)
    return Sandbox(config)


# ---------------------------------------------------------------------------
# run_command
# ---------------------------------------------------------------------------

def test_run_command_success(sandbox):
    result = sandbox.run_command(["echo", "integration"], timeout_seconds=5)
    assert result["status"] == "succeeded"
    assert "integration" in result["result"]["stdout"]


def test_run_command_failure(sandbox):
    result = sandbox.run_command(["false"], timeout_seconds=5)
    assert result["status"] == "failed"
    assert result["result"]["exit_code"] != 0


def test_run_blocked_command_raises(sandbox):
    with pytest.raises(PolicyError):
        sandbox.run_command(["rm", "-rf", "/"], timeout_seconds=5)


# ---------------------------------------------------------------------------
# File operations via facade
# ---------------------------------------------------------------------------

def test_write_and_read_file(sandbox):
    sandbox.write_file("hello.txt", "world")
    data = sandbox.read_file("hello.txt")
    assert data["content"] == "world"


def test_list_dir(sandbox):
    sandbox.write_file("a.txt", "1")
    sandbox.write_file("b.txt", "2")
    entries = sandbox.list_dir(".")["entries"]
    names = {e["name"] for e in entries}
    assert {"a.txt", "b.txt"}.issubset(names)


# ---------------------------------------------------------------------------
# task.status / task.list via call_tool
# ---------------------------------------------------------------------------

def test_call_tool_exec_run(sandbox):
    result = sandbox.call_tool("exec.run", {"command": ["echo", "tool"], "timeout_seconds": 5})
    assert result["status"] == "succeeded"


def test_call_tool_task_status(sandbox):
    run_result = sandbox.call_tool("exec.run", {"command": ["true"], "timeout_seconds": 5})
    task_id = run_result["task_id"]
    status = sandbox.call_tool("task.status", {"task_id": task_id})
    assert status["task_id"] == task_id


def test_call_tool_task_list(sandbox):
    sandbox.call_tool("exec.run", {"command": ["true"], "timeout_seconds": 5})
    sandbox.call_tool("exec.run", {"command": ["true"], "timeout_seconds": 5})
    result = sandbox.call_tool("task.list", {})
    assert len(result["tasks"]) == 2


def test_call_tool_unknown_raises(sandbox):
    with pytest.raises(ValueError, match="unknown tool"):
        sandbox.call_tool("no.such.tool", {})


# ---------------------------------------------------------------------------
# list_tasks / cleanup_jobs
# ---------------------------------------------------------------------------

def test_list_tasks_after_runs(sandbox):
    sandbox.run_command(["true"], timeout_seconds=5)
    sandbox.run_command(["true"], timeout_seconds=5)
    tasks = sandbox.list_tasks()
    assert len(tasks) == 2
    assert all(t["status"] == "succeeded" for t in tasks)


def test_cleanup_jobs(sandbox):
    sandbox.run_command(["true"], timeout_seconds=5)
    result = sandbox.cleanup_jobs(ttl_seconds=0)
    assert result["removed"] >= 1
    assert sandbox.list_tasks() == []


# ---------------------------------------------------------------------------
# describe_tools includes task.list
# ---------------------------------------------------------------------------

def test_describe_tools_includes_task_list(sandbox):
    names = {t["name"] for t in sandbox.describe_tools()}
    assert "task.list" in names
