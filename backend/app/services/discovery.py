"""Phase 1 — Network Discovery: ping sweep + nmap scanning."""

import asyncio
import logging
import re
import socket
from datetime import datetime
from typing import List

from app.config import settings
from app.database import async_session
from app.models.discovery import Target, PortScan
from app.services.os_abstraction import tools
from app.utils.network import expand_subnets
from app.workers.async_subprocess import run_tool
from app.workers.concurrency import TaskPool

logger = logging.getLogger(__name__)

# Max workers for concurrent ping sweep
MAX_PING_WORKERS = 80


async def run_discovery(
    project_id: str,
    phase_number: int,
    config,
    emitter,
    abort_event: asyncio.Event,
):
    """Run Phase 1: Network discovery."""
    await emitter.info("Starting network discovery...")
    await emitter.progress(0.0)

    # Always get the project's configured subnets and re-expand targets.
    # This ensures the scan uses the current subnet config, not stale targets.
    from app.models.project import Project
    from app.utils.network import expand_subnets

    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one_or_none()

        if not project or not project.target_subnets:
            await emitter.warning("No subnets configured. Nothing to discover.")
            await emitter.complete({"hosts_found": 0, "ports_found": 0})
            return

        # Extract data while session is open
        subnets = list(project.target_subnets) if isinstance(project.target_subnets, list) else []

    # Expand configured subnets to individual IPs
    all_ips = expand_subnets(subnets)

    # Sync targets in DB: create new IPs, delete IPs no longer in scope
    async with async_session() as db:
        from sqlalchemy import select, delete

        # Get existing targets
        result = await db.execute(
            select(Target).where(Target.project_id == project_id)
        )
        existing = {t.ip_address: t for t in result.scalars().all()}

        all_ips_set = set(all_ips)

        # Delete targets that are no longer in the configured subnets
        ips_to_delete = [ip for ip in existing if ip not in all_ips_set]
        if ips_to_delete:
            await db.execute(
                delete(Target).where(
                    Target.project_id == project_id,
                    Target.ip_address.in_(ips_to_delete),
                )
            )

        # Create targets for new IPs
        for ip in all_ips:
            if ip not in existing:
                t = Target(project_id=project_id, ip_address=ip, status="pending")
                db.add(t)

        await db.commit()

    total_ips = len(all_ips)
    await emitter.info(f"Phase 1/3 — Ping sweep: {total_ips} IPs to scan (subnets: {subnets})...")
    await emitter.progress(0.05)

    # ─── Ping Sweep ─────────────────────────────────────────
    ping_results = await _ping_sweep(all_ips, emitter, abort_event)

    alive_ips = {ip for ip, (up, rtt) in ping_results.items() if up}
    await emitter.info(f"Ping sweep complete: {len(alive_ips)}/{total_ips} hosts alive")
    await emitter.progress(0.50)

    if abort_event.is_set():
        return

    # Update target statuses from ping results
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(Target).where(Target.project_id == project_id)
        )
        targets_db = result.scalars().all()

        for t in targets_db:
            if t.ip_address in ping_results:
                up, rtt = ping_results[t.ip_address]
                t.status = "alive" if up else "dead"
                t.latency_ms = rtt
                t.last_seen_at = datetime.utcnow()

                if up:
                    await emitter.emit_host_found(
                        ip=t.ip_address,
                        latency_ms=rtt,
                    )
        await db.commit()

    # ─── Nmap Port Scan ─────────────────────────────────────
    # Always scan the full subnet(s), not just ping-alive hosts.
    # Many industrial devices block ICMP but have open TCP ports.
    await emitter.info(f"Phase 2/3 — Nmap port scan on configured subnets...")
    await emitter.progress(0.55)

    ports_str = ",".join(settings.INDUSTRIAL_PORTS.keys())
    target_str = " ".join(subnets) if subnets else " ".join(all_ips)

    await _nmap_scan(target_str, ports_str, project_id, emitter, abort_event)
    await emitter.progress(0.90)

    if abort_event.is_set():
        return

    # ─── Nmap OS Detection ──────────────────────────────────
    # Run OS detection on hosts that are alive OR have open ports
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(Target.ip_address).where(
                Target.project_id == project_id,
                Target.status.in_(["alive", "scanned"]),
            )
        )
        os_targets = [row[0] for row in result.all()]
    await emitter.info(f"Phase 3/3 — Nmap OS detection on discovered hosts...")
    await emitter.progress(0.92)

    await _nmap_os_detect(os_targets[:20], project_id, emitter, abort_event)
    await emitter.progress(1.0)

    # Count results — hosts found via ping OR nmap (ports)
    async with async_session() as db:
        from sqlalchemy import select, func
        result = await db.execute(
            select(func.count(PortScan.id)).join(Target).where(Target.project_id == project_id)
        )
        total_ports = result.scalar() or 0

        # Count hosts with open ports (even if ping failed)
        result = await db.execute(
            select(func.count(func.distinct(PortScan.target_id)))
            .join(Target)
            .where(
                Target.project_id == project_id,
                PortScan.state == "open",
            )
        )
        hosts_with_ports = result.scalar() or 0

        result = await db.execute(
            select(func.count(Target.id)).where(
                Target.project_id == project_id,
                Target.status.in_(["alive", "scanned"]),
            )
        )
        discovered_count = result.scalar() or 0

    summary = {
        "hosts_found": discovered_count,
        "hosts_scanned": total_ips,
        "ports_found": total_ports,
        "hosts_with_ports": hosts_with_ports,
        "duration_s": 0,
    }

    await emitter.success(
        f"Discovery complete: {discovered_count} hosts ({hosts_with_ports} with open ports), "
        f"{total_ports} open ports"
    )
    await emitter.complete(summary)


async def _ping_sweep(
    ips: List[str],
    emitter,
    abort_event: asyncio.Event,
    max_workers: int = MAX_PING_WORKERS,
) -> dict:
    """Concurrent ping sweep. Returns {ip: (is_up, rtt_ms)}."""
    pool = TaskPool(max_workers=max_workers)
    results = {}
    total = len(ips)
    completed = 0

    async def ping_one(ip: str):
        nonlocal completed
        if abort_event.is_set():
            return

        args = tools.ping_cmd(ip, count=1, timeout=settings.PING_TIMEOUT)
        _, stdout, _ = await run_tool(args, timeout=5.0)

        up = "TTL=" in stdout.upper() if tools.is_windows else "ttl=" in stdout.lower()
        rtt = None
        if up:
            match = re.search(r"time[=<](\d+\.?\d*)\s*ms", stdout, re.IGNORECASE)
            if match:
                rtt = float(match.group(1))

        results[ip] = (up, rtt)

        completed += 1
        if completed % 20 == 0:
            progress = 0.05 + (0.45 * (completed / total))
            await emitter.progress(progress)
            await emitter.info(
                f"Ping progress: {int(completed/total*100)}% ({completed}/{total}) — "
                f"Alive: {sum(1 for _, (u, _) in results.items() if u)}"
            )

        if up:
            await emitter.emit_ping_result(
                target=ip, target_label=ip, rtt_ms=rtt, loss=False,
            )
        else:
            await emitter.emit_ping_result(
                target=ip, target_label=ip, loss=True,
            )

    await pool.map(ping_one, ips)
    return results


async def _nmap_scan(target_str: str, ports_str: str, project_id: str, emitter, abort_event):
    """Run nmap port scan and persist results."""
    nmap_path = tools.find_tool("nmap")
    if not nmap_path:
        await emitter.warning("Nmap not available. Skipping port scan.")
        return

    args = tools.nmap_port_scan_cmd(target_str, ports_str)
    await emitter.info(f"Running: {' '.join(args[:8])}...")

    returncode, stdout, stderr = await run_tool(args, timeout=settings.NMAP_TIMEOUT)

    if returncode != 0 and returncode != -1:
        await emitter.warning(f"Nmap returned non-zero: {returncode}")

    # Parse grepable output (-oG format)
    # Format: Host: IP (hostname) Ports: port/open/proto//service//version/
    ports_found = 0

    async with async_session() as db:
        from sqlalchemy import select

        for line in stdout.splitlines():
            if abort_event.is_set():
                return

            if not line.startswith("Host:"):
                continue

            # Parse host line
            parts = line.split("\t")
            if len(parts) < 2:
                continue

            # Extract IP
            host_part = parts[0]  # Host: 192.168.1.1 (hostname)
            ip_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", host_part)
            if not ip_match:
                continue
            ip = ip_match.group(1)

            # Parse ports
            if len(parts) < 2 or "Ports:" not in parts[1]:
                continue

            ports_str_line = parts[1].replace("Ports: ", "")
            for port_entry in ports_str_line.split(", "):
                if not port_entry.strip():
                    continue
                # Format: 502/open/tcp//modbus//Modbus TCP/
                port_parts = port_entry.split("/")
                if len(port_parts) >= 3:
                    port_num = port_parts[0]
                    state = port_parts[1]
                    protocol = port_parts[2]
                    service = port_parts[4] if len(port_parts) > 4 else None
                    version = port_parts[5] if len(port_parts) > 5 else None

                    try:
                        port_num = int(port_num)
                    except ValueError:
                        continue

                    # Find target in DB
                    result = await db.execute(
                        select(Target).where(
                            Target.project_id == project_id,
                            Target.ip_address == ip,
                        )
                    )
                    target = result.scalar_one_or_none()
                    if target:
                        # Mark target as discovered if it has open ports (even if ping failed)
                        if target.status in ("pending", "dead"):
                            target.status = "scanned"
                            target.last_seen_at = datetime.utcnow()
                            # Emit host_found for hosts discovered via nmap
                            await emitter.emit_host_found(
                                ip=ip,
                                hostname=target.hostname,
                                vendor=target.vendor,
                            )

                        # Check if port already exists
                        existing_result = await db.execute(
                            select(PortScan).where(
                                PortScan.target_id == target.id,
                                PortScan.port == port_num,
                                PortScan.protocol == protocol,
                            )
                        )
                        if not existing_result.scalar_one_or_none():
                            port_scan = PortScan(
                                target_id=target.id,
                                port=port_num,
                                protocol=protocol,
                                state=state,
                                service=service or "",
                                version=version or "",
                            )
                            db.add(port_scan)
                            ports_found += 1

                            await emitter.emit_port_found(
                                target=ip, port=port_num, protocol=protocol,
                                state=state, service=service, version=version,
                            )

        await db.commit()

    await emitter.info(f"Port scan complete: {ports_found} open ports found")


async def _nmap_os_detect(ips: List[str], project_id: str, emitter, abort_event):
    """Run Nmap OS detection on a subset of hosts."""
    nmap_path = tools.find_tool("nmap")
    if not nmap_path:
        return

    for ip in ips[:20]:  # Limit to first 20 for performance
        if abort_event.is_set():
            return

        args = tools.nmap_os_detect_cmd(ip)
        _, stdout, _ = await run_tool(args, timeout=20.0)

        os_info = None
        for line in stdout.splitlines():
            if "OS details:" in line or "Aggressive OS" in line:
                os_info = line.split(":")[-1].strip()[:100]
                break

        if os_info:
            async with async_session() as db:
                from sqlalchemy import select
                result = await db.execute(
                    select(Target).where(
                        Target.project_id == project_id,
                        Target.ip_address == ip,
                    )
                )
                target = result.scalar_one_or_none()
                if target:
                    target.os_details = os_info
                    if "Windows" in os_info:
                        target.os_family = "Windows"
                    elif "Linux" in os_info:
                        target.os_family = "Linux"
                    await db.commit()

            await emitter.emit_host_found(ip=ip, os_family=os_info)
