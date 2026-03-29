"""Tests for SandboxPolicy – security rules and validation."""
import pytest
from pathlib import Path

from core.models import SandboxConfig, TaskRequest
from core.policy import PolicyError, SandboxPolicy


@pytest.fixture
def config(tmp_path):
    return SandboxConfig(workspace_root=tmp_path)


@pytest.fixture
def policy(config):
    return SandboxPolicy(config)


# ---------------------------------------------------------------------------
# validate_command – blocked prefixes
# ---------------------------------------------------------------------------

def test_blocked_command_raises(policy):
    req = TaskRequest(command=["rm", "-rf", "/"])
    with pytest.raises(PolicyError, match="blocked by policy"):
        policy.validate_command(req)


def test_allowed_command_passes(policy):
    req = TaskRequest(command=["echo", "hello"])
    policy.validate_command(req)  # must not raise


def test_empty_command_raises(policy):
    req = TaskRequest(command=[])
    with pytest.raises(PolicyError, match="must not be empty"):
        policy.validate_command(req)


# ---------------------------------------------------------------------------
# Shell-wrapper bypass detection
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("shell", ["bash", "sh", "zsh", "dash"])
def test_shell_bypass_blocked(policy, shell):
    req = TaskRequest(command=[shell, "-c", "rm -rf /tmp/x"])
    with pytest.raises(PolicyError, match="sub-command prefix blocked"):
        policy.validate_command(req)


def test_shell_with_safe_subcommand_passes(policy):
    req = TaskRequest(command=["bash", "-c", "echo hello"])
    policy.validate_command(req)  # must not raise


def test_shell_without_dash_c_passes(policy):
    # "bash script.sh" – no -c flag, so sub-command is not inspected
    req = TaskRequest(command=["bash", "script.sh"])
    policy.validate_command(req)


def test_shell_dash_c_without_subcommand_passes(policy):
    # Edge case: "-c" at the end with no following arg
    req = TaskRequest(command=["bash", "-c"])
    policy.validate_command(req)


# ---------------------------------------------------------------------------
# validate_timeout
# ---------------------------------------------------------------------------

def test_timeout_zero_raises(policy):
    with pytest.raises(PolicyError, match="greater than zero"):
        policy.validate_timeout(0)


def test_timeout_negative_raises(policy):
    with pytest.raises(PolicyError, match="greater than zero"):
        policy.validate_timeout(-1)


def test_timeout_exceeds_max_raises(policy, config):
    with pytest.raises(PolicyError, match="exceeds max limit"):
        policy.validate_timeout(config.max_timeout_seconds + 1)


def test_timeout_at_max_passes(policy, config):
    result = policy.validate_timeout(config.max_timeout_seconds)
    assert result == config.max_timeout_seconds


# ---------------------------------------------------------------------------
# validate_file_size
# ---------------------------------------------------------------------------

def test_file_size_within_limit_passes(policy):
    policy.validate_file_size("a" * 100)


def test_file_size_exceeds_limit_raises(policy, config):
    oversized = "x" * (config.max_file_size_bytes + 1)
    with pytest.raises(PolicyError, match="too large"):
        policy.validate_file_size(oversized)


# ---------------------------------------------------------------------------
# validate_workspace_path – path traversal prevention
# ---------------------------------------------------------------------------

def test_path_inside_workspace_passes(tmp_path):
    candidate = tmp_path / "subdir" / "file.txt"
    SandboxPolicy.validate_workspace_path(tmp_path, candidate)  # no raise


def test_path_equal_to_root_passes(tmp_path):
    SandboxPolicy.validate_workspace_path(tmp_path, tmp_path)


def test_path_escape_raises(tmp_path):
    escaped = tmp_path.parent / "outside.txt"
    with pytest.raises(PolicyError, match="escapes workspace root"):
        SandboxPolicy.validate_workspace_path(tmp_path, escaped)


def test_path_traversal_raises(tmp_path):
    traversal = (tmp_path / ".." / "evil").resolve()
    with pytest.raises(PolicyError, match="escapes workspace root"):
        SandboxPolicy.validate_workspace_path(tmp_path, traversal)
