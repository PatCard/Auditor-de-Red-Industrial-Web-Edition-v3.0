"""Routing diagnostics models."""

from datetime import datetime

from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RouteEntry(Base):
    __tablename__ = "route_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    destination: Mapped[str] = mapped_column(String(45), nullable=False)
    netmask: Mapped[str] = mapped_column(String(45), nullable=False)
    gateway: Mapped[str | None] = mapped_column(String(45), nullable=True)
    interface: Mapped[str | None] = mapped_column(String(100), nullable=True)
    metric: Mapped[int | None] = mapped_column(Integer, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class TracerouteHop(Base):
    __tablename__ = "traceroute_hops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    target: Mapped[str] = mapped_column(String(45), nullable=False)
    target_label: Mapped[str] = mapped_column(String(100), nullable=False)
    hop_number: Mapped[int] = mapped_column(Integer, nullable=False)
    hop_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    rtt1_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    rtt2_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    rtt3_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok | timeout
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class MtuProbe(Base):
    __tablename__ = "mtu_probes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    target: Mapped[str] = mapped_column(String(45), nullable=False)
    packet_size: Mapped[int] = mapped_column(Integer, nullable=False)
    df_bit: Mapped[bool] = mapped_column(default=True)
    success: Mapped[bool] = mapped_column(default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
