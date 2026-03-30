from typing import List, TYPE_CHECKING

from core.models import TaskRequest
from runtime.docker_runtime import DockerRuntime, _sandbox_id

if TYPE_CHECKING:
    from core.protocol import CapabilityManifest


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
            sandbox_id=_sandbox_id(self.config, "gvisor"),
            platform="linux",
            isolation="gvisor",
            capabilities=[
                Capability(
                    id="exec.shell",
                    description=(
                        "Run commands inside a Docker + gVisor (runsc) container. "
                        "All syscalls are intercepted by a user-space kernel, "
                        "providing stronger isolation than plain Docker namespaces."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
                Capability(
                    id="exec.gvisor",
                    description=(
                        "gVisor-specific execution: syscall interception via runsc. "
                        "Supports the same resource limits as exec.container."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
            ],
        )

    def _build_docker_cmd(self, request: TaskRequest) -> List[str]:
        cmd = super()._build_docker_cmd(request)
        # Insert --runtime <flag> right after "docker run" (index 2)
        cmd.insert(2, self.config.gvisor_runtime_flag)
        cmd.insert(2, "--runtime")
        return cmd
