"""Phase 5 — Industrial traffic analysis: Modbus, EtherNet/IP, SNMP."""

import asyncio
import logging
import re
from datetime import datetime

from app.config import settings
from app.database import async_session
from app.models.discovery import Target, PortScan, ModbusDevice
from app.models.industrial import EnipDevice, SnmpResult
from app.services.os_abstraction import tools
from app.workers.async_subprocess import run_tool

logger = logging.getLogger(__name__)


async def run_industrial(project_id, phase_number, config, emitter, abort_event):
    """Run Phase 5: Industrial traffic analysis."""
    await emitter.info("Starting industrial traffic analysis...")
    await emitter.progress(0.0)

    # Get alive targets with open industrial ports (eager-load ports)
    async with async_session() as db:
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload
        result = await db.execute(
            select(Target)
            .options(selectinload(Target.ports))
            .where(
                Target.project_id == project_id,
                Target.status.in_(["alive", "scanned"]),
            )
        )
        targets = result.unique().scalars().all()

    if not targets:
        await emitter.warning("No targets found. Run Phase 1 first.")
        await emitter.complete({"industrial_devices": 0})
        return

    # Categorize targets by industrial ports
    modbus_hosts = []
    enip_hosts = []
    snmp_hosts = []

    for t in targets:
        for p in t.ports:
            if p.port in (502, 503, 504):
                modbus_hosts.append(t.ip_address)
            elif p.port in (44818, 2222):
                enip_hosts.append(t.ip_address)
            elif p.port == 161:
                snmp_hosts.append(t.ip_address)

    nmap_path = tools.find_tool("nmap")
    if not nmap_path:
        await emitter.warning("Nmap not available. Skipping industrial analysis.")
        await emitter.complete({"industrial_devices": 0})
        return

    total_steps = 3
    current_step = 0

    # ─── Modbus Discovery ──────────────────────────────────
    await emitter.info(f"Modbus hosts detected: {len(set(modbus_hosts))}")
    for ip in set(modbus_hosts[:10]):
        if abort_event.is_set():
            return
        await _discover_modbus(project_id, ip, nmap_path, emitter)

    current_step += 1
    await emitter.progress(current_step / total_steps)

    # ─── EtherNet/IP Discovery ─────────────────────────────
    await emitter.info(f"EtherNet/IP hosts detected: {len(set(enip_hosts))}")
    for ip in set(enip_hosts[:10]):
        if abort_event.is_set():
            return
        await _discover_enip(project_id, ip, nmap_path, emitter)

    current_step += 1
    await emitter.progress(current_step / total_steps)

    # ─── SNMP Discovery ────────────────────────────────────
    if snmp_hosts:
        await emitter.info(f"SNMP hosts: {len(set(snmp_hosts))}")
        for ip in set(snmp_hosts[:10]):
            if abort_event.is_set():
                return
            await _discover_snmp(project_id, ip, nmap_path, emitter)
    else:
        await emitter.info("No SNMP hosts found on port 161.")

    current_step += 1
    await emitter.progress(1.0)

    total_industrial = len(set(modbus_hosts)) + len(set(enip_hosts)) + len(set(snmp_hosts))
    summary = {
        "modbus_devices": len(set(modbus_hosts)),
        "enip_devices": len(set(enip_hosts)),
        "snmp_devices": len(set(snmp_hosts)),
        "total": total_industrial,
    }
    await emitter.success(
        f"Industrial: Modbus={summary['modbus_devices']}, "
        f"EtherNet/IP={summary['enip_devices']}, "
        f"SNMP={summary['snmp_devices']}"
    )
    await emitter.complete(summary)


async def _discover_modbus(project_id, ip, nmap_path, emitter):
    """Run modbus-discover NSE script."""
    await emitter.info(f"Modbus discover on {ip}...")
    args = [
        nmap_path, "-p", "502,503,504",
        "--script", "modbus-discover",
        "--script-args", "modbus-discover.aggressive=true",
        ip, "--host-timeout", "20s",
    ]
    _, stdout, _ = await run_tool(args, timeout=30.0)

    # Parse results
    slave_id = None
    for line in stdout.splitlines():
        m = re.search(r"Slave ID:\s*(\d+)", line, re.IGNORECASE)
        if m:
            slave_id = int(m.group(1))
            break

    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(Target).where(Target.project_id == project_id, Target.ip_address == ip)
        )
        target = result.scalar_one_or_none()
        if target:
            device = ModbusDevice(
                target_id=target.id,
                slave_id=slave_id,
                raw_info=stdout[:2000],
            )
            db.add(device)
            await db.commit()

    await emitter.emit_port_found(target=ip, port=502, service="modbus", version=f"Slave ID: {slave_id}" if slave_id else "Unknown")


async def _discover_enip(project_id, ip, nmap_path, emitter):
    """Run enip-info NSE script."""
    await emitter.info(f"EtherNet/IP info on {ip}...")
    args = [
        nmap_path, "-p", "44818",
        "--script", "enip-info",
        ip, "--host-timeout", "20s",
    ]
    _, stdout, _ = await run_tool(args, timeout=30.0)

    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(Target).where(Target.project_id == project_id, Target.ip_address == ip)
        )
        target = result.scalar_one_or_none()
        if target:
            device = EnipDevice(
                target_id=target.id,
                product_name=re.search(r"Product Name:\s*(.+)", stdout),
                raw_info=stdout[:2000],
            )
            db.add(device)
            await db.commit()


async def _discover_snmp(project_id, ip, nmap_path, emitter):
    """Run snmp-info NSE script."""
    await emitter.info(f"SNMP info on {ip}...")
    args = [
        nmap_path, "-p", "161", "-sU",
        "--script", "snmp-info",
        "--script-args", "snmp-info.community=public",
        ip, "--host-timeout", "15s",
    ]
    _, stdout, _ = await run_tool(args, timeout=25.0)

    sys_name = None
    for line in stdout.splitlines():
        m = re.search(r"System Name:\s*(.+)", line)
        if m:
            sys_name = m.group(1).strip()
            break

    async with async_session() as db:
        result = SnmpResult(
            project_id=project_id,
            target=ip,
            community="public",
            system_name=sys_name,
            raw_info=stdout[:2000],
        )
        db.add(result)
        await db.commit()

    if sys_name:
        await emitter.success(f"SNMP on {ip}: {sys_name}")
