"""Reports API."""

import logging
from datetime import datetime
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.project import Project
from app.models.report import Report, Finding, PhaseRun
from app.models.discovery import Target, PortScan
from app.models.monitoring import PingSample
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects/{project_id}/reports", tags=["reports"])


@router.get("")
async def list_reports(project_id: str, db: AsyncSession = Depends(get_db)):
    """List generated reports for a project."""
    result = await db.execute(
        select(Report)
        .where(Report.project_id == project_id)
        .order_by(Report.created_at.desc())
    )
    reports = result.scalars().all()

    return {
        "reports": [
            {
                "id": r.id,
                "format": r.format,
                "filename": r.filename,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reports
        ]
    }


@router.post("/generate")
async def generate_report(project_id: str, db: AsyncSession = Depends(get_db)):
    """Generate a full audit report (TXT + CSVs)."""
    # Verify project
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Gather data
    targets = await _get_targets(db, project_id)
    findings = await _get_findings(db, project_id)
    ping_samples = await _get_ping_summary(db, project_id)
    phase_runs = await _get_phase_runs(db, project_id)

    # Generate reports
    reports_dir = Path(settings.DATA_DIR) / project_id / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    generated = []

    # TXT Report
    txt_content = _build_txt_report(project, targets, findings, ping_samples, phase_runs)
    txt_path = reports_dir / f"reporte_{ts}.txt"
    txt_path.write_text(txt_content, encoding="utf-8")

    txt_report = Report(
        project_id=project_id,
        format="txt",
        filename=f"reporte_{ts}.txt",
        file_path=str(txt_path),
        content_preview=txt_content[:1000],
    )
    db.add(txt_report)
    generated.append({"format": "txt", "filename": f"reporte_{ts}.txt"})

    # CSV Inventory
    csv_inv_path = reports_dir / f"inventario_{ts}.csv"
    csv_inv_content = _build_inventory_csv(targets)
    csv_inv_path.write_text(csv_inv_content, encoding="utf-8")

    csv_inv_report = Report(
        project_id=project_id,
        format="csv_inventory",
        filename=f"inventario_{ts}.csv",
        file_path=str(csv_inv_path),
        content_preview=csv_inv_content[:1000],
    )
    db.add(csv_inv_report)
    generated.append({"format": "csv_inventory", "filename": f"inventario_{ts}.csv"})

    # CSV Findings
    if findings:
        csv_find_path = reports_dir / f"hallazgos_{ts}.csv"
        csv_find_content = _build_findings_csv(findings)
        csv_find_path.write_text(csv_find_content, encoding="utf-8")

        csv_find_report = Report(
            project_id=project_id,
            format="csv_findings",
            filename=f"hallazgos_{ts}.csv",
            file_path=str(csv_find_path),
            content_preview=csv_find_content[:1000],
        )
        db.add(csv_find_report)
        generated.append({"format": "csv_findings", "filename": f"hallazgos_{ts}.csv"})

    await db.commit()

    return {"message": "Reports generated", "reports": generated}


@router.get("/{report_id}/download")
async def download_report(project_id: str, report_id: int, db: AsyncSession = Depends(get_db)):
    """Download a report file."""
    result = await db.execute(
        select(Report).where(Report.id == report_id, Report.project_id == project_id)
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    file_path = Path(report.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Report file not found on disk")

    return FileResponse(
        path=str(file_path),
        filename=report.filename,
        media_type="text/plain" if report.format == "txt" else "text/csv",
    )


# --- Report builders ---

def _build_txt_report(project, targets, findings, ping_summary, phase_runs) -> str:
    """Build the main TXT report."""
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    lines = []
    lines.append("=" * 78)
    lines.append("   REPORTE DE AUDITORÍA DE RED INDUSTRIAL")
    lines.append(f"   Proyecto: {project.name}")
    lines.append(f"   Generado: {now}")
    lines.append("=" * 78)
    lines.append("")

    lines.append(f"CONFIGURACIÓN\n{'-'*40}")
    lines.append(f"  Segmentos: {', '.join(project.target_subnets or [])}")
    lines.append(f"  Gateway:   {project.gateway or 'N/A'}")
    lines.append("")

    lines.append(f"INVENTARIO ({len(targets)} dispositivos)\n{'-'*40}")
    for t in targets:
        ports = [f"{p.port}/{p.service or '?'}" for p in t.get("ports", [])]
        ports_s = ", ".join(ports[:8]) or "—"
        lines.append(f"  {t['ip_address']:17} {t.get('vendor','?') or '?':20} {ports_s}")
    lines.append("")

    lines.append(f"ESTABILIDAD\n{'-'*40}")
    for label, data in ping_summary.items():
        estado = "CRÍTICO" if data["pct_loss"] > 1 else ("ALERTA" if data["pct_loss"] > 0.1 else "OK")
        lines.append(
            f"  {label}: {data['ip']} — Pérdida: {data['pct_loss']}% "
            f"RTT avg: {data['rtt_avg']}ms  [{estado}]"
        )
    lines.append("")

    lines.append(f"HALLAZGOS ({len(findings)})\n{'-'*40}")
    if findings:
        for f in findings:
            lines.append(f"  [{f.get('severity','?')}] {f.get('finding_id','?')} — {f.get('description','')}")
            lines.append(f"           Acción: {f.get('action','N/A')}")
            lines.append("")
    else:
        lines.append("  No se detectaron hallazgos críticos automáticos.")
    lines.append("")

    lines.append("=" * 78)
    lines.append("  Reporte generado por Auditor de Red Industrial - Web Edition")
    lines.append("=" * 78)

    return "\n".join(lines)


def _build_inventory_csv(targets) -> str:
    """Build CSV inventory."""
    import csv, io
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["Segmento", "IP", "Hostname", "MAC", "Fabricante", "RTT_ms", "Puertos_Industriales"])
    for t in targets:
        ports = [f"{p.port}/{p.service or '?'}" for p in t.get("ports", [])]
        w.writerow([
            "", t["ip_address"], t.get("hostname", ""), t.get("mac_address", ""),
            t.get("vendor", ""), t.get("latency_ms", ""), "; ".join(ports),
        ])
    return output.getvalue()


def _build_findings_csv(findings) -> str:
    """Build CSV findings."""
    import csv, io
    output = io.StringIO()
    if findings:
        w = csv.DictWriter(output, fieldnames=["ID", "Severidad", "Capa", "Descripcion", "Evidencia", "Accion"])
        w.writeheader()
        for f in findings:
            w.writerow({
                "ID": f.get("finding_id", ""),
                "Severidad": f.get("severity", ""),
                "Capa": f.get("layer", ""),
                "Descripcion": f.get("description", ""),
                "Evidencia": f.get("evidence", ""),
                "Accion": f.get("action", ""),
            })
    return output.getvalue()


# --- Data gathering helpers ---

async def _get_targets(db, project_id: str) -> list:
    result = await db.execute(
        select(Target).where(Target.project_id == project_id).order_by(Target.ip_address)
    )
    targets = result.scalars().all()
    return [
        {
            "ip_address": t.ip_address,
            "hostname": t.hostname,
            "mac_address": t.mac_address,
            "vendor": t.vendor,
            "latency_ms": t.latency_ms,
            "ports": [
                {"port": p.port, "service": p.service}
                for p in t.ports
            ],
        }
        for t in targets
    ]


async def _get_findings(db, project_id: str) -> list:
    result = await db.execute(
        select(Finding).where(Finding.project_id == project_id).order_by(Finding.created_at)
    )
    findings = result.scalars().all()
    return [
        {
            "finding_id": f.finding_id,
            "severity": f.severity,
            "layer": f.layer,
            "description": f.description,
            "evidence": f.evidence,
            "action": f.action,
        }
        for f in findings
    ]


async def _get_ping_summary(db, project_id: str) -> dict:
    """Aggregate ping samples per target."""
    result = await db.execute(
        select(PingSample).where(PingSample.project_id == project_id)
    )
    samples = result.scalars().all()

    summary = {}
    for s in samples:
        if s.target_label not in summary:
            summary[s.target_label] = {
                "ip": s.target_ip,
                "rtts": [],
                "losses": 0,
                "total": 0,
            }
        summary[s.target_label]["total"] += 1
        if s.loss:
            summary[s.target_label]["losses"] += 1
        elif s.rtt_ms is not None:
            summary[s.target_label]["rtts"].append(s.rtt_ms)

    for label, data in summary.items():
        data["pct_loss"] = round(data["losses"] / data["total"] * 100, 2) if data["total"] else 0
        data["rtt_avg"] = round(sum(data["rtts"]) / len(data["rtts"]), 1) if data["rtts"] else 0
        del data["rtts"]

    return summary


async def _get_phase_runs(db, project_id: str) -> list:
    result = await db.execute(
        select(PhaseRun).where(PhaseRun.project_id == project_id).order_by(PhaseRun.phase_number)
    )
    runs = result.scalars().all()
    return [
        {
            "phase_number": r.phase_number,
            "status": r.status,
            "summary": r.summary,
        }
        for r in runs
    ]
