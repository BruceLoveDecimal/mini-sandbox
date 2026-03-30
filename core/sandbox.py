from pathlib import Path
from typing import Any, Dict, List, Optional

from core.cdo import CommandDispatchOrchestrator
from core.models import SandboxConfig, TaskRequest
from core.policy import SandboxPolicy
from core.protocol import ActionRequest, CapabilityManifest, PermissionGrant, PermissionRequest
from fs.filesystem import SandboxFileSystem
from runtime.android_runtime import AndroidRuntime
from runtime.docker_runtime import DockerRuntime
from runtime.firecracker_runtime import FirecrackerRuntime
from runtime.gvisor_runtime import GvisorRuntime
from runtime.local import LocalRuntime


class Sandbox:
    def __init__(self, config: SandboxConfig) -> None:
        self.config = config
        self.config.workspace_root.mkdir(parents=True, exist_ok=True)
        self.fs = SandboxFileSystem(config)
        self.policy = SandboxPolicy(config)
        self.runtime = self._build_runtime()
        self.cdo = CommandDispatchOrchestrator(config, self.runtime, self.policy)

    def _build_runtime(self):
        backend = self.config.runtime_backend
        if backend == "docker":
            return DockerRuntime(self.config, self.policy)
        if backend == "gvisor":
            return GvisorRuntime(self.config, self.policy)
        if backend == "firecracker":
            return FirecrackerRuntime(self.config, self.policy)
        if backend == "android":
            return AndroidRuntime(self.config, self.policy)
        return LocalRuntime(self.config, self.policy)

    def list_dir(self, path: str = ".") -> Dict[str, Any]:
        return self.fs.list_dir(path)

    def read_file(self, path: str) -> Dict[str, Any]:
        return self.fs.read_file(path)

    def write_file(self, path: str, content: str) -> Dict[str, Any]:
        self.policy.validate_file_size(content)
        return self.fs.write_file(path, content)

    def run_command(
        self,
        command: List[str],
        cwd: str = ".",
        env: Optional[Dict[str, str]] = None,
        timeout_seconds: Optional[int] = None,
        network_disabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        request = TaskRequest(
            command=command,
            cwd=cwd,
            env=env or {},
            timeout_seconds=timeout_seconds or self.config.default_timeout_seconds,
            network_disabled=(
                self.config.default_network_disabled
                if network_disabled is None
                else network_disabled
            ),
        )
        record = self.cdo.submit(request)
        return record.to_dict()

    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        return self.cdo.get_task(task_id).to_dict()

    def list_tasks(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.cdo.list_tasks()]

    # ------------------------------------------------------------------
    # Protocol-level interface
    # ------------------------------------------------------------------

    def discover_capabilities(self) -> Dict[str, Any]:
        """Return the capability manifest for the currently configured runtime."""
        return self.runtime.capabilities().to_dict()

    def negotiate_permission(
        self, capability_id: str, params: Dict[str, Any], reason: str = ""
    ) -> Dict[str, Any]:
        """
        Ask whether a capability action is permitted before executing it.
        Returns a PermissionGrant dict with 'granted', 'capability_id', 'reason'.
        """
        perm_req = PermissionRequest(
            capability_id=capability_id, params=params, reason=reason
        )
        grant: PermissionGrant = self.cdo.negotiate_permission(perm_req)
        return grant.to_dict()

    def execute_action(
        self,
        capability_id: str,
        params: Dict[str, Any],
        timeout_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Execute a capability-addressed action via the protocol layer.
        Runs permission negotiation before dispatch.
        """
        action_req = ActionRequest(
            capability_id=capability_id,
            params=params,
            timeout_seconds=timeout_seconds or self.config.default_timeout_seconds,
        )
        record = self.cdo.execute_action(action_req)
        return record.to_dict()

    def cleanup_jobs(self, ttl_seconds: Optional[int] = None) -> Dict[str, Any]:
        removed = self.cdo.cleanup_old_jobs(ttl_seconds)
        return {"removed": removed}

    def describe_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": "fs.list_dir",
                "description": "List files inside the workspace",
                "inputSchema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                },
            },
            {
                "name": "fs.read_file",
                "description": "Read a file from the workspace",
                "inputSchema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
            {
                "name": "fs.write_file",
                "description": "Write a file inside the workspace",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            },
            {
                "name": "exec.run",
                "description": "Run a command in the configured runtime",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "array", "items": {"type": "string"}},
                        "cwd": {"type": "string"},
                        "timeout_seconds": {"type": "integer"},
                        "network_disabled": {"type": "boolean"},
                    },
                    "required": ["command"],
                },
            },
            {
                "name": "task.status",
                "description": "Get a task execution record",
                "inputSchema": {
                    "type": "object",
                    "properties": {"task_id": {"type": "string"}},
                    "required": ["task_id"],
                },
            },
            {
                "name": "task.list",
                "description": "List all task records ordered by creation time",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "sandbox.capabilities",
                "description": "Return the capability manifest for the current runtime",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "sandbox.negotiate",
                "description": "Check whether a capability action is permitted before executing",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "capability_id": {"type": "string"},
                        "params": {"type": "object"},
                        "reason": {"type": "string"},
                    },
                    "required": ["capability_id"],
                },
            },
            {
                "name": "sandbox.execute",
                "description": "Execute a capability-addressed action via the protocol layer",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "capability_id": {"type": "string"},
                        "params": {"type": "object"},
                        "timeout_seconds": {"type": "integer"},
                    },
                    "required": ["capability_id", "params"],
                },
            },
        ]

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if name == "fs.list_dir":
            return self.list_dir(arguments.get("path", "."))
        if name == "fs.read_file":
            return self.read_file(arguments["path"])
        if name == "fs.write_file":
            return self.write_file(arguments["path"], arguments["content"])
        if name == "exec.run":
            return self.run_command(
                command=arguments["command"],
                cwd=arguments.get("cwd", "."),
                timeout_seconds=arguments.get(
                    "timeout_seconds", self.config.default_timeout_seconds
                ),
                network_disabled=arguments.get("network_disabled"),
            )
        if name == "task.status":
            return self.get_task_status(arguments["task_id"])
        if name == "task.list":
            return {"tasks": self.list_tasks()}
        if name == "sandbox.capabilities":
            return self.discover_capabilities()
        if name == "sandbox.negotiate":
            return self.negotiate_permission(
                capability_id=arguments["capability_id"],
                params=arguments.get("params", {}),
                reason=arguments.get("reason", ""),
            )
        if name == "sandbox.execute":
            return self.execute_action(
                capability_id=arguments["capability_id"],
                params=arguments["params"],
                timeout_seconds=arguments.get("timeout_seconds"),
            )
        raise ValueError(f"unknown tool: {name}")

    def list_resources(self) -> List[Dict[str, str]]:
        return [
            {
                "uri": "sandbox://workspace",
                "name": "workspace-root",
                "description": str(self.config.workspace_root),
            },
            {
                "uri": "sandbox://jobs",
                "name": "jobs-root",
                "description": str(self.config.workspace_root / "jobs"),
            },
        ]

    def read_resource(self, uri: str) -> Dict[str, Any]:
        if uri == "sandbox://workspace":
            return {"uri": uri, "path": str(self.config.workspace_root)}
        if uri == "sandbox://jobs":
            jobs = self.list_dir("jobs")
            return {"uri": uri, "entries": jobs["entries"]}
        if uri.startswith("sandbox://file/"):
            relative_path = uri.removeprefix("sandbox://file/")
            return {"uri": uri, "content": self.read_file(relative_path)["content"]}
        raise ValueError(f"unknown resource: {uri}")
