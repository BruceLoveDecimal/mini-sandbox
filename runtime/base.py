from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from core.models import RuntimeResult, TaskRequest

if TYPE_CHECKING:
    from core.protocol import ActionRequest, ActionResponse, CapabilityManifest


class Runtime(ABC):
    """
    Base class for all sandbox runtime backends.

    Protocol-level interface (capability-addressed):
        capabilities() → CapabilityManifest   what this runtime can do
        execute()      → ActionResponse        unified action dispatch

    Legacy interface (kept for backward compatibility):
        run()          → RuntimeResult

    The default execute() implementation bridges ActionRequest → TaskRequest
    → run() for 'exec.shell' actions, so existing runtimes only need to add
    capabilities() and their existing run() continues to work.
    """

    @abstractmethod
    def capabilities(self) -> "CapabilityManifest":
        """Return the capability manifest for this runtime instance."""
        raise NotImplementedError

    def execute(self, request: "ActionRequest", job_dir: Path) -> "ActionResponse":
        """
        Execute a capability-addressed action.

        Default implementation: translates ActionRequest → TaskRequest and
        delegates to run().  Only 'exec.shell' is handled by this bridge;
        runtimes with additional capabilities should override this method.
        """
        from core.protocol import ActionResponse, REVERSIBILITY_LOCAL

        if request.capability_id != "exec.shell":
            return ActionResponse(
                status="failed",
                error=(
                    f"capability '{request.capability_id}' is not handled by the "
                    "default execute() bridge — override execute() in the runtime subclass"
                ),
            )

        task_req = TaskRequest(
            command=request.get_param("command", []),
            cwd=request.get_param("cwd", "."),
            env=request.get_param("env", {}),
            timeout_seconds=request.timeout_seconds,
            network_disabled=request.get_param("network_disabled", False),
        )
        result = self.run(task_req, job_dir)
        return ActionResponse(
            status="succeeded" if result.exit_code == 0 else "failed",
            output={
                "exit_code": result.exit_code,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "started_at": result.started_at,
                "finished_at": result.finished_at,
            },
            reversibility=REVERSIBILITY_LOCAL,
            error=result.stderr if result.exit_code != 0 else None,
        )

    @abstractmethod
    def run(self, request: TaskRequest, job_dir: Path) -> RuntimeResult:
        """Legacy interface — run a command and return a RuntimeResult."""
        raise NotImplementedError
