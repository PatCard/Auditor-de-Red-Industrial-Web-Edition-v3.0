"""Phase 4 — Routing diagnostics: route table, traceroute, MTU, pathping."""

import asyncio
import logging
import re
from datetime import datetime

from app.config import settings
from app.database import async_session
from app.models.project import Project
from app.models.routing import RouteEntry, TracerouteHop, MtuProbe
from app.services.os_abstraction import tools
from app.workers.async_subprocess import run_tool

logger = logging.getLogger(__name__)


async def run_routing(project_id, phase_number, config, emitter, abort_event):
    """Run Phase 4: Routing diagnostics."""
    await emitter.info("Starting routing diagnostics...")
    await emitter.progress(0.0)

    # Get project config for gateway/targets
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one_or_none()

    gateway = getattr(config, "gateway", None) or (project.gateway if project else None)
    subnets = getattr(config, "subnets", None) or (project.target_subnets if project else [])

    # ─── Route Table ───────────────────────────────────────
    await emitter.info("Step 1/3 — Route table...")
    route_count = await _get_route_table(project_id, emitter)

    # Auto-detect gateway from default route if not configured
    if not gateway:
        gateway = await _detect_default_gateway(project_id)
        if gateway:
            await emitter.info(f"Auto-detected gateway: {gateway}")
    await emitter.progress(0.3)

    if abort_event.is_set():
        return

    # ─── Traceroute ────────────────────────────────────────
    await emitter.info("Step 2/3 — Traceroute...")
    targets_to_trace = []
    if gateway:
        targets_to_trace.append(("Gateway", gateway))
    for subnet in subnets[:2]:
        from app.utils.network import get_default_gateway
        gw = get_default_gateway(subnet)
        if gw != gateway:
            targets_to_trace.append((f"GW_{subnet}", gw))

    hops_total = 0
    for label, ip in targets_to_trace:
        if abort_event.is_set():
            return
        hops = await _traceroute(project_id, label, ip, emitter)
        hops_total += hops
    await emitter.progress(0.7)

    if abort_event.is_set():
        return

    # ─── MTU Verification ─────────────────────────────────
    await emitter.info("Step 3/3 — MTU verification...")
    mtu_result = None
    for ip in (targets_to_trace[:2] if targets_to_trace else [gateway] if gateway else []):
        if abort_event.is_set():
            return
        ip_addr = ip[1] if isinstance(ip, tuple) else ip
        mtu_result = await _verify_mtu(project_id, ip_addr, emitter)

    await emitter.progress(1.0)

    summary = {
        "routes_found": route_count,
        "gateway": gateway,
        "targets_traced": len(targets_to_trace),
        "total_hops": hops_total,
        "mtu": mtu_result,
    }
    await emitter.success(
        f"Routing: {route_count} routes, gateway={gateway}, "
        f"{len(targets_to_trace)} traceroutes ({hops_total} hops)"
        + (f", MTU={mtu_result}B" if mtu_result else "")
    )
    await emitter.complete(summary)


async def _get_route_table(project_id, emitter) -> int:
    """Read the route table. Returns count of routes stored."""
    if tools.is_windows:
        args = ["route", "print", "-4"]
    else:
        args = ["ip", "route", "show"]

    _, stdout, _ = await run_tool(args, timeout=10.0)

    count = 0
    async with async_session() as db:
        for line in stdout.splitlines():
            parts = line.split()
            if len(parts) >= 3:
                ip_pattern = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
                if ip_pattern:
                    entry = RouteEntry(
                        project_id=project_id,
                        destination=parts[0] if parts else "",
                        netmask=parts[1] if len(parts) > 1 else "",
                        gateway=parts[2] if len(parts) > 2 else None,
                    )
                    db.add(entry)
                    count += 1
        await db.commit()

    await emitter.info(f"Route table: {count} entries")
    return count


async def _detect_default_gateway(project_id) -> str | None:
    """Detect default gateway from route table."""
    if tools.is_windows:
        args = ["route", "print", "0.0.0.0"]
    else:
        args = ["ip", "route", "show", "default"]

    _, stdout, _ = await run_tool(args, timeout=5.0)
    for line in stdout.splitlines():
        if "default" in line or "0.0.0.0" in line:
            m = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
            if m:
                return m.group(1)
    return None


async def _traceroute(project_id, label, ip, emitter) -> int:
    """Run traceroute to a target. Returns hop count."""
    args = tools.tracert_cmd(ip)
    await emitter.info(f"Traceroute to {label} ({ip})...")
    _, stdout, _ = await run_tool(args, timeout=35.0)

    hops = 0
    async with async_session() as db:
        hop_pattern = re.compile(r"^\s*(\d+)\s+.*?(\d+\.\d+\.\d+\.\d+|\*)\s+.*?(\d+\.?\d*)\s*ms", re.MULTILINE)
        for match in hop_pattern.finditer(stdout):
            hop_num = int(match.group(1))
            hop_ip = match.group(2)
            hop_ip = None if hop_ip == "*" else hop_ip
            rtt = float(match.group(3)) if match.group(3) else None

            hop = TracerouteHop(
                project_id=project_id,
                target=ip,
                target_label=label,
                hop_number=hop_num,
                hop_ip=hop_ip,
                rtt1_ms=rtt,
            )
            db.add(hop)
            hops += 1
        await db.commit()

    await emitter.info(f"Traceroute to {ip}: {hops} hops")
    return hops


async def _verify_mtu(project_id, ip, emitter) -> int | None:
    """Verify MTU by sending pings with DF bit. Returns MTU in bytes."""
    for size in [1472, 1400, 576]:
        if tools.is_windows:
            args = ["ping", "-n", "1", "-w", "2000", "-f", "-l", str(size), ip]
        else:
            args = ["ping", "-c", "1", "-W", "2", "-M", "do", "-s", str(size), ip]

        _, stdout, _ = await run_tool(args, timeout=5.0)
        success = "ttl=" in stdout.lower()

        mtu = size + 28  # IP + ICMP header
        async with async_session() as db:
            probe = MtuProbe(
                project_id=project_id, target=ip,
                packet_size=size, df_bit=True, success=success,
            )
            db.add(probe)
            await db.commit()

        if success:
            await emitter.success(f"MTU >= {mtu}B to {ip}")
            return mtu
        else:
            await emitter.warning(f"Fragmentation needed for {mtu}B to {ip}")
    return None


async def _pathping(project_id, ip, emitter):
    """Run pathping (Windows) or mtr (Linux)."""
    args = tools.pathping_cmd(ip)
    await emitter.info(f"PathPing to {ip}...")
    await run_tool(args, timeout=120.0)
