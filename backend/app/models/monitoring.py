"""Monitoring phase models — PingSample, MicroOutage."""

from datetime import datetime

from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PingSample(Base):
    __tablename__ = "ping_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    target_ip: Mapped[str] = mapped_column(String(45), nullable=False)
    target_label: Mapped[str] = mapped_column(String(100), nullable=False)
    rtt_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    loss: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<PingSample(ip={self.target_ip}, rtt={self.rtt_ms}ms, loss={self.loss})>"


class MicroOutage(Base):
    __tablename__ = "micro_outages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    target_ip: Mapped[str] = mapped_column(String(45), nullable=False)
    target_label: Mapped[str] = mapped_column(String(100), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    consecutive_losses: Mapped[int] = mapped_column(Integer, nullable=False)
