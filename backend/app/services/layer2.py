"""Phase 3 — Layer 2 diagnostics: interface stats, ARP, tshark capture."""

import asyncio
import logging
import re
from datetime import datetime

from app.config import settings
from app.database import async_session
from app.models.project import Project
from app.models.layer2 import InterfaceStat, ArpEntry, CaptureEvent
from app.services.os_abstraction import tools
from app.workers.async_subprocess import run_tool

logger = logging.getLogger(__name__)


async def run_layer2(project_id, phase_number, config, emitter, abort_event):
    """Run Phase 3: Layer 2 diagnostics."""
    logger.info(f"Phase 3 starting for project {project_id}")
    await emitter.info("Starting Layer 2 diagnostics...")
    await emitter.progress(0.0)

    # Get project config
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one_or_none()
        interface = getattr(config, "interface", None) or (project.interface if project else None)

    # ─── ARP Table (always run first — also detects active interface) ──
    await emitter.info("Step 1/3 — ARP table analysis...")
    await emitter.progress(0.1)
    arp_data = await _analyze_arp(project_id, emitter)
    await emitter.progress(0.4)

    # Auto-detect primary interface from ARP if not configured
    if not interface and arp_data.get("interfaces"):
        interface = sorted(arp_data["interfaces"].items(), key=lambda x: -x[1])[0][0]
        await emitter.info(f"Auto-detected primary interface: {interface}")

    if abort_event.is_set():
        return

    # ─── Interface Statistics ──────────────────────────────
    await emitter.info("Step 2/3 — Interface statistics...")
    await emitter.progress(0.6)
    iface_stats = None
    if interface:
        iface_stats = await _gather_interface_stats(project_id, interface, emitter)

    if abort_event.is_set():
        return

    # ─── tshark Capture ────────────────────────────────────
    await emitter.info("Step 3/3 — Packet capture (15s)...")
    if tools.find_tool("tshark") and interface:
        await _tshark_capture(project_id, interface, emitter, abort_event)
    else:
        await emitter.warning("tshark not available. Skipping packet capture.")
    await emitter.progress(1.0)

    # ─── Build summary ─────────────────────────────────────
    summary = {
        "arp_entries": arp_data["total"],
        "duplicate_macs": arp_data["dupes"],
        "duplicates_detail": arp_data.get("duplicates_detail", []),
        "interfaces_detected": len(arp_data.get("interfaces", {})),
        "primary_interface": interface,
        "interface_stats": iface_stats,
    }

    dup_msg = ""
    if arp_data.get("duplicates_detail"):
        dup_items = [f"{d['mac']} → {', '.join(d['ips'])}" for d in arp_data["duplicates_detail"][:5]]
        dup_msg = f", Duplicados: {'; '.join(dup_items)}"

    await emitter.success(
        f"Link health: {summary['arp_entries']} ARP, "
        f"{summary['duplicate_macs']} duplicate MACs{dup_msg}, "
        f"{summary['interfaces_detected']} interfaces"
        + (f", {interface} {iface_stats.get('speed','?')}" if interface else "")
    )
    await emitter.complete(summary)


async def _gather_interface_stats(project_id, interface, emitter) -> dict:
    """Gather interface statistics. Returns parsed stats dict."""
    if tools.is_windows:
        cmd = ["powershell", "-Command",
               f"Get-NetAdapter -Name '{interface}' | Select-Object Name,LinkSpeed,FullDuplex | Format-List"]
    else:
        cmd = ["sh", "-c", (
            f"cat /sys/class/net/{interface}/speed 2>/dev/null; "
            f"cat /sys/class/net/{interface}/duplex 2>/dev/null; "
            f"ip -s link show {interface} 2>/dev/null"
        )]

    _, stdout, _ = await run_tool(cmd, timeout=10.0)

    # Parse basic stats
    speed = None
    duplex = None
    rx_bytes = None
    tx_bytes = None
    rx_errors = None

    lines = stdout.splitlines()
    # First line from /sys/class/net/X/speed
    if lines and lines[0].strip().isdigit():
        s = int(lines[0].strip())
        speed = f"{s} Mbps" if s > 0 else None
    # Second line from /sys/class/net/X/duplex
    if len(lines) > 1 and lines[1].strip() in ("full", "half"):
        duplex = lines[1].strip()

    for line in lines[2:] if len(lines) > 2 else lines:
        line = line.strip()
        if "Speed" in line or "LinkSpeed" in line:
            m = re.search(r"(\d+)\s*(Mbps|Gbps)", line)
            if m: speed = f"{m.group(1)} {m.group(2)}"
        if "Duplex" in line:
            duplex = line.split(":")[-1].strip() if ":" in line else line.strip()
        if "RX:" in line:
            m = re.search(r"bytes\s+(\d+)", line)
            if m: rx_bytes = int(m.group(1))
        if "TX:" in line:
            m = re.search(r"bytes\s+(\d+)", line)
            if m: tx_bytes = int(m.group(1))
        if "errors" in line.lower() and "rx" in line.lower():
            m = re.search(r"(\d+)", line)
            if m: rx_errors = int(m.group(1))

    stats = {
        "speed": speed or "desconocido",
        "duplex": duplex or "desconocido",
        "rx_bytes": rx_bytes,
        "tx_bytes": tx_bytes,
        "rx_errors": rx_errors or 0,
    }

    # Store raw output
    async with async_session() as db:
        stat = InterfaceStat(
            project_id=project_id,
            interface_name=interface,
            speed=speed,
            duplex=duplex,
            received_bytes=rx_bytes,
            sent_bytes=tx_bytes,
            received_errors=rx_errors,
            raw_output=stdout[:2000],
        )
        db.add(stat)
        await db.commit()

    await emitter.info(f"Interface {interface}: speed={speed}, duplex={duplex}")
    return stats


async def _analyze_arp(project_id, emitter) -> dict:
    """Analyze ARP table for duplicate MACs. Returns stats dict."""
    args = tools.arp_cmd
    await emitter.info(f"ARP analysis: {' '.join(args)}")
    returncode, stdout, stderr = await run_tool(args, timeout=10.0)
    if returncode != 0:
        await emitter.warning(f"ARP command failed (rc={returncode}): {stderr[:200]}")
        return {"total": 0, "dupes": 0, "interfaces": {}}

    mac_ips = {}
    duplicate_found = False
    entries_found = 0
    interfaces = {}  # iface_name -> count

    async with async_session() as db:
        for line in stdout.splitlines():
            # Find IP and MAC patterns
            ip_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
            mac_match = re.search(r"([0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2}[:-][0-9A-Fa-f]{2})", line)

            if ip_match and mac_match:
                ip = ip_match.group(1)
                mac = mac_match.group(1).upper()
                is_dup = mac in mac_ips

                # Extract interface name (last column in arp output)
                parts = line.split()
                iface = parts[-1] if len(parts) > 1 else "unknown"
                if iface not in ("Interfaz", "Iface", "Interface"):
                    interfaces[iface] = interfaces.get(iface, 0) + 1

                entry = ArpEntry(
                    project_id=project_id,
                    ip_address=ip,
                    mac_address=mac,
                    interface=iface if iface not in ("Interfaz", "Iface", "Interface") else None,
                    is_duplicate=is_dup,
                )
                db.add(entry)
                entries_found += 1

                if is_dup:
                    duplicate_found = True
                    await emitter.warning(f"DUPLICATE MAC: {mac} -> {mac_ips[mac]} and {ip}")
                    await emitter.emit_finding(
                        severity="ALTA",
                        description=f"MAC duplicada: {mac} en {mac_ips[mac]} y {ip}",
                        layer="L2",
                        category="arp_spoof",
                        source=ip,
                        action="Investigar posible ARP spoofing o IP duplicada",
                    )

                mac_ips[mac] = ip

        await db.commit()
        logger.info(f"ARP: stored {entries_found} entries across {len(interfaces)} interfaces")

    if not duplicate_found:
        await emitter.success("ARP table: no duplicate MACs found.")

    # Count actual duplicates (MACs with >1 IP)
    dup_macs = {mac: ips for mac, ips in mac_ips.items()}
    dup_count = sum(1 for mac in dup_macs if list(mac_ips.keys()).count(mac) == 0)
    # Find MACs with multiple IPs
    mac_to_ips = {}
    for ip, mac in mac_ips.items():
        mac_to_ips.setdefault(mac, []).append(ip)
    duplicates_detail = [{"mac": mac, "ips": ips} for mac, ips in mac_to_ips.items() if len(ips) > 1]

    return {
        "total": entries_found,
        "dupes": len(duplicates_detail),
        "interfaces": interfaces,
        "duplicates_detail": duplicates_detail[:10],  # limit to 10
    }


async def _tshark_capture(project_id, interface, emitter, abort_event):
    """Run a short tshark capture and analyze it."""
    from pathlib import Path
    import tempfile

    data_dir = Path(settings.DATA_DIR) / project_id
    data_dir.mkdir(parents=True, exist_ok=True)
    cap_file = str(data_dir / f"capture_l2_{datetime.utcnow():%Y%m%d_%H%M%S}.pcapng")

    tshark_path = tools.find_tool("tshark")
    if not tshark_path:
        return

    # Capture
    await emitter.info(f"Capturing packets on {interface}...")
    args = tools.tshark_capture_cmd(interface, 15, cap_file)
    await run_tool(args, timeout=25.0)

    # Analyze
    filters = [
        ("STP BPDUs (loops)", "stp"),
        ("Broadcast traffic", "eth.dst==ff:ff:ff:ff:ff:ff"),
        ("CRC/FCS errors", "eth.fcs_bad==1"),
        ("TCP retransmissions", "tcp.analysis.retransmission"),
        ("Modbus traffic", "tcp.port==502 or tcp.port==503 or tcp.port==504"),
        ("EtherNet/IP", "tcp.port==44818 or udp.port==2222"),
        ("Profinet", "pn_rt or pn_dcp"),
    ]

    async with async_session() as db:
        for label, filt in filters:
            if abort_event.is_set():
                return

            args = tools.tshark_analyze_cmd(cap_file, filt)
            _, stdout, _ = await run_tool(args, timeout=15.0)
            count = len([l for l in stdout.splitlines() if l.strip()])

            event = CaptureEvent(
                project_id=project_id,
                category=label.split("(")[0].strip().lower().replace(" ", "_"),
                packet_count=count,
                capture_file=cap_file,
            )
            db.add(event)

            if count > 0:
                await emitter.warning(f"{label}: {count} packets")

        await db.commit()

    await emitter.info(f"Capture saved: {cap_file}")
