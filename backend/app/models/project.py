"""Project model — the top-level entity for an audit."""

import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, func, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="created", nullable=False
    )  # created | running | completed | failed
    target_subnets: Mapped[str] = mapped_column(
        JSON, default="[]", nullable=False
    )  # JSON array of CIDR strings
    config: Mapped[str] = mapped_column(
        JSON, default="{}", nullable=False
    )  # JSON object for phase config overrides
    gateway: Mapped[str | None] = mapped_column(String(45), nullable=True)
    interface: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    targets: Mapped[list["Target"]] = relationship(
        "Target", back_populates="project", cascade="all, delete-orphan"
    )
    phase_runs: Mapped[list["PhaseRun"]] = relationship(
        "PhaseRun", back_populates="project", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(
        "Finding", back_populates="project", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name={self.name!r}, status={self.status!r})>"
