"""Bandwidth testing models."""

from datetime import datetime

from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class IperfResult(Base):
    __tablename__ = "iperf_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    server: Mapped[str] = mapped_column(String(45), nullable=False)
    protocol: Mapped[str] = mapped_column(String(10), nullable=False)  # tcp | udp
    duration: Mapped[int] = mapped_column(Integer, nullable=False)
    parallel_streams: Mapped[int] = mapped_column(Integer, default=1)
    bits_per_second: Mapped[float | None] = mapped_column(Float, nullable=True)
    mbps: Mapped[float | None] = mapped_column(Float, nullable=True)
    jitter_ms: Mapped[float | None] = mapped_column(Float, nullable=True)  # UDP only
    lost_percent: Mapped[float | None] = mapped_column(Float, nullable=True)  # UDP only
    retransmits: Mapped[int | None] = mapped_column(Integer, nullable=True)  # TCP only
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
