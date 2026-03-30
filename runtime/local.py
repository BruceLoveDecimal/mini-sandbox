import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from core.models import RuntimeResult, SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from runtime.base import Runtime

if TYPE_CHECKING:
    from core.protocol import CapabilityManifest

# Stable sandbox_id derived from the workspace path (no random drift across calls).
def _sandbox_id(config: SandboxConfig) -> str:
    return f"local-{abs(hash(str(config.workspace_root))) % 0xFFFF:04x}"


class LocalRuntime(Runtime):
    def __init__(self, config: SandboxConfig, policy: SandboxPolicy) -> None:
        self.config = config
        self.policy = policy

    def capabilities(self) -> "CapabilityManifest":
        from core.protocol import Capability, CapabilityManifest, REVERSIBILITY_LOCAL

        return CapabilityManifest(
            sandbox_id=_sandbox_id(self.config),
            platform="linux",
            isolation="none",
            capabilities=[
                Capability(
                    id="exec.shell",
                    description=(
                        "Run shell commands directly on the host process. "
                        "No container or VM boundary — lowest isolation level."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema={
                        "type": "object",
                        "properties": {
                            "command": {"type": "array", "items": {"type": "string"}},
                            "cwd": {"type": "string"},
                            "env": {"type": "object", "additionalProperties": {"type": "string"}},
                            "network_disabled": {"type": "boolean"},
                        },
                        "required": ["command"],
                    },
                ),
            ],
        )

    def run(self, request: TaskRequest, job_dir: Path) -> RuntimeResult:
        working_dir = (self.config.workspace_root / request.cwd).resolve()
        SandboxPolicy.validate_workspace_path(self.config.workspace_root, working_dir)
        started_at = datetime.now(timezone.utc).isoformat()
        completed = subprocess.run(
            request.command,
            cwd=working_dir,
            env={**os.environ, **request.env},
            capture_output=True,
            text=True,
            timeout=request.timeout_seconds,
            check=False,
        )
        finished_at = datetime.now(timezone.utc).isoformat()
        return RuntimeResult(
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            started_at=started_at,
            finished_at=finished_at,
        )
