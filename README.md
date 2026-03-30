# mini-sandbox

`mini-sandbox` is a minimal sandbox framework — a **passive execution environment** that exposes a protocol-level interface to agent frameworks. The sandbox contains no agent logic; it only executes actions and returns results.

## Architecture

> Interactive diagram: [docs/sandbox-architecture.jsx](docs/sandbox-architecture.jsx)

```mermaid
flowchart TB
    subgraph ext["Agent Frameworks  (external — not part of sandbox)"]
        direction LR
        A1["LangGraph"] ~~~ A2["Claude Agent"] ~~~ A3["AutoGPT"] ~~~ A4["Custom Agent"]
    end

    subgraph sb["SANDBOX SYSTEM BOUNDARY"]
        direction TB
        SDK["Sandbox SDK — Python · Go · REST · gRPC\nAgent frameworks' single entry point"]

        GW["API Gateway — Auth · Routing · Rate Limit · Audit · WebSocket"]

        subgraph proto["Sandbox Protocol  (unified abstract interface)"]
            direction LR
            P1["Lifecycle"] ~~~ P2["Capability"] ~~~ P3["Execute"] ~~~ P4["Observe"] ~~~ P5["Permission"] ~~~ P6["State"]
        end

        subgraph adapters["Runtime Adapters"]
            direction LR
            DA["Docker Adapter\nShellExec · FileOps\nVNC/CDP · Snapshot"]
            AA["Android Adapter\nA11y · Intent\nADB/WS · Screen"]
            MA["···"]
        end

        subgraph runtimes["Execution Runtimes"]
            direction LR
            CR["Container Runtime\nnamespace · cgroup · seccomp · overlay\nLinux Kernel"]
            AR["Android Device\nSELinux · Binder · A11y · Permissions\nAndroid Kernel"]
        end
    end

    ext -->|SDK calls| SDK
    SDK <-->|JSON-RPC / gRPC| GW
    GW <-->|action dispatch| proto
    proto --> DA & AA & MA
    DA --> CR
    AA --> AR
```

**Core principle:** Agent → SDK call → Sandbox executes action → returns result → Agent decides next step.

---

## Milestones

| # | Milestone | Status |
|---|-----------|--------|
| M1 | **Core sandbox framework** — CDO task lifecycle, SandboxPolicy, SandboxFileSystem, Sandbox facade | ✅ Done |
| M2 | **Multi-runtime backends** — Local, Docker, gVisor (`runsc`), Firecracker (`kata-fc`) | ✅ Done |
| M3 | **Security hardening** — shell-wrapper bypass detection, Docker resource limits, atomic `task.json` writes, MCP graceful shutdown | ✅ Done |
| M4 | **Reliability & ops** — concurrent-task semaphore, workspace TTL cleanup, `task.list` API | ✅ Done |
| M5 | **Interface layer** — CLI (`fs`, `run`, `task-status`, `--runtime`), MCP Server (JSON-RPC 2.0) | ✅ Done |
| M6 | **Test coverage** — 117 unit/integration tests across all layers; new runtimes mocked, no hardware required | ✅ Done |
| M7 | **Sandbox Protocol** — capability discovery, unified `ActionRequest`/`ActionResponse`, permission negotiation (two-gate: capability + static policy), reversibility taxonomy | ✅ Done |
| M8 | **Android Adapter** — ADB/WebSocket bridge, A11y UI automation, Intent dispatch, MediaProjection screen capture; exposes `ui.tap`, `ui.swipe`, `app.launch`, `app.install`, `screen.capture` capabilities | Planned |
| M9 | **UnifyFS (SQLite)** — unified SQLite-backed store for all agent-generated intermediate data: config, runtime state, tool call records, audit log, experience; supports atomic checkpoint snapshots and rollback | Planned |
| M10 | Direct Firecracker REST API (bypass Docker, pure microVM control) | Planned |

---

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
│  ├─ protocol.py          ← Sandbox Protocol data structures
│  └─ sandbox.py
├─ fs/
│  └─ filesystem.py
├─ runtime/
│  ├─ base.py              ← capabilities() + execute() bridge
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
│  ├─ test_protocol.py     ← protocol layer tests
│  └─ test_sandbox.py
├─ docs/
│  └─ sandbox-architecture.jsx   ← interactive architecture diagram
├─ workspace/
│  └─ jobs/
├─ deploy/
│  ├─ Dockerfile
│  └─ docker-compose.yml
└─ README.md
```

---

## Sandbox Protocol

The protocol layer (`core/protocol.py`) defines a platform-agnostic communication contract between agent frameworks and sandbox runtimes. Instead of interface-level unification (where all runtimes must be Python subclasses), the protocol provides a **wire-level contract** that any runtime — Linux, Android, WASM — can implement independently.

### Capability Discovery

Each runtime declares what it can do. The agent planner queries this manifest and adapts its execution strategy accordingly — no hardcoded assumptions about what the sandbox supports.

```python
manifest = sandbox.discover_capabilities()
# {
#   "sandbox_id": "local-a3f2",
#   "platform": "linux",
#   "isolation": "none",          # none | docker | gvisor | microvm
#   "capabilities": [
#     { "id": "exec.shell", "reversibility": "local_reversible", ... }
#   ]
# }
```

Isolation levels and their declared capabilities:

| Runtime | `isolation` | Capabilities |
|---------|-------------|-------------|
| `LocalRuntime` | `none` | `exec.shell` |
| `DockerRuntime` | `docker` | `exec.shell`, `exec.container` |
| `GvisorRuntime` | `gvisor` | `exec.shell`, `exec.gvisor` |
| `FirecrackerRuntime` | `microvm` | `exec.shell`, `exec.microvm` |

### Permission Negotiation

Two gates are checked before any action executes — neither is negotiable:

1. **Capability gate** — is the requested capability in the runtime manifest?
2. **Static policy gate** — does `SandboxPolicy` permit the params?

```python
grant = sandbox.negotiate_permission(
    capability_id="exec.shell",
    params={"command": ["bash", "-c", "rm -rf /"]},
)
# { "granted": false, "reason": "sub-command prefix blocked by policy: rm" }
```

### Reversibility Taxonomy

Actions are classified so that the agent planner can decide whether a checkpoint is needed before execution:

| Constant | Value | Examples |
|----------|-------|---------|
| `REVERSIBILITY_LOCAL` | `"local_reversible"` | filesystem writes, in-process state |
| `REVERSIBILITY_EXTERNAL` | `"externally_visible"` | network requests, IPC |
| `REVERSIBILITY_NONE` | `"irreversible"` | physical-world side effects |

### Unified Action Execution

```python
result = sandbox.execute_action(
    capability_id="exec.shell",
    params={"command": ["echo", "hello"], "cwd": "."},
    timeout_seconds=10,
)
# { "status": "succeeded", "result": { "exit_code": 0, "stdout": "hello\n", ... } }
```

---

## Capabilities

- Constrained file reads and writes under `workspace/`
- Task-oriented command execution with timeout, audit logs, and status tracking
- Runtime abstraction: Local, Docker, gVisor, Firecracker
- Sandbox Protocol: capability discovery, permission negotiation, unified action dispatch
- MCP endpoints:
  - `tools/list`
  - `tools/call` — includes `task.list`, `sandbox.capabilities`, `sandbox.negotiate`, `sandbox.execute`
  - `resources/list`
  - `resources/read`
  - `sandbox/capabilities` — JSON-RPC method (protocol-level)
  - `sandbox/negotiate` — JSON-RPC method
  - `sandbox/execute` — JSON-RPC method
  - `ping`

---

## Running Tests

```bash
python3 -m pytest tests/ -v
```

All tests use only the local runtime and the Python standard library — no Docker or hardware required.

---

## Quick Start

### 1. Local CLI

```bash
python -m api.cli fs list
python -m api.cli fs write demo.txt "hello sandbox"
python -m api.cli fs read demo.txt
python -m api.cli run -- echo hello
python -m api.cli --runtime gvisor run -- uname -r
python -m api.cli --runtime firecracker run -- uname -r
```

### 2. MCP Server

```bash
python -m api.mcp_server
```

Send one JSON-RPC request per line through stdio.

**Capability discovery:**
```json
{"jsonrpc":"2.0","id":"1","method":"sandbox/capabilities","params":{}}
```

**Permission negotiation:**
```json
{"jsonrpc":"2.0","id":"2","method":"sandbox/negotiate","params":{"capability_id":"exec.shell","params":{"command":["echo","hi"]}}}
```

**Protocol-level execution:**
```json
{"jsonrpc":"2.0","id":"3","method":"sandbox/execute","params":{"capability_id":"exec.shell","params":{"command":["echo","hello"]}}}
```

**Legacy tool call:**
```json
{"jsonrpc":"2.0","id":"4","method":"tools/call","params":{"name":"fs.write_file","arguments":{"path":"demo.txt","content":"hello from mcp"}}}
```

### 3. Docker Deployment

```bash
docker build -f deploy/Dockerfile -t mini-sandbox:latest .
docker compose -f deploy/docker-compose.yml up --build
```

---

## CDO Responsibilities

`core/cdo.py` acts as the command dispatch orchestrator:

- Creates task IDs and allocates per-task workspaces under `workspace/jobs/<task_id>`
- **Protocol path**: `execute_action()` — runs permission negotiation then delegates to `runtime.execute()`
- **Legacy path**: `submit()` — validates through policy then delegates to `runtime.run()`
- Records outputs and metadata in `task.json` using atomic writes (temp file + `os.replace`)
- Enforces a configurable concurrent-task limit via a semaphore (`SandboxConfig.max_concurrent_tasks`, default 4)
- Provides `list_tasks()` to enumerate all historical task records
- Provides `cleanup_old_jobs(ttl_seconds)` to remove job directories older than the configured TTL

---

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

---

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
- **Permission negotiation** — the static policy acts as the outer gate; dynamic negotiation can only grant within the policy envelope.

---

## Notes

- The MCP implementation is intentionally minimal and line-oriented.
- Docker execution expects a local Docker CLI and daemon.
- The code uses only the Python standard library.
- The Sandbox Protocol uses JSON as transport (JSON-over-stdio for MCP, direct Python objects in-process). The data structures are isomorphic to a protobuf schema for future upgrade to gRPC.
