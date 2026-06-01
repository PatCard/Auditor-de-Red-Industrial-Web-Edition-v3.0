"""Phase execution schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class PhaseConfig(BaseModel):
    """Configuration for running a phase."""
    subnets: Optional[List[str]] = None
    ping_timeout: float = 2.0
    ports: Optional[str] = None  # e.g. "1-1000,502,44818"
    gateway: Optional[str] = None
    interface: Optional[str] = None
    monitor_duration: int = 120  # seconds, Phase 2
    monitor_interval: float = 0.5  # seconds between pings, Phase 2
    iperf_server: Optional[str] = None  # Phase 6
    extra_args: dict = {}


class PhaseStatus(BaseModel):
    phase_number: int
    status: str  # pending | running | completed | failed | aborted
    progress: float = 0.0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    summary: Optional[dict] = None
    error_message: Optional[str] = None


class PhaseRunResponse(BaseModel):
    id: int
    phase_number: int
    status: str
    progress: float
    config: dict
    summary: Optional[dict] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
