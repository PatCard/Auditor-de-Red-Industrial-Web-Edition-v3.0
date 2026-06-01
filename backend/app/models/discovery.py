"""Discovery phase models — Target, PortScan, ModbusDevice."""

from datetime import datetime

from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Target(Base):
    __tablename__ = "targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )  # pending | alive | dead | scanned
    os_family: Mapped[str | None] = mapped_column(String(100), nullable=True)
    os_details: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    mac_address: Mapped[str | None] = mapped_column(String(17), nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="targets")
    ports: Mapped[list["PortScan"]] = relationship(
        "PortScan", back_populates="target", cascade="all, delete-orphan"
    )
    modbus_devices: Mapped[list["ModbusDevice"]] = relationship(
        "ModbusDevice", back_populates="target", cascade="all, delete-orphan"
    )
    enip_devices: Mapped[list["EnipDevice"]] = relationship(
        "EnipDevice", back_populates="target", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Target(ip={self.ip_address}, status={self.status})>"


class PortScan(Base):
    __tablename__ = "port_scans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    protocol: Mapped[str] = mapped_column(String(10), default="tcp", nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False)  # open | filtered | closed
    service: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship
    target: Mapped["Target"] = relationship("Target", back_populates="ports")

    def __repr__(self) -> str:
        return f"<PortScan(port={self.port}/{self.protocol}, state={self.state})>"


class ModbusDevice(Base):
    __tablename__ = "modbus_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    slave_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(100), nullable=True)
    product_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    revision: Mapped[str | None] = mapped_column(String(50), nullable=True)
    raw_info: Mapped[str | None] = mapped_column(Text, nullable=True)  # Full NSE output

    # Relationship
    target: Mapped["Target"] = relationship("Target", back_populates="modbus_devices")
