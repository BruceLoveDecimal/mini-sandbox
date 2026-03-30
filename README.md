# mini-sandbox

`mini-sandbox` is a minimal sandbox framework with four core pieces:

- `Filesystem`: confined file operations under a workspace root
- `Runtime`: local and Docker-backed command execution
- `CDO`: Command Dispatch Orchestrator for task lifecycle and audit
- `MCP`: a lightweight JSON-RPC server over stdio for tool/resource access

## Milestones

| # | Milestone | Status |
|---|-----------|--------|
| M1 | **Core sandbox framework** — CDO task lifecycle, SandboxPolicy, SandboxFileSystem, Sandbox facade | ✅ Done |
| M2 | **Multi-runtime backends** — Local, Docker, gVisor (`runsc`), Firecracker (`kata-fc`) | ✅ Done |
| M3 | **Security hardening** — shell-wrapper bypass detection, Docker resource limits, atomic `task.json` writes, MCP graceful shutdown | ✅ Done |
| M4 | **Reliability & ops** — concurrent-task semaphore, workspace TTL cleanup, `task.list` API | ✅ Done |
| M5 | **Interface layer** — CLI (`fs`, `run`, `task-status`, `--runtime`), MCP Server (JSON-RPC 2.0) | ✅ Done |
| M6 | **Test coverage** — 82 unit/integration tests across all layers; new runtimes mocked, no hardware required | ✅ Done |
| M7 | Streaming output (real-time stdout during task execution) | Planned |
| M8 | Docker container pool (reuse containers to reduce startup latency) | Planned |
| M9 | Direct Firecracker REST API (bypass Docker, pure microVM control) | Planned |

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
│  ├─ local.py
│  ├─ docker_runtime.py
│  ├─ gvisor_runtime.py
│  └─ firecracker_runtime.py
├─ tests/
│  ├─ test_cdo.py
│  ├─ test_filesystem.py
│  ├─ test_firecracker_runtime.py
│  ├─ test_gvisor_runtime.py
│  ├─ test_policy.py
│  └─ test_sandbox.py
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
  - `tools/call` — includes `task.list` for querying all historical task records
  - `resources/list`
  - `resources/read`
  - `ping`

## Running Tests

```bash
python3 -m pytest tests/ -v
```

All tests use only the local runtime and the Python standard library — no Docker required.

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
- records outputs and metadata in `task.json` using atomic writes (temp file + `os.replace`)
- enforces a configurable concurrent-task limit via a semaphore (`SandboxConfig.max_concurrent_tasks`, default 4)
- provides `list_tasks()` to enumerate all historical task records
- provides `cleanup_old_jobs(ttl_seconds)` to remove job directories older than the configured TTL

## Runtime Modes

| Backend | Flag | Isolation | Prerequisite |
|---------|------|-----------|--------------|
| `local` | — | None (host process) | — |
| `docker` | — | Linux namespaces + cgroups | Docker daemon |
| `gvisor` | `--runtime runsc` | User-space kernel (syscall interception) | [gVisor](https://gvisor.dev/docs/user_guide/install/) installed & registered |
| `firecracker` | `--runtime kata-fc` | Hardware microVM (separate guest kernel) | [Kata Containers](https://katacontainers.io/) with Firecracker VMM |

Isolation strength: `local` < `docker` < `gvisor` < `firecracker`

Docker-based runtimes share the same resource limits, configurable via `SandboxConfig`:
`docker_memory_limit` (default `256m`), `docker_cpu_limit` (default `1.0`), `docker_pids_limit` (default `64`).

The runtime is selected via `SandboxConfig.runtime_backend` or the CLI `--runtime` flag.

## Security Model

All filesystem operations are confined to:

```text
mini-sandbox/workspace
```

The filesystem layer normalizes the requested path and rejects traversal attempts such as `../`.

`SandboxPolicy` enforces:

- **Command blocklist** — rejects commands whose first token matches a blocked prefix (default: `rm`, `shutdown`, `reboot`, `mkfs`).
- **Shell-wrapper bypass detection** — when the executable is a shell interpreter (`bash`, `sh`, `zsh`, etc.) with a `-c` flag, the sub-command string is also checked against the blocklist.
- **Timeout limits** — enforces a per-request maximum (`SandboxConfig.max_timeout_seconds`, default 300 s).
- **File size limits** — rejects writes larger than `SandboxConfig.max_file_size_bytes` (default 1 MB).

## Notes

- The MCP implementation here is intentionally minimal and line-oriented.
- Docker execution expects a local Docker CLI and daemon to be available.
- The code uses only the Python standard library.
