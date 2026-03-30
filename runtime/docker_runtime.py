import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import List, TYPE_CHECKING

from core.models import RuntimeResult, SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from runtime.base import Runtime

if TYPE_CHECKING:
    from core.protocol import CapabilityManifest


def _sandbox_id(config: SandboxConfig, prefix: str = "docker") -> str:
    return f"{prefix}-{abs(hash(str(config.workspace_root))) % 0xFFFF:04x}"


class DockerRuntime(Runtime):
    def __init__(self, config: SandboxConfig, policy: SandboxPolicy) -> None:
        self.config = config
        self.policy = policy

    def capabilities(self) -> "CapabilityManifest":
        from core.protocol import Capability, CapabilityManifest, REVERSIBILITY_LOCAL

        _exec_shell_schema = {
            "type": "object",
            "properties": {
                "command": {"type": "array", "items": {"type": "string"}},
                "cwd": {"type": "string"},
                "env": {"type": "object", "additionalProperties": {"type": "string"}},
                "network_disabled": {"type": "boolean"},
            },
            "required": ["command"],
        }
        return CapabilityManifest(
            sandbox_id=_sandbox_id(self.config),
            platform="linux",
            isolation="docker",
            capabilities=[
                Capability(
                    id="exec.shell",
                    description=(
                        "Run commands inside a Docker container with configurable "
                        "memory, CPU, and PID limits."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
                Capability(
                    id="exec.container",
                    description=(
                        "Docker-specific execution: exposes container resource limits "
                        "(memory, cpus, pids-limit) defined in SandboxConfig."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
            ],
        )

    def run(self, request: TaskRequest, job_dir: Path) -> RuntimeResult:
        working_dir = (self.config.workspace_root / request.cwd).resolve()
        SandboxPolicy.validate_workspace_path(self.config.workspace_root, working_dir)

        docker_cmd = self._build_docker_cmd(request)

        started_at = datetime.now(timezone.utc).isoformat()
        completed = subprocess.run(
            docker_cmd,
            cwd=str(job_dir),
            env=os.environ.copy(),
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

    def _build_docker_cmd(self, request: TaskRequest) -> List[str]:
        """Build the docker run command list. Subclasses may override to inject
        a --runtime flag (e.g. gVisor, Kata/Firecracker) before the image name."""
        mount_root = str(self.config.workspace_root.resolve())
        workdir_in_container = "/workspace/" + Path(request.cwd).as_posix().lstrip("./")
        if workdir_in_container == "/workspace/":
            workdir_in_container = "/workspace"

        cmd = [
            "docker",
            "run",
            "--rm",
            "--workdir",
            workdir_in_container,
            "--volume",
            f"{mount_root}:/workspace",
            "--user",
            "1000:1000",
            "--memory",
            self.config.docker_memory_limit,
            "--cpus",
            str(self.config.docker_cpu_limit),
            "--pids-limit",
            str(self.config.docker_pids_limit),
        ]

        if request.network_disabled:
            cmd.extend(["--network", "none"])

        for key, value in request.env.items():
            cmd.extend(["--env", f"{key}={value}"])

        cmd.extend([self.config.docker_image, *request.command])
        return cmd
