import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from core.models import RuntimeResult, SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from runtime.base import Runtime


class DockerRuntime(Runtime):
    def __init__(self, config: SandboxConfig, policy: SandboxPolicy) -> None:
        self.config = config
        self.policy = policy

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
