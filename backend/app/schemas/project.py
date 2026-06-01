"""Project schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    target_subnets: List[str] = Field(default_factory=list)
    gateway: Optional[str] = None
    interface: Optional[str] = None
    config: dict = Field(default_factory=dict)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    target_subnets: Optional[List[str]] = None
    gateway: Optional[str] = None
    interface: Optional[str] = None
    config: Optional[dict] = None


class ProjectResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    status: str
    target_subnets: list
    gateway: Optional[str] = None
    interface: Optional[str] = None
    config: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectListResponse(BaseModel):
    projects: List[ProjectResponse]
    total: int


class TargetCreate(BaseModel):
    ip_addresses: List[str] = Field(..., min_length=1)  # Can be CIDR or individual IPs
