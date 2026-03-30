"""
Sandbox Protocol — platform-agnostic communication layer between agents and sandbox runtimes.

Defines:
  - CapabilityManifest  : what a sandbox can do (capability discovery)
  - ActionRequest       : unified action dispatch request
  - ActionResponse      : unified action dispatch response
  - PermissionRequest   : dynamic permission negotiation request
  - PermissionGrant     : negotiation outcome (always within static SandboxPolicy envelope)

Reversibility taxonomy
----------------------
Actions are classified by their reversibility so that the agent planner can
decide whether a checkpoint is needed before execution.

  local_reversible    — effects are local and can be undone (filesystem writes,
                        in-process state changes)
  externally_visible  — side effects cross the sandbox boundary (network calls,
                        IPC to external services) but may be partially undoable
  irreversible        — effects cannot be recalled (physical-world actions,
                        already-delivered messages)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Reversibility constants
# ---------------------------------------------------------------------------

REVERSIBILITY_LOCAL = "local_reversible"
REVERSIBILITY_EXTERNAL = "externally_visible"
REVERSIBILITY_NONE = "irreversible"

# ---------------------------------------------------------------------------
# Capability manifest — what a sandbox can do
# ---------------------------------------------------------------------------


@dataclass
class Capability:
    """A single capability that a sandbox runtime supports."""

    id: str
    """Dot-namespaced identifier, e.g. 'exec.shell', 'fs.write', 'ui.tap'."""

    description: str
    reversibility: str = REVERSIBILITY_LOCAL
    params_schema: Dict[str, Any] = field(default_factory=dict)
    """JSON Schema describing the expected params for ActionRequest.params."""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CapabilityManifest:
    """
    Describes everything a sandbox runtime can do.

    Returned by Runtime.capabilities() so that agent planners can adapt
    their execution strategy to the current sandbox environment without
    assuming a fixed capability set.
    """

    sandbox_id: str
    """Stable identifier for this runtime instance."""

    platform: str
    """Host platform: 'linux', 'android', 'wasm', …"""

    isolation: str
    """Isolation mechanism: 'none', 'docker', 'gvisor', 'microvm'."""

    capabilities: List[Capability] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Capability lookup helpers
    # ------------------------------------------------------------------

    def has(self, capability_id: str) -> bool:
        return any(c.id == capability_id for c in self.capabilities)

    def get(self, capability_id: str) -> Optional[Capability]:
        for c in self.capabilities:
            if c.id == capability_id:
                return c
        return None

    def ids(self) -> List[str]:
        return [c.id for c in self.capabilities]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sandbox_id": self.sandbox_id,
            "platform": self.platform,
            "isolation": self.isolation,
            "capabilities": [c.to_dict() for c in self.capabilities],
        }


# ---------------------------------------------------------------------------
# Action execution — unified request / response
# ---------------------------------------------------------------------------


@dataclass
class ActionRequest:
    """
    A capability-addressed request sent to a sandbox runtime.

    capability_id selects which capability to invoke; params contains
    the capability-specific arguments (validated against params_schema).
    """

    capability_id: str
    params: Dict[str, Any]
    timeout_seconds: int = 30

    def get_param(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)


@dataclass
class ActionResponse:
    """Result of executing an ActionRequest."""

    status: str
    """'succeeded' | 'failed' | 'denied'"""

    output: Dict[str, Any] = field(default_factory=dict)
    """Capability-specific output payload."""

    reversibility: str = REVERSIBILITY_LOCAL
    """Actual reversibility of the action that was executed."""

    error: Optional[str] = None

    @property
    def succeeded(self) -> bool:
        return self.status == "succeeded"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Permission negotiation
# ---------------------------------------------------------------------------


@dataclass
class PermissionRequest:
    """
    An agent asks whether it may perform an action before executing it.

    Negotiation is always bounded by SandboxPolicy (the static outer gate).
    Dynamic negotiation can only grant permissions within the policy envelope —
    it cannot expand what the static policy already denies.
    """

    capability_id: str
    params: Dict[str, Any]
    reason: str = ""
    """Human-readable explanation of why the agent needs this permission."""


@dataclass
class PermissionGrant:
    """Outcome of a permission negotiation."""

    granted: bool
    capability_id: str
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
