"""Tests for FirecrackerRuntime — verifies --runtime flag injection without real Kata/Firecracker."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.models import SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from runtime.firecracker_runtime import FirecrackerRuntime


@pytest.fixture
def config(tmp_path):
    return SandboxConfig(workspace_root=tmp_path)


@pytest.fixture
def runtime(config):
    return FirecrackerRuntime(config, SandboxPolicy(config))


@pytest.fixture
def job_dir(tmp_path):
    d = tmp_path / "job"
    d.mkdir()
    return d


# ---------------------------------------------------------------------------
# _build_docker_cmd — flag injection
# ---------------------------------------------------------------------------

def test_runtime_flag_at_correct_position(runtime):
    req = TaskRequest(command=["echo", "hi"], timeout_seconds=5)
    cmd = runtime._build_docker_cmd(req)
    assert cmd[0] == "docker"
    assert cmd[1] == "run"
    assert cmd[2] == "--runtime"
    assert cmd[3] == "kata-fc"        # default flag


def test_custom_firecracker_flag(config):
    config.firecracker_runtime_flag = "kata-qemu"
    rt = FirecrackerRuntime(config, SandboxPolicy(config))
    cmd = rt._build_docker_cmd(TaskRequest(command=["true"], timeout_seconds=5))
    assert "--runtime" in cmd
    assert "kata-qemu" in cmd


def test_firecracker_cmd_still_contains_docker_flags(runtime):
    req = TaskRequest(command=["echo", "x"], timeout_seconds=5)
    cmd = runtime._build_docker_cmd(req)
    assert "--memory" in cmd
    assert "--cpus" in cmd
    assert "--pids-limit" in cmd
    assert "--volume" in cmd


def test_firecracker_network_disabled(runtime):
    req = TaskRequest(command=["true"], timeout_seconds=5, network_disabled=True)
    cmd = runtime._build_docker_cmd(req)
    assert "--network" in cmd
    assert "none" in cmd


def test_firecracker_env_vars_passed(runtime):
    req = TaskRequest(command=["env"], timeout_seconds=5, env={"KEY": "val"})
    cmd = runtime._build_docker_cmd(req)
    assert "--env" in cmd
    assert "KEY=val" in cmd


def test_user_command_at_end(runtime):
    req = TaskRequest(command=["echo", "hello"], timeout_seconds=5)
    cmd = runtime._build_docker_cmd(req)
    assert cmd[-2] == "echo"
    assert cmd[-1] == "hello"


# ---------------------------------------------------------------------------
# run() — subprocess integration (mocked)
# ---------------------------------------------------------------------------

def test_run_invokes_subprocess_with_runtime_flag(runtime, job_dir):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="ok\n", stderr="")
        req = TaskRequest(command=["echo", "ok"], timeout_seconds=5)
        result = runtime.run(req, job_dir)

        called_cmd = mock_run.call_args[0][0]
        assert "--runtime" in called_cmd
        assert "kata-fc" in called_cmd
        assert result.exit_code == 0
        assert "ok" in result.stdout


def test_run_failure_propagated(runtime, job_dir):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="error")
        req = TaskRequest(command=["false"], timeout_seconds=5)
        result = runtime.run(req, job_dir)
        assert result.exit_code == 1


def test_run_timestamps_set(runtime, job_dir):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        req = TaskRequest(command=["true"], timeout_seconds=5)
        result = runtime.run(req, job_dir)
        assert result.started_at
        assert result.finished_at


# ---------------------------------------------------------------------------
# Inheritance — Firecracker IS-A DockerRuntime
# ---------------------------------------------------------------------------

def test_firecracker_is_subclass_of_docker_runtime():
    from runtime.docker_runtime import DockerRuntime
    assert issubclass(FirecrackerRuntime, DockerRuntime)


def test_firecracker_adds_exactly_two_extra_tokens(runtime, config):
    """--runtime and the flag value add exactly 2 tokens vs plain DockerRuntime."""
    from runtime.docker_runtime import DockerRuntime
    docker_rt = DockerRuntime(config, SandboxPolicy(config))
    req = TaskRequest(command=["true"], timeout_seconds=5)
    base_cmd = docker_rt._build_docker_cmd(req)
    fc_cmd = runtime._build_docker_cmd(req)
    assert len(fc_cmd) == len(base_cmd) + 2


# ---------------------------------------------------------------------------
# gVisor vs Firecracker flags are distinct
# ---------------------------------------------------------------------------

def test_gvisor_and_firecracker_flags_differ(config):
    from runtime.gvisor_runtime import GvisorRuntime
    req = TaskRequest(command=["true"], timeout_seconds=5)
    policy = SandboxPolicy(config)
    gvisor_cmd = GvisorRuntime(config, policy)._build_docker_cmd(req)
    fc_cmd = FirecrackerRuntime(config, policy)._build_docker_cmd(req)
    assert gvisor_cmd[3] != fc_cmd[3]   # "runsc" != "kata-fc"
