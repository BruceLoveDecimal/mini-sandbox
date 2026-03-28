# mini-sandbox

`mini-sandbox` is a minimal sandbox framework with four core pieces:

- `Filesystem`: confined file operations under a workspace root
- `Runtime`: local and Docker-backed command execution
- `CDO`: Command Dispatch Orchestrator for task lifecycle and audit
- `MCP`: a lightweight JSON-RPC server over stdio for tool/resource access

## Architecture

```text
Client/Agent -> MCP Server / CLI -> CDO -> Filesystem / Runtime
                                          -> Workspace jobs/<task_id>
                                          -> Local process or Docker container
```

## Project Layout

```text
mini-sandbox/
├─ api/
│  ├─ cli.py
│  └─ mcp_server.py
├─ core/
│  ├─ cdo.py
│  ├─ models.py
│  ├─ policy.py
│  └─ sandbox.py
├─ fs/
│  └─ filesystem.py
├─ runtime/
│  ├─ base.py
│  ├─ docker_runtime.py
│  └─ local.py
├─ workspace/
│  └─ jobs/
├─ deploy/
│  ├─ Dockerfile
│  └─ docker-compose.yml
└─ README.md
```

## Capabilities

- Constrained file reads and writes under `workspace/`
- Task-oriented command execution with timeout, audit logs, and status tracking
- Runtime abstraction with both local and Docker implementations
- Minimal MCP endpoints:
  - `tools/list`
  - `tools/call`
  - `resources/list`
  - `resources/read`
  - `ping`

## Quick Start

### 1. Local CLI

From the repository root:

```powershell
Set-Location mini-sandbox
python -m api.cli fs list
python -m api.cli fs write demo.txt "hello sandbox"
python -m api.cli fs read demo.txt
python -m api.cli run -- echo hello
```

On Windows PowerShell, if you want to pass multiple command tokens cleanly:

```powershell
python -m api.cli run -- python -c "print('hi')"
```

### 2. MCP Server

```powershell
Set-Location mini-sandbox
python -m api.mcp_server
```

Send one JSON-RPC request per line through stdio.

Example request:

```json
{"jsonrpc":"2.0","id":"1","method":"tools/list","params":{}}
```

Example tool call:

```json
{
  "jsonrpc": "2.0",
  "id": "2",
  "method": "tools/call",
  "params": {
    "name": "fs.write_file",
    "arguments": {
      "path": "demo.txt",
      "content": "hello from mcp"
    }
  }
}
```

### 3. Docker Deployment

Build:

```powershell
docker build -f mini-sandbox/deploy/Dockerfile -t mini-sandbox:latest .
```

Run:

```powershell
docker compose -f mini-sandbox/deploy/docker-compose.yml up --build
```

## CDO Responsibilities

`core/cdo.py` acts as the command dispatch orchestrator:

- creates task ids
- allocates per-task workspaces under `workspace/jobs/<task_id>`
- validates requests through policy checks
- dispatches to a selected runtime
- records outputs and metadata in `task.json`

## Runtime Modes

- `local`: useful for development and debugging
- `docker`: useful for isolation and resource controls

The runtime is configured through `SandboxConfig.runtime_backend`.

## File Safety Model

All filesystem operations are confined to:

```text
mini-sandbox/workspace
```

The filesystem layer normalizes the requested path and rejects traversal attempts such as `../`.

## Notes

- The MCP implementation here is intentionally minimal and line-oriented.
- Docker execution expects a local Docker CLI and daemon to be available.
- The code uses only the Python standard library.
