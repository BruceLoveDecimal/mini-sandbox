from pathlib import Path
from typing import Any, Dict, List

from core.models import SandboxConfig
from core.policy import SandboxPolicy


class SandboxFileSystem:
    def __init__(self, config: SandboxConfig) -> None:
        self.config = config
        self.root = self.config.workspace_root
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve_path(self, relative_path: str) -> Path:
        candidate = (self.root / relative_path).resolve()
        SandboxPolicy.validate_workspace_path(self.root, candidate)
        return candidate

    def list_dir(self, relative_path: str = ".") -> Dict[str, Any]:
        path = self.resolve_path(relative_path)
        if not path.exists():
            raise FileNotFoundError(relative_path)
        if not path.is_dir():
            raise NotADirectoryError(relative_path)

        entries: List[Dict[str, Any]] = []
        for child in sorted(path.iterdir(), key=lambda item: item.name.lower()):
            entries.append(
                {
                    "name": child.name,
                    "path": str(child.relative_to(self.root)).replace("\\", "/"),
                    "is_dir": child.is_dir(),
                    "size": child.stat().st_size if child.exists() else 0,
                }
            )
        return {"path": str(path), "entries": entries}

    def read_file(self, relative_path: str) -> Dict[str, Any]:
        path = self.resolve_path(relative_path)
        if not path.exists():
            raise FileNotFoundError(relative_path)
        if not path.is_file():
            raise IsADirectoryError(relative_path)
        return {
            "path": str(path),
            "content": path.read_text(encoding="utf-8"),
        }

    def write_file(self, relative_path: str, content: str) -> Dict[str, Any]:
        path = self.resolve_path(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return {
            "path": str(path),
            "bytes_written": len(content.encode("utf-8")),
        }
