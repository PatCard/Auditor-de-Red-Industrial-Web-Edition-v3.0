"""Layer 2 diagnostics models."""

from datetime import datetime

from sqlalchemy import String, Integer, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InterfaceStat(Base):
    __tablename__ = "interface_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    interface_name: Mapped[str] = mapped_column(String(255), nullable=False)
    speed: Mapped[str | None] = mapped_column(String(50), nullable=True)
    duplex: Mapped[str | None] = mapped_column(String(20), nullable=True)
    received_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sent_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_broadcast: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_discarded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_errors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outbound_errors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class ArpEntry(Base):
    __tablename__ = "arp_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    mac_address: Mapped[str] = mapped_column(String(17), nullable=False)
    interface: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class CaptureEvent(Base):
    __tablename__ = "capture_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # stp, broadcast, crc, retransmission, modbus, enip, profinet
    packet_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    capture_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    protocol_hierarchy: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
