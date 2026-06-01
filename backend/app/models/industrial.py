"""Industrial protocol models."""

from datetime import datetime

from sqlalchemy import String, Integer, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class EnipDevice(Base):
    __tablename__ = "enip_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    device_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    vendor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    raw_info: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship
    target: Mapped["Target"] = relationship("Target", back_populates="enip_devices")


class SnmpResult(Base):
    __tablename__ = "snmp_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    target: Mapped[str] = mapped_column(String(45), nullable=False)
    community: Mapped[str] = mapped_column(String(100), default="public")
    system_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    system_descr: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    system_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
