"""Results query API."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.project import Project
from app.models.discovery import Target, PortScan
from app.models.monitoring import PingSample, MicroOutage
from app.models.report import Finding
from app.schemas.discovery import TargetResponse

router = APIRouter(prefix="/api/projects/{project_id}/results", tags=["results"])


@router.get("/pings")
async def get_ping_samples(
    project_id: str,
    target_ip: Optional[str] = None,
    limit: int = Query(default=500, le=5000),
    db: AsyncSession = Depends(get_db),
):
    """Get ping samples for a project, optionally filtered by target IP."""
    query = select(PingSample).where(PingSample.project_id == project_id)
    if target_ip:
        query = query.where(PingSample.target_ip == target_ip)
    query = query.order_by(PingSample.timestamp.desc()).limit(limit)

    result = await db.execute(query)
    samples = result.scalars().all()

    return {
        "samples": [
            {
                "id": s.id,
                "target_ip": s.target_ip,
                "target_label": s.target_label,
                "rtt_ms": s.rtt_ms,
                "loss": s.loss,
                "timestamp": s.timestamp.isoformat() if s.timestamp else None,
            }
            for s in samples
        ],
        "total": len(samples),
    }


@router.get("/ports")
async def get_port_scan_results(
    project_id: str,
    target_ip: Optional[str] = None,
    port: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get port scan results."""
    query = (
        select(PortScan, Target.ip_address)
        .join(Target, PortScan.target_id == Target.id)
        .where(Target.project_id == project_id)
    )
    if target_ip:
        query = query.where(Target.ip_address == target_ip)
    if port:
        query = query.where(PortScan.port == port)
    query = query.order_by(Target.ip_address, PortScan.port)

    result = await db.execute(query)
    rows = result.all()

    return {
        "ports": [
            {
                "id": ps.id,
                "target_ip": ip,
                "port": ps.port,
                "protocol": ps.protocol,
                "state": ps.state,
                "service": ps.service,
                "version": ps.version,
            }
            for ps, ip in rows
        ],
        "total": len(rows),
    }


@router.get("/outages")
async def get_micro_outages(
    project_id: str,
    target_ip: Optional[str] = None,
    limit: int = Query(default=100, le=1000),
    db: AsyncSession = Depends(get_db),
):
    """Get micro-outage events."""
    query = select(MicroOutage).where(MicroOutage.project_id == project_id)
    if target_ip:
        query = query.where(MicroOutage.target_ip == target_ip)
    query = query.order_by(MicroOutage.start_time.desc()).limit(limit)

    result = await db.execute(query)
    outages = result.scalars().all()

    return {
        "outages": [
            {
                "id": o.id,
                "target_ip": o.target_ip,
                "target_label": o.target_label,
                "start_time": o.start_time.isoformat() if o.start_time else None,
                "end_time": o.end_time.isoformat() if o.end_time else None,
                "duration_ms": o.duration_ms,
                "consecutive_losses": o.consecutive_losses,
            }
            for o in outages
        ],
        "total": len(outages),
    }


@router.get("/findings")
async def get_findings(
    project_id: str,
    severity: Optional[str] = None,
    phase: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get audit findings."""
    query = select(Finding).where(Finding.project_id == project_id)
    if severity:
        query = query.where(Finding.severity == severity)
    if phase is not None:
        query = query.where(Finding.phase == phase)
    query = query.order_by(
        Finding.severity.asc(),
        Finding.created_at.desc(),
    )

    result = await db.execute(query)
    findings = result.scalars().all()

    return {
        "findings": [
            {
                "id": f.id,
                "finding_id": f.finding_id,
                "phase": f.phase,
                "severity": f.severity,
                "layer": f.layer,
                "category": f.category,
                "description": f.description,
                "evidence": f.evidence,
                "action": f.action,
                "source": f.source,
            }
            for f in findings
        ],
        "total": len(findings),
    }
