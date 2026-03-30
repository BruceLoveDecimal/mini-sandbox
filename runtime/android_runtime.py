"""
AndroidRuntime — ADB-backed sandbox runtime for Android devices and emulators.

Transport layer: ADB subprocess (adb -s <serial> shell input / screencap / pm / am).
Does NOT inherit from DockerRuntime — Android has a completely different transport.

Capabilities exposed:
  ui.tap           — tap at screen coordinates            [externally_visible]
  ui.swipe         — swipe gesture between two points     [externally_visible]
  app.launch       — start an app by package name        [externally_visible]
  app.install      — install an APK onto the device      [irreversible]
  screen.capture   — screenshot via ADB screencap        [local_reversible]

Prerequisite: ADB installed on host, device connected and authorized.
  adb devices          → should list the target device
  adb -s <serial> shell whoami  → should succeed

Protocol path only: run() raises RuntimeError because Android does not support
the generic TaskRequest/shell-exec legacy path.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from core.models import RuntimeResult, SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from core.protocol import (
    REVERSIBILITY_EXTERNAL,
    REVERSIBILITY_LOCAL,
    REVERSIBILITY_NONE,
    ActionRequest,
    ActionResponse,
    Capability,
    CapabilityManifest,
)
from runtime.base import Runtime

if TYPE_CHECKING:
    pass

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sandbox_id(config: SandboxConfig) -> str:
    serial = config.android_device_serial or "default"
    h = abs(hash(f"android:{serial}:{config.workspace_root}")) % 0xFFFF
    return f"android-{h:04x}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# AndroidRuntime
# ---------------------------------------------------------------------------


class AndroidRuntime(Runtime):
    """
    Sandbox runtime that targets an Android device or emulator via ADB.

    All actions are dispatched through ADB commands; no Docker involvement.
    The agent planner should query capabilities() first to confirm the device
    is reachable before dispatching actions.
    """

    def __init__(self, config: SandboxConfig, policy: SandboxPolicy) -> None:
        self.config = config
        self.policy = policy

    # ------------------------------------------------------------------
    # Protocol interface
    # ------------------------------------------------------------------

    def capabilities(self) -> CapabilityManifest:
        return CapabilityManifest(
            sandbox_id=_sandbox_id(self.config),
            platform="android",
            isolation="adb",
            capabilities=[
                Capability(
                    id="ui.tap",
                    description="Tap at (x, y) screen coordinates",
                    reversibility=REVERSIBILITY_EXTERNAL,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "x": {"type": "integer", "description": "X coordinate in pixels"},
                            "y": {"type": "integer", "description": "Y coordinate in pixels"},
                        },
                        "required": ["x", "y"],
                    },
                ),
                Capability(
                    id="ui.swipe",
                    description="Swipe from (x1, y1) to (x2, y2)",
                    reversibility=REVERSIBILITY_EXTERNAL,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "x1": {"type": "integer"},
                            "y1": {"type": "integer"},
                            "x2": {"type": "integer"},
                            "y2": {"type": "integer"},
                            "duration_ms": {
                                "type": "integer",
                                "default": 300,
                                "description": "Swipe duration in milliseconds",
                            },
                        },
                        "required": ["x1", "y1", "x2", "y2"],
                    },
                ),
                Capability(
                    id="app.launch",
                    description="Launch an app by package name (optionally specify activity)",
                    reversibility=REVERSIBILITY_EXTERNAL,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "package": {"type": "string", "description": "e.g. com.android.settings"},
                            "activity": {
                                "type": "string",
                                "default": "",
                                "description": "Fully qualified activity (omit to use default)",
                            },
                        },
                        "required": ["package"],
                    },
                ),
                Capability(
                    id="app.install",
                    description="Install an APK from workspace onto the device",
                    reversibility=REVERSIBILITY_NONE,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "apk_path": {
                                "type": "string",
                                "description": "Path relative to workspace root",
                            },
                            "replace_existing": {
                                "type": "boolean",
                                "default": False,
                                "description": "Pass -r to allow reinstall over existing app",
                            },
                        },
                        "required": ["apk_path"],
                    },
                ),
                Capability(
                    id="screen.capture",
                    description="Capture a screenshot via ADB screencap and save to workspace",
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "output_path": {
                                "type": "string",
                                "default": "screenshot.png",
                                "description": "Destination path relative to workspace root",
                            }
                        },
                    },
                ),
            ],
        )

    def execute(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        """Dispatch a capability-addressed action to the connected Android device."""
        cap = request.capability_id
        dispatch = {
            "ui.tap": self._tap,
            "ui.swipe": self._swipe,
            "app.launch": self._launch,
            "app.install": self._install,
            "screen.capture": self._screenshot,
        }
        handler = dispatch.get(cap)
        if handler is None:
            return ActionResponse(
                status="failed",
                output={},
                error=(
                    f"AndroidRuntime does not handle capability '{cap}'. "
                    f"Supported: {list(dispatch)}"
                ),
            )
        return handler(request, job_dir)

    # ------------------------------------------------------------------
    # Legacy interface — not supported on Android
    # ------------------------------------------------------------------

    def run(self, request: TaskRequest, job_dir: Path) -> RuntimeResult:
        """
        Not supported — AndroidRuntime only speaks the protocol-level interface.
        Use execute() with a capability-addressed ActionRequest instead.
        """
        started = _utc_now()
        return RuntimeResult(
            exit_code=1,
            stdout="",
            stderr=(
                "AndroidRuntime does not support the generic TaskRequest/run() path. "
                "Use execute() with ActionRequest and a ui.*, app.*, or screen.* capability."
            ),
            started_at=started,
            finished_at=_utc_now(),
        )

    # ------------------------------------------------------------------
    # ADB helpers
    # ------------------------------------------------------------------

    def _adb(self, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
        """Build and run an ADB command, returning the CompletedProcess."""
        cmd = [self.config.android_adb_path]
        if self.config.android_device_serial:
            cmd.extend(["-s", self.config.android_device_serial])
        cmd.extend(args)
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=os.environ.copy(),
        )

    # ------------------------------------------------------------------
    # Capability handlers
    # ------------------------------------------------------------------

    def _tap(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        x = request.get_param("x")
        y = request.get_param("y")
        if x is None or y is None:
            return ActionResponse(
                status="failed", output={}, error="ui.tap requires 'x' and 'y' params"
            )
        result = self._adb("shell", "input", "tap", str(x), str(y),
                           timeout=request.timeout_seconds)
        return _adb_response(result, REVERSIBILITY_EXTERNAL)

    def _swipe(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        x1 = request.get_param("x1")
        y1 = request.get_param("y1")
        x2 = request.get_param("x2")
        y2 = request.get_param("y2")
        if any(v is None for v in (x1, y1, x2, y2)):
            return ActionResponse(
                status="failed",
                output={},
                error="ui.swipe requires 'x1', 'y1', 'x2', 'y2' params",
            )
        duration_ms = request.get_param("duration_ms", 300)
        result = self._adb(
            "shell", "input", "swipe",
            str(x1), str(y1), str(x2), str(y2), str(duration_ms),
            timeout=request.timeout_seconds,
        )
        return _adb_response(result, REVERSIBILITY_EXTERNAL)

    def _launch(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        package = request.get_param("package")
        if not package:
            return ActionResponse(
                status="failed", output={}, error="app.launch requires 'package' param"
            )
        activity = request.get_param("activity", "")
        component = f"{package}/{activity}" if activity else package
        result = self._adb(
            "shell", "am", "start", "-n" if activity else "-a",
            component if activity else "android.intent.action.MAIN",
            *([] if activity else ["-c", "android.intent.category.LAUNCHER", package]),
            timeout=request.timeout_seconds,
        )
        return _adb_response(result, REVERSIBILITY_EXTERNAL)

    def _install(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        apk_path = request.get_param("apk_path")
        if not apk_path:
            return ActionResponse(
                status="failed", output={}, error="app.install requires 'apk_path' param"
            )
        # Resolve path relative to workspace root (enforce workspace confinement)
        from core.policy import PolicyError
        workspace = self.config.workspace_root.resolve()
        resolved = (workspace / apk_path).resolve()
        try:
            resolved.relative_to(workspace)
        except ValueError:
            return ActionResponse(
                status="failed",
                output={},
                error=f"path traversal detected: '{apk_path}' is outside workspace",
            )
        replace = request.get_param("replace_existing", False)
        adb_args = ["install"]
        if replace:
            adb_args.append("-r")
        adb_args.append(str(resolved))
        result = self._adb(*adb_args, timeout=request.timeout_seconds)
        return _adb_response(result, REVERSIBILITY_NONE)

    def _screenshot(self, request: ActionRequest, job_dir: Path) -> ActionResponse:
        output_path = request.get_param("output_path", "screenshot.png")
        # Resolve & confine to workspace
        workspace = self.config.workspace_root.resolve()
        dest = (workspace / output_path).resolve()
        try:
            dest.relative_to(workspace)
        except ValueError:
            return ActionResponse(
                status="failed",
                output={},
                error=f"path traversal detected: '{output_path}' is outside workspace",
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Pull screenshot: adb exec-out screencap -p > dest
        cmd = [self.config.android_adb_path]
        if self.config.android_device_serial:
            cmd.extend(["-s", self.config.android_device_serial])
        cmd.extend(["exec-out", "screencap", "-p"])
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=request.timeout_seconds,
                check=False,
                env=os.environ.copy(),
            )
        except subprocess.TimeoutExpired:
            return ActionResponse(
                status="failed", output={}, error="screen.capture timed out"
            )
        if proc.returncode != 0:
            return ActionResponse(
                status="failed",
                output={"exit_code": proc.returncode, "stderr": proc.stderr.decode(errors="replace")},
                error="screencap command failed",
            )
        dest.write_bytes(proc.stdout)
        return ActionResponse(
            status="succeeded",
            output={"path": str(dest.relative_to(workspace)), "size_bytes": len(proc.stdout)},
            reversibility=REVERSIBILITY_LOCAL,
        )


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------


def _adb_response(result: subprocess.CompletedProcess, reversibility: str) -> ActionResponse:
    """Translate a CompletedProcess from an ADB call into an ActionResponse."""
    succeeded = result.returncode == 0
    return ActionResponse(
        status="succeeded" if succeeded else "failed",
        output={
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        },
        reversibility=reversibility,
        error=result.stderr if not succeeded else None,
    )
