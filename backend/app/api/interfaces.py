"""Network interface detection API."""

import asyncio
import ipaddress
import logging
import re
import subprocess
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.project import Project
from app.services.os_abstraction import tools

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects/{project_id}/interfaces", tags=["interfaces"])


class InterfaceInfo(BaseModel):
    name: str
    display_name: str
    ip_address: str
    netmask: str
    network_cidr: str
    mac_address: Optional[str] = None
    is_loopback: bool = False
    is_up: bool = True
    has_link: bool = True  # True = cable conectado / interfaz operativa


@router.get("", response_model=List[InterfaceInfo])
async def detect_interfaces(project_id: str, db: AsyncSession = Depends(get_db)):
    """Detect network interfaces on the host machine."""
    # Verify project exists
    result = await db.execute(select(Project).where(Project.id == project_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Project not found")

    return await _detect_interfaces()


async def _detect_interfaces() -> List[InterfaceInfo]:
    """Detect network interfaces. Runs in thread pool to avoid blocking."""
    return await asyncio.to_thread(_detect_sync)


def _detect_sync() -> List[InterfaceInfo]:
    """Synchronous interface detection (runs in thread)."""
    interfaces = []

    if tools.is_windows:
        interfaces = _detect_windows()
    else:
        interfaces = _detect_linux()

    # Sort: real interfaces first (with link > no link > down), loopback last
    interfaces.sort(key=lambda i: (i.is_loopback, not i.has_link, not i.is_up, i.name))
    return interfaces


def _detect_linux() -> List[InterfaceInfo]:
    """Detect interfaces on Linux using `ip addr`."""
    try:
        r = subprocess.run(["ip", "-j", "addr"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            import json
            data = json.loads(r.stdout)
            return _parse_ip_json(data)
    except Exception:
        pass

    # Fallback: parse `ip addr` text output
    try:
        r = subprocess.run(["ip", "addr"], capture_output=True, text=True, timeout=5)
        return _parse_ip_text(r.stdout)
    except Exception:
        pass

    return []


def _parse_ip_json(data: list) -> List[InterfaceInfo]:
    """Parse `ip -j addr` JSON output."""
    interfaces = []
    for iface in data:
        name = iface.get("ifname", "")
        if not name:
            continue

        is_loopback = iface.get("link_type") == "loopback" or name == "lo"
        is_up = "UP" in iface.get("flags", [])
        has_link = iface.get("operstate", "").upper() in ("UP", "UNKNOWN")
        mac = iface.get("address", "")

        for addr_info in iface.get("addr_info", []):
            if addr_info.get("family") != "inet":
                continue

            local = addr_info.get("local", "")
            prefix = addr_info.get("prefixlen", 24)

            try:
                net = ipaddress.ip_network(f"{local}/{prefix}", strict=False)
                network_cidr = str(net)
            except ValueError:
                network_cidr = f"{local}/{prefix}"

            interfaces.append(InterfaceInfo(
                name=name,
                display_name=f"{name} ({local})",
                ip_address=local,
                netmask=str(ipaddress.ip_network(f"0.0.0.0/{prefix}").netmask),
                network_cidr=network_cidr,
                mac_address=mac if mac else None,
                is_loopback=is_loopback,
                is_up=is_up,
                has_link=has_link,
            ))

    return interfaces


def _parse_ip_text(stdout: str) -> List[InterfaceInfo]:
    """Fallback: parse text output of `ip addr`."""
    interfaces = []
    current_iface = ""
    current_mac = ""
    is_up = False

    for line in stdout.splitlines():
        # Match interface line: "2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> ..."
        iface_match = re.match(r"^\d+:\s+(\S+):\s*<(.+)>", line)
        if iface_match:
            current_iface = iface_match.group(1)
            flags = iface_match.group(2)
            is_up = "UP" in flags
            has_link = "LOWER_UP" in flags or "RUNNING" in flags
            # Extract MAC if present
            m = re.search(r"link/\w+\s+([0-9a-f:]+)", line, re.IGNORECASE)
            current_mac = m.group(1) if m else ""
            continue

        # Match inet line: "    inet 192.168.1.10/24 ..."
        inet_match = re.match(r"\s+inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", line)
        if inet_match and current_iface:
            ip = inet_match.group(1)
            prefix = int(inet_match.group(2))

            try:
                net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
                network_cidr = str(net)
            except ValueError:
                network_cidr = f"{ip}/{prefix}"

            interfaces.append(InterfaceInfo(
                name=current_iface,
                display_name=f"{current_iface} ({ip})",
                ip_address=ip,
                netmask=str(ipaddress.ip_network(f"0.0.0.0/{prefix}").netmask),
                network_cidr=network_cidr,
                mac_address=current_mac if current_mac else None,
                is_loopback=(current_iface == "lo"),
                is_up=is_up,
                has_link=has_link,
            ))

    return interfaces


def _detect_windows() -> List[InterfaceInfo]:
    """Detect interfaces on Windows using PowerShell."""
    try:
        ps_script = (
            "Get-NetIPAddress -AddressFamily IPv4 | "
            "Select-Object InterfaceAlias, IPAddress, PrefixLength | "
            "ConvertTo-Json"
        )
        r = subprocess.run(
            ["powershell", "-Command", ps_script],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode == 0 and r.stdout.strip():
            import json
            data = json.loads(r.stdout)
            if isinstance(data, dict):
                data = [data]

            interfaces = []
            for item in data:
                name = item.get("InterfaceAlias", "")
                ip = item.get("IPAddress", "")
                prefix = item.get("PrefixLength", 24)

                if not ip or not name:
                    continue

                try:
                    net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
                    network_cidr = str(net)
                except ValueError:
                    network_cidr = f"{ip}/{prefix}"

                interfaces.append(InterfaceInfo(
                    name=name,
                    display_name=f"{name} ({ip})",
                    ip_address=ip,
                    netmask=str(ipaddress.ip_network(f"0.0.0.0/{prefix}").netmask),
                    network_cidr=network_cidr,
                    is_loopback=(name.lower().startswith("lo")),
                    is_up=True,
                    has_link=True,  # Windows: cannot easily detect link state
                ))
            return interfaces
    except Exception:
        pass

    return []
