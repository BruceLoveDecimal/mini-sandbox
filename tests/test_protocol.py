"""
Tests for the Sandbox Protocol layer:
  - CapabilityManifest / Capability data structures
  - ActionRequest / ActionResponse
  - Runtime.capabilities() on all four backends
  - Runtime.execute() bridge (exec.shell via LocalRuntime)
  - CDO.negotiate_permission() — capability gate + static policy gate
  - CDO.execute_action() — end-to-end protocol path
  - Sandbox.discover_capabilities() / negotiate_permission() / execute_action()
"""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.models import SandboxConfig
from core.policy import SandboxPolicy
from core.protocol import (
    ActionRequest,
    ActionResponse,
    Capability,
    CapabilityManifest,
    PermissionGrant,
    PermissionRequest,
    REVERSIBILITY_LOCAL,
    REVERSIBILITY_EXTERNAL,
    REVERSIBILITY_NONE,
)
from core.cdo import CommandDispatchOrchestrator
from core.sandbox import Sandbox
from runtime.local import LocalRuntime
from runtime.docker_runtime import DockerRuntime
from runtime.gvisor_runtime import GvisorRuntime
from runtime.firecracker_runtime import FirecrackerRuntime


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config(tmp_path):
    return SandboxConfig(workspace_root=tmp_path)


@pytest.fixture
def policy(config):
    return SandboxPolicy(config)


@pytest.fixture
def local_rt(config, policy):
    return LocalRuntime(config, policy)


@pytest.fixture
def docker_rt(config, policy):
    return DockerRuntime(config, policy)


@pytest.fixture
def gvisor_rt(config, policy):
    return GvisorRuntime(config, policy)


@pytest.fixture
def firecracker_rt(config, policy):
    return FirecrackerRuntime(config, policy)


@pytest.fixture
def cdo(config, policy, local_rt):
    return CommandDispatchOrchestrator(config, local_rt, policy)


@pytest.fixture
def sandbox(tmp_path):
    return Sandbox(SandboxConfig(workspace_root=tmp_path))


# ---------------------------------------------------------------------------
# Protocol data structures
# ---------------------------------------------------------------------------


def test_capability_to_dict():
    cap = Capability(
        id="exec.shell",
        description="run shell commands",
        reversibility=REVERSIBILITY_LOCAL,
        params_schema={"type": "object"},
    )
    d = cap.to_dict()
    assert d["id"] == "exec.shell"
    assert d["reversibility"] == REVERSIBILITY_LOCAL
    assert d["params_schema"] == {"type": "object"}


def test_capability_manifest_has_and_get():
    cap = Capability(id="exec.shell", description="shell")
    manifest = CapabilityManifest(
        sandbox_id="test", platform="linux", isolation="none", capabilities=[cap]
    )
    assert manifest.has("exec.shell")
    assert not manifest.has("ui.tap")
    assert manifest.get("exec.shell") is cap
    assert manifest.get("nonexistent") is None


def test_capability_manifest_ids():
    caps = [
        Capability(id="exec.shell", description="a"),
        Capability(id="exec.container", description="b"),
    ]
    manifest = CapabilityManifest(
        sandbox_id="x", platform="linux", isolation="docker", capabilities=caps
    )
    assert manifest.ids() == ["exec.shell", "exec.container"]


def test_capability_manifest_to_dict():
    manifest = CapabilityManifest(
        sandbox_id="s1",
        platform="linux",
        isolation="gvisor",
        capabilities=[Capability(id="exec.gvisor", description="gvisor")],
    )
    d = manifest.to_dict()
    assert d["sandbox_id"] == "s1"
    assert d["isolation"] == "gvisor"
    assert len(d["capabilities"]) == 1
    assert d["capabilities"][0]["id"] == "exec.gvisor"


def test_action_request_get_param():
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["echo", "hi"], "cwd": "/tmp"},
        timeout_seconds=10,
    )
    assert req.get_param("command") == ["echo", "hi"]
    assert req.get_param("missing", "default") == "default"


def test_action_response_succeeded_property():
    assert ActionResponse(status="succeeded").succeeded is True
    assert ActionResponse(status="failed").succeeded is False
    assert ActionResponse(status="denied").succeeded is False


def test_permission_grant_to_dict():
    grant = PermissionGrant(granted=True, capability_id="exec.shell", reason="ok")
    d = grant.to_dict()
    assert d == {"granted": True, "capability_id": "exec.shell", "reason": "ok"}


# ---------------------------------------------------------------------------
# Reversibility constants
# ---------------------------------------------------------------------------


def test_reversibility_constants_are_distinct():
    assert REVERSIBILITY_LOCAL != REVERSIBILITY_EXTERNAL
    assert REVERSIBILITY_EXTERNAL != REVERSIBILITY_NONE
    assert REVERSIBILITY_LOCAL != REVERSIBILITY_NONE


# ---------------------------------------------------------------------------
# Runtime.capabilities() — manifest correctness
# ---------------------------------------------------------------------------


def test_local_capabilities_platform_isolation(local_rt):
    m = local_rt.capabilities()
    assert m.platform == "linux"
    assert m.isolation == "none"
    assert m.has("exec.shell")


def test_local_capabilities_sandbox_id_stable(local_rt):
    """Same config → same sandbox_id across calls."""
    assert local_rt.capabilities().sandbox_id == local_rt.capabilities().sandbox_id


def test_docker_capabilities_isolation(docker_rt):
    m = docker_rt.capabilities()
    assert m.isolation == "docker"
    assert m.has("exec.shell")
    assert m.has("exec.container")


def test_gvisor_capabilities_isolation(gvisor_rt):
    m = gvisor_rt.capabilities()
    assert m.isolation == "gvisor"
    assert m.has("exec.shell")
    assert m.has("exec.gvisor")
    assert not m.has("exec.microvm")


def test_firecracker_capabilities_isolation(firecracker_rt):
    m = firecracker_rt.capabilities()
    assert m.isolation == "microvm"
    assert m.has("exec.shell")
    assert m.has("exec.microvm")
    assert not m.has("exec.gvisor")


def test_each_runtime_has_exec_shell(local_rt, docker_rt, gvisor_rt, firecracker_rt):
    for rt in (local_rt, docker_rt, gvisor_rt, firecracker_rt):
        assert rt.capabilities().has("exec.shell"), f"{type(rt).__name__} missing exec.shell"


def test_isolation_levels_are_distinct(local_rt, docker_rt, gvisor_rt, firecracker_rt):
    isolations = {
        rt.capabilities().isolation
        for rt in (local_rt, docker_rt, gvisor_rt, firecracker_rt)
    }
    assert len(isolations) == 4, f"Expected 4 distinct isolation levels, got: {isolations}"


# ---------------------------------------------------------------------------
# Runtime.execute() bridge
# ---------------------------------------------------------------------------


def test_execute_bridge_exec_shell(local_rt, tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["echo", "protocol"], "cwd": "."},
        timeout_seconds=5,
    )
    resp = local_rt.execute(req, job_dir)
    assert resp.succeeded
    assert "protocol" in resp.output["stdout"]
    assert resp.reversibility == REVERSIBILITY_LOCAL


def test_execute_bridge_unknown_capability(local_rt, tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    req = ActionRequest(
        capability_id="ui.tap",
        params={"x": 100, "y": 200},
        timeout_seconds=5,
    )
    resp = local_rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "ui.tap" in resp.error


def test_execute_bridge_nonzero_exit(local_rt, tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["false"]},
        timeout_seconds=5,
    )
    resp = local_rt.execute(req, job_dir)
    assert not resp.succeeded
    assert resp.output["exit_code"] != 0


# ---------------------------------------------------------------------------
# CDO.negotiate_permission()
# ---------------------------------------------------------------------------


def test_negotiate_grants_known_capability(cdo):
    grant = cdo.negotiate_permission(
        PermissionRequest(
            capability_id="exec.shell",
            params={"command": ["echo", "hi"], "timeout_seconds": 5},
        )
    )
    assert grant.granted
    assert grant.capability_id == "exec.shell"


def test_negotiate_denies_unknown_capability(cdo):
    grant = cdo.negotiate_permission(
        PermissionRequest(
            capability_id="ui.tap",
            params={"x": 0, "y": 0},
        )
    )
    assert not grant.granted
    assert "ui.tap" in grant.reason


def test_negotiate_denies_blocked_command(cdo):
    grant = cdo.negotiate_permission(
        PermissionRequest(
            capability_id="exec.shell",
            params={"command": ["rm", "-rf", "/"], "timeout_seconds": 5},
        )
    )
    assert not grant.granted
    assert "blocked" in grant.reason.lower()


def test_negotiate_denies_shell_bypass(cdo):
    grant = cdo.negotiate_permission(
        PermissionRequest(
            capability_id="exec.shell",
            params={"command": ["bash", "-c", "rm -rf /"], "timeout_seconds": 5},
        )
    )
    assert not grant.granted


def test_negotiate_denies_timeout_exceeded(cdo, config):
    grant = cdo.negotiate_permission(
        PermissionRequest(
            capability_id="exec.shell",
            params={
                "command": ["echo"],
                "timeout_seconds": config.max_timeout_seconds + 1,
            },
        )
    )
    assert not grant.granted


# ---------------------------------------------------------------------------
# CDO.execute_action() — end-to-end protocol path
# ---------------------------------------------------------------------------


def test_execute_action_succeeds(cdo):
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["echo", "hello"], "cwd": "."},
        timeout_seconds=5,
    )
    record = cdo.execute_action(req)
    assert record.status == "succeeded"
    assert record.result is not None
    assert "hello" in record.result.stdout


def test_execute_action_denied_blocked_command(cdo):
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["rm", "-rf", "/"]},
        timeout_seconds=5,
    )
    record = cdo.execute_action(req)
    assert record.status == "denied"
    assert record.error is not None


def test_execute_action_denied_unknown_capability(cdo):
    req = ActionRequest(
        capability_id="sensor.gps",
        params={"lat": 0.0, "lon": 0.0},
        timeout_seconds=5,
    )
    record = cdo.execute_action(req)
    assert record.status == "denied"


def test_execute_action_persists_task_json(cdo):
    req = ActionRequest(
        capability_id="exec.shell",
        params={"command": ["true"]},
        timeout_seconds=5,
    )
    record = cdo.execute_action(req)
    task_file = Path(record.job_dir) / "task.json"
    assert task_file.exists()


# ---------------------------------------------------------------------------
# Sandbox facade — protocol methods
# ---------------------------------------------------------------------------


def test_sandbox_discover_capabilities(sandbox):
    manifest = sandbox.discover_capabilities()
    assert "sandbox_id" in manifest
    assert "platform" in manifest
    assert "isolation" in manifest
    assert isinstance(manifest["capabilities"], list)
    cap_ids = [c["id"] for c in manifest["capabilities"]]
    assert "exec.shell" in cap_ids


def test_sandbox_negotiate_permission_granted(sandbox):
    grant = sandbox.negotiate_permission(
        capability_id="exec.shell",
        params={"command": ["echo", "test"], "timeout_seconds": 5},
    )
    assert grant["granted"] is True


def test_sandbox_negotiate_permission_denied(sandbox):
    grant = sandbox.negotiate_permission(
        capability_id="exec.shell",
        params={"command": ["shutdown", "-h", "now"], "timeout_seconds": 5},
    )
    assert grant["granted"] is False


def test_sandbox_execute_action(sandbox):
    result = sandbox.execute_action(
        capability_id="exec.shell",
        params={"command": ["echo", "sandbox-protocol"]},
        timeout_seconds=5,
    )
    assert result["status"] == "succeeded"


def test_sandbox_execute_action_denied(sandbox):
    result = sandbox.execute_action(
        capability_id="exec.shell",
        params={"command": ["reboot"]},
        timeout_seconds=5,
    )
    assert result["status"] == "denied"


def test_sandbox_call_tool_capabilities(sandbox):
    result = sandbox.call_tool("sandbox.capabilities", {})
    assert "capabilities" in result
    assert any(c["id"] == "exec.shell" for c in result["capabilities"])


def test_sandbox_call_tool_negotiate(sandbox):
    result = sandbox.call_tool(
        "sandbox.negotiate",
        {"capability_id": "exec.shell", "params": {"command": ["ls"]}},
    )
    assert "granted" in result


def test_sandbox_call_tool_execute(sandbox):
    result = sandbox.call_tool(
        "sandbox.execute",
        {"capability_id": "exec.shell", "params": {"command": ["echo", "via-tool"]}},
    )
    assert result["status"] == "succeeded"
