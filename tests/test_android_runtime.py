"""
Tests for AndroidRuntime.

All tests mock subprocess.run so no physical device or ADB installation is needed.
"""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.models import SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from core.protocol import (
    ActionRequest,
    REVERSIBILITY_EXTERNAL,
    REVERSIBILITY_LOCAL,
    REVERSIBILITY_NONE,
)
from runtime.android_runtime import AndroidRuntime


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config(tmp_path):
    return SandboxConfig(workspace_root=tmp_path, runtime_backend="android")


@pytest.fixture
def config_with_serial(tmp_path):
    return SandboxConfig(
        workspace_root=tmp_path,
        runtime_backend="android",
        android_device_serial="emulator-5554",
    )


@pytest.fixture
def policy(config):
    return SandboxPolicy(config)


@pytest.fixture
def rt(config, policy):
    return AndroidRuntime(config, policy)


@pytest.fixture
def rt_serial(config_with_serial, policy):
    return AndroidRuntime(config_with_serial, SandboxPolicy(config_with_serial))


@pytest.fixture
def job_dir(tmp_path):
    d = tmp_path / "job"
    d.mkdir()
    return d


def _mock_adb(returncode=0, stdout="", stderr=""):
    m = MagicMock()
    m.returncode = returncode
    m.stdout = stdout
    m.stderr = stderr
    return m


# ---------------------------------------------------------------------------
# capabilities() — manifest correctness
# ---------------------------------------------------------------------------


def test_capabilities_platform(rt):
    m = rt.capabilities()
    assert m.platform == "android"
    assert m.isolation == "adb"


def test_capabilities_has_all_expected(rt):
    m = rt.capabilities()
    for cap_id in ("ui.tap", "ui.swipe", "app.launch", "app.install", "screen.capture"):
        assert m.has(cap_id), f"missing capability: {cap_id}"


def test_capabilities_no_exec_shell(rt):
    assert not rt.capabilities().has("exec.shell")


def test_capabilities_reversibility(rt):
    m = rt.capabilities()
    assert m.get("ui.tap").reversibility == REVERSIBILITY_EXTERNAL
    assert m.get("ui.swipe").reversibility == REVERSIBILITY_EXTERNAL
    assert m.get("app.launch").reversibility == REVERSIBILITY_EXTERNAL
    assert m.get("app.install").reversibility == REVERSIBILITY_NONE
    assert m.get("screen.capture").reversibility == REVERSIBILITY_LOCAL


def test_capabilities_sandbox_id_stable(rt):
    assert rt.capabilities().sandbox_id == rt.capabilities().sandbox_id


def test_capabilities_sandbox_id_differs_by_serial(config, config_with_serial, policy):
    rt1 = AndroidRuntime(config, policy)
    rt2 = AndroidRuntime(config_with_serial, SandboxPolicy(config_with_serial))
    assert rt1.capabilities().sandbox_id != rt2.capabilities().sandbox_id


# ---------------------------------------------------------------------------
# ADB command construction — serial flag injection
# ---------------------------------------------------------------------------


def test_adb_cmd_no_serial(rt, job_dir):
    """Without a serial, ADB command should not include -s flag."""
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        rt._adb("shell", "echo", "hi")
        cmd = mock_run.call_args[0][0]
        assert "-s" not in cmd
        assert "shell" in cmd


def test_adb_cmd_with_serial(rt_serial, job_dir):
    """With a serial, ADB command should include -s <serial>."""
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        rt_serial._adb("shell", "echo", "hi")
        cmd = mock_run.call_args[0][0]
        assert "-s" in cmd
        idx = cmd.index("-s")
        assert cmd[idx + 1] == "emulator-5554"


# ---------------------------------------------------------------------------
# ui.tap
# ---------------------------------------------------------------------------


def test_tap_succeeds(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb(returncode=0)):
        req = ActionRequest("ui.tap", {"x": 100, "y": 200}, timeout_seconds=5)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.reversibility == REVERSIBILITY_EXTERNAL


def test_tap_adb_args(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        req = ActionRequest("ui.tap", {"x": 300, "y": 400}, timeout_seconds=5)
        rt.execute(req, job_dir)
        cmd = mock_run.call_args[0][0]
    assert "input" in cmd
    assert "tap" in cmd
    assert "300" in cmd
    assert "400" in cmd


def test_tap_missing_params(rt, job_dir):
    req = ActionRequest("ui.tap", {}, timeout_seconds=5)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "x" in resp.error and "y" in resp.error


def test_tap_adb_failure(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb(returncode=1, stderr="device offline")):
        req = ActionRequest("ui.tap", {"x": 0, "y": 0}, timeout_seconds=5)
        resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert resp.error == "device offline"


# ---------------------------------------------------------------------------
# ui.swipe
# ---------------------------------------------------------------------------


def test_swipe_succeeds(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()):
        req = ActionRequest("ui.swipe", {"x1": 0, "y1": 500, "x2": 0, "y2": 100}, timeout_seconds=5)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.reversibility == REVERSIBILITY_EXTERNAL


def test_swipe_adb_args_include_duration(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        req = ActionRequest(
            "ui.swipe",
            {"x1": 100, "y1": 800, "x2": 100, "y2": 200, "duration_ms": 500},
            timeout_seconds=5,
        )
        rt.execute(req, job_dir)
        cmd = mock_run.call_args[0][0]
    assert "swipe" in cmd
    assert "500" in cmd


def test_swipe_default_duration(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        req = ActionRequest("ui.swipe", {"x1": 0, "y1": 0, "x2": 0, "y2": 100}, timeout_seconds=5)
        rt.execute(req, job_dir)
        cmd = mock_run.call_args[0][0]
    assert "300" in cmd  # default duration


def test_swipe_missing_coords(rt, job_dir):
    req = ActionRequest("ui.swipe", {"x1": 0, "y1": 0}, timeout_seconds=5)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded


# ---------------------------------------------------------------------------
# app.launch
# ---------------------------------------------------------------------------


def test_launch_succeeds(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()):
        req = ActionRequest("app.launch", {"package": "com.android.settings"}, timeout_seconds=5)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.reversibility == REVERSIBILITY_EXTERNAL


def test_launch_missing_package(rt, job_dir):
    req = ActionRequest("app.launch", {}, timeout_seconds=5)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "package" in resp.error


def test_launch_with_activity(rt, job_dir):
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        req = ActionRequest(
            "app.launch",
            {"package": "com.example.app", "activity": ".MainActivity"},
            timeout_seconds=5,
        )
        rt.execute(req, job_dir)
        cmd = mock_run.call_args[0][0]
    assert "am" in cmd
    assert "start" in cmd
    assert "com.example.app/.MainActivity" in cmd


# ---------------------------------------------------------------------------
# app.install
# ---------------------------------------------------------------------------


def test_install_succeeds(rt, job_dir, tmp_path):
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"PK")  # fake APK
    with patch("subprocess.run", return_value=_mock_adb(stdout="Success")):
        req = ActionRequest("app.install", {"apk_path": "app.apk"}, timeout_seconds=30)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.reversibility == REVERSIBILITY_NONE


def test_install_replace_flag(rt, job_dir, tmp_path):
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"PK")
    with patch("subprocess.run", return_value=_mock_adb()) as mock_run:
        req = ActionRequest(
            "app.install",
            {"apk_path": "app.apk", "replace_existing": True},
            timeout_seconds=30,
        )
        rt.execute(req, job_dir)
        cmd = mock_run.call_args[0][0]
    assert "-r" in cmd


def test_install_path_traversal_blocked(rt, job_dir):
    req = ActionRequest("app.install", {"apk_path": "../../evil.apk"}, timeout_seconds=30)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "traversal" in resp.error


def test_install_missing_apk_path(rt, job_dir):
    req = ActionRequest("app.install", {}, timeout_seconds=30)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded


# ---------------------------------------------------------------------------
# screen.capture
# ---------------------------------------------------------------------------


def test_screenshot_succeeds(rt, job_dir, tmp_path):
    fake_png = b"\x89PNG\r\n"
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout=fake_png, stderr=b"")
        req = ActionRequest("screen.capture", {"output_path": "shot.png"}, timeout_seconds=10)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.reversibility == REVERSIBILITY_LOCAL
    assert resp.output["path"] == "shot.png"
    assert resp.output["size_bytes"] == len(fake_png)
    assert (tmp_path / "shot.png").read_bytes() == fake_png


def test_screenshot_default_output_path(rt, job_dir, tmp_path):
    fake_png = b"\x89PNG"
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout=fake_png, stderr=b"")
        req = ActionRequest("screen.capture", {}, timeout_seconds=10)
        resp = rt.execute(req, job_dir)
    assert resp.succeeded
    assert resp.output["path"] == "screenshot.png"


def test_screenshot_path_traversal_blocked(rt, job_dir):
    req = ActionRequest("screen.capture", {"output_path": "../../evil.png"}, timeout_seconds=10)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "traversal" in resp.error


def test_screenshot_adb_failure(rt, job_dir):
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stdout=b"", stderr=b"device not found")
        req = ActionRequest("screen.capture", {}, timeout_seconds=10)
        resp = rt.execute(req, job_dir)
    assert not resp.succeeded


# ---------------------------------------------------------------------------
# Unknown capability
# ---------------------------------------------------------------------------


def test_unknown_capability(rt, job_dir):
    req = ActionRequest("sensor.gps", {"lat": 0, "lon": 0}, timeout_seconds=5)
    resp = rt.execute(req, job_dir)
    assert not resp.succeeded
    assert "sensor.gps" in resp.error


# ---------------------------------------------------------------------------
# Legacy run() — graceful failure
# ---------------------------------------------------------------------------


def test_run_returns_error_result(rt, job_dir):
    result = rt.run(TaskRequest(command=["echo", "hi"], timeout_seconds=5), job_dir)
    assert result.exit_code == 1
    assert "AndroidRuntime" in result.stderr
    assert "execute()" in result.stderr
