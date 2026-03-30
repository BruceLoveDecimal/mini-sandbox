from typing import List, TYPE_CHECKING

from core.models import TaskRequest
from runtime.docker_runtime import DockerRuntime, _sandbox_id

if TYPE_CHECKING:
    from core.protocol import CapabilityManifest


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
            sandbox_id=_sandbox_id(self.config, "firecracker"),
            platform="linux",
            isolation="microvm",
            capabilities=[
                Capability(
                    id="exec.shell",
                    description=(
                        "Run commands inside a Firecracker microVM via Kata Containers. "
                        "Each task gets a dedicated guest kernel — strongest isolation level."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
                Capability(
                    id="exec.microvm",
                    description=(
                        "Firecracker-specific execution: hardware microVM isolation "
                        "with a separate guest kernel per task (kata-fc)."
                    ),
                    reversibility=REVERSIBILITY_LOCAL,
                    params_schema=_exec_shell_schema,
                ),
            ],
        )

    def _build_docker_cmd(self, request: TaskRequest) -> List[str]:
        cmd = super()._build_docker_cmd(request)
        # Insert --runtime <flag> right after "docker run" (index 2)
        cmd.insert(2, self.config.firecracker_runtime_flag)
        cmd.insert(2, "--runtime")
        return cmd
