"""WebSocket message types."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class WSMessage(BaseModel):
    """Generic WebSocket message envelope."""
    type: str
    payload: dict[str, Any] = {}


# --- Server → Client event payloads ---

class PhaseStatusPayload(BaseModel):
    phase: int
    status: str
    progress: float = 0.0


class PhaseLogPayload(BaseModel):
    phase: int
    level: str  # info | warning | error | success
    message: str
    timestamp: str


class PingResultPayload(BaseModel):
    target: str
    target_label: str
    rtt_ms: Optional[float] = None
    loss: bool = False
    timestamp: str


class HostFoundPayload(BaseModel):
    ip: str
    hostname: Optional[str] = None
    os_family: Optional[str] = None
    vendor: Optional[str] = None
    latency_ms: Optional[float] = None


class PortFoundPayload(BaseModel):
    target: str
    port: int
    protocol: str = "tcp"
    state: str = "open"
    service: Optional[str] = None
    version: Optional[str] = None


class FindingPayload(BaseModel):
    phase: int
    severity: str  # ALTA | MEDIA | BAJA
    category: Optional[str] = None
    description: str


class PhaseCompletePayload(BaseModel):
    phase: int
    summary: dict[str, Any] = {}


class PhaseErrorPayload(BaseModel):
    phase: int
    error: str
    recoverable: bool = False


class ToolStatusPayload(BaseModel):
    tool: str
    available: bool
    version: Optional[str] = None
    path: Optional[str] = None
