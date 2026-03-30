from typing import List

from core.models import TaskRequest
from runtime.docker_runtime import DockerRuntime


class GvisorRuntime(DockerRuntime):
    """Docker + gVisor (runsc) runtime.

    gVisor intercepts application syscalls and acts as a user-space guest kernel,
    providing stronger isolation than standard Docker namespaces without a full VM.

    Host prerequisites:
        sudo apt-get install runsc
        sudo runsc install          # registers runsc as a Docker runtime
        sudo systemctl reload docker

    Verify:
        docker run --runtime runsc hello-world
    """

    def _build_docker_cmd(self, request: TaskRequest) -> List[str]:
        cmd = super()._build_docker_cmd(request)
        # Insert --runtime <flag> right after "docker run" (index 2)
        cmd.insert(2, self.config.gvisor_runtime_flag)
        cmd.insert(2, "--runtime")
        return cmd
