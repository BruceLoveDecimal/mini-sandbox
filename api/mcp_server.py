import json
import sys
from pathlib import Path
from typing import Any, Dict

from core.models import SandboxConfig
from core.sandbox import Sandbox


class MCPServer:
    def __init__(self) -> None:
        base_dir = Path(__file__).resolve().parents[1]
        config = SandboxConfig(workspace_root=base_dir / "workspace")
        self.sandbox = Sandbox(config)

    def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")

        try:
            if method == "ping":
                result = {"ok": True}
            elif method == "tools/list":
                result = {"tools": self.sandbox.describe_tools()}
            elif method == "tools/call":
                result = self._handle_tool_call(params)
            elif method == "resources/list":
                result = {"resources": self.sandbox.list_resources()}
            elif method == "resources/read":
                result = self._handle_resource_read(params)
            elif method == "sandbox/capabilities":
                result = self.sandbox.discover_capabilities()
            elif method == "sandbox/negotiate":
                result = self._handle_negotiate(params)
            elif method == "sandbox/execute":
                result = self._handle_execute(params)
            elif method == "initialize":
                result = {
                    "serverInfo": {"name": "mini-sandbox-mcp", "version": "0.1.0"},
                    "capabilities": {"tools": {}, "resources": {}},
                }
            else:
                return self._error_response(request_id, -32601, f"Method not found: {method}")

            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }
        except Exception as exc:  # noqa: BLE001
            return self._error_response(request_id, -32000, str(exc))

    def _handle_tool_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments", {})
        return self.sandbox.call_tool(name=name, arguments=arguments)

    def _handle_resource_read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        uri = params.get("uri")
        return self.sandbox.read_resource(uri)

    def _handle_negotiate(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return self.sandbox.negotiate_permission(
            capability_id=params.get("capability_id", ""),
            params=params.get("params", {}),
            reason=params.get("reason", ""),
        )

    def _handle_execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return self.sandbox.execute_action(
            capability_id=params.get("capability_id", ""),
            params=params.get("params", {}),
            timeout_seconds=params.get("timeout_seconds"),
        )

    @staticmethod
    def _error_response(request_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }


def main() -> None:
    server = MCPServer()
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                response = server._error_response(None, -32700, f"Parse error: {exc}")
            else:
                response = server.handle_request(request)
            try:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except OSError:
                # Client closed the pipe; exit cleanly.
                break
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
