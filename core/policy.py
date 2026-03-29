from pathlib import Path
from typing import List

from core.models import SandboxConfig, TaskRequest


class PolicyError(ValueError):
    """Raised when a policy rule is violated."""


# Shell interpreters that accept -c <sub-command>; used to detect bypass attempts.
_SHELL_INTERPRETERS = frozenset(["bash", "sh", "zsh", "dash", "ksh", "fish", "tcsh"])


class SandboxPolicy:
    def __init__(self, config: SandboxConfig) -> None:
        self.config = config

    def validate_timeout(self, timeout_seconds: int) -> int:
        if timeout_seconds <= 0:
            raise PolicyError("timeout_seconds must be greater than zero")
        if timeout_seconds > self.config.max_timeout_seconds:
            raise PolicyError(
                f"timeout_seconds exceeds max limit {self.config.max_timeout_seconds}"
            )
        return timeout_seconds

    def validate_command(self, request: TaskRequest) -> None:
        if not request.command:
            raise PolicyError("command must not be empty")
        first = request.command[0].strip().lower()
        if first in self.config.blocked_command_prefixes:
            raise PolicyError(f"command prefix blocked by policy: {first}")

        # Detect shell-wrapper bypass: e.g. ["bash", "-c", "rm -rf /"]
        if first in _SHELL_INTERPRETERS:
            self._validate_shell_subcommand(request.command)

        self.validate_timeout(request.timeout_seconds)

    def _validate_shell_subcommand(self, command: List[str]) -> None:
        """Check the sub-command string passed via -c for blocked prefixes."""
        try:
            c_index = command.index("-c")
        except ValueError:
            return
        if c_index + 1 >= len(command):
            return
        sub_cmd_str = command[c_index + 1].strip()
        if not sub_cmd_str:
            return
        sub_first = sub_cmd_str.split()[0].lower()
        if sub_first in self.config.blocked_command_prefixes:
            raise PolicyError(f"sub-command prefix blocked by policy: {sub_first}")

    def validate_file_size(self, content: str) -> None:
        size = len(content.encode("utf-8"))
        if size > self.config.max_file_size_bytes:
            raise PolicyError(
                f"file content too large: {size} > {self.config.max_file_size_bytes}"
            )

    @staticmethod
    def validate_workspace_path(root: Path, candidate: Path) -> None:
        resolved_root = root.resolve()
        resolved_candidate = candidate.resolve()
        if resolved_root not in [resolved_candidate, *resolved_candidate.parents]:
            raise PolicyError(f"path escapes workspace root: {candidate}")
