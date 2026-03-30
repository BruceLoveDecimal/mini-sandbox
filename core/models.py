from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SandboxConfig:
    workspace_root: Path
    runtime_backend: str = "local"
    docker_image: str = "python:3.11-slim"
    default_timeout_seconds: int = 30
    max_timeout_seconds: int = 300
    default_network_disabled: bool = False
    max_file_size_bytes: int = 1_000_000
    blocked_command_prefixes: List[str] = field(
        default_factory=lambda: ["rm", "shutdown", "reboot", "mkfs"]
    )
    # Docker resource limits
    docker_memory_limit: str = "256m"
    docker_cpu_limit: float = 1.0
    docker_pids_limit: int = 64
    # gVisor runtime flag passed to --runtime (requires runsc installed on host)
    gvisor_runtime_flag: str = "runsc"
    # Firecracker/Kata runtime flag passed to --runtime (requires kata-fc on host)
    firecracker_runtime_flag: str = "kata-fc"
    # Android device serial passed to adb -s (empty = default/only connected device)
    android_device_serial: str = ""
    # Path to the ADB binary (must be on PATH or provide absolute path)
    android_adb_path: str = "adb"
    # Concurrency and cleanup
    max_concurrent_tasks: int = 4
    job_ttl_seconds: int = 3600


@dataclass
class TaskRequest:
    command: List[str]
    cwd: str = "."
    env: Dict[str, str] = field(default_factory=dict)
    timeout_seconds: int = 30
    network_disabled: bool = False


@dataclass
class RuntimeResult:
    exit_code: int
    stdout: str
    stderr: str
    started_at: str
    finished_at: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class TaskRecord:
    task_id: str
    status: str
    request: TaskRequest
    runtime: str
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    job_dir: Optional[str] = None
    result: Optional[RuntimeResult] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        data = asdict(self)
        if self.result is not None:
            data["result"] = self.result.to_dict()
        return data
