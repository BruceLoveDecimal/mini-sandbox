from typing import List

from core.models import TaskRequest
from runtime.docker_runtime import DockerRuntime


class FirecrackerRuntime(DockerRuntime):
    """Docker + Kata Containers with Firecracker VMM backend.

    Each container runs inside an isolated Firecracker microVM, providing
    hardware-level isolation with a separate guest kernel per task.

    Host prerequisites:
        sudo kata-manager install   # installs Kata + Firecracker VMM
        # Adds kata-fc to /etc/docker/daemon.json automatically
        sudo systemctl reload docker

    Verify:
        docker run --runtime kata-fc hello-world
    """

    def _build_docker_cmd(self, request: TaskRequest) -> List[str]:
        cmd = super()._build_docker_cmd(request)
        # Insert --runtime <flag> right after "docker run" (index 2)
        cmd.insert(2, self.config.firecracker_runtime_flag)
        cmd.insert(2, "--runtime")
        return cmd
