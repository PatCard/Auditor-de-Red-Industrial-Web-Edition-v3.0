"""Discovery phase schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class PortResponse(BaseModel):
    id: int
    port: int
    protocol: str
    state: str
    service: Optional[str] = None
    version: Optional[str] = None

    model_config = {"from_attributes": True}


class TargetResponse(BaseModel):
    id: int
    ip_address: str
    hostname: Optional[str] = None
    status: str
    os_family: Optional[str] = None
    os_details: Optional[str] = None
    latency_ms: Optional[float] = None
    mac_address: Optional[str] = None
    vendor: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    ports: List[PortResponse] = []

    model_config = {"from_attributes": True}


class ModbusDeviceResponse(BaseModel):
    id: int
    slave_id: Optional[int] = None
    device_id: Optional[str] = None
    vendor: Optional[str] = None
    product_code: Optional[str] = None
    revision: Optional[str] = None

    model_config = {"from_attributes": True}
