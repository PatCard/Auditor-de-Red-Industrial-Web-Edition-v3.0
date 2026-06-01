"""Phase 0 — Tool verification and availability check."""

import asyncio
import logging

from app.services.os_abstraction import tools
from app.ws.manager import manager

logger = logging.getLogger(__name__)


async def run_tool_verification(
    project_id: str,
    phase_number: int,
    config,
    emitter,
    abort_event: asyncio.Event,
):
    """Check availability of network tools and report status."""
    await emitter.info("Verifying available network tools...")
    await emitter.progress(0.0)

    tool_names = ["nmap", "iperf3", "tshark", "ping"]
    tool_status = {}

    for i, name in enumerate(tool_names):
        if abort_event.is_set():
            return

        path = tools.find_tool(name)
        version = tools._get_version(name) if path else None
        available = path is not None

        tool_status[name] = {
            "available": available,
            "path": path,
            "version": version,
        }

        await manager.broadcast(
            project_id,
            "tool.status",
            {
                "tool": name,
                "available": available,
                "version": version,
                "path": path,
            },
        )

        if available:
            await emitter.success(f"Tool '{name}' found: {path} ({version or 'version unknown'})")
        else:
            await emitter.warning(f"Tool '{name}' NOT found. Some features will be unavailable.")

        await emitter.progress((i + 1) / len(tool_names))

    # Summary
    available_count = sum(1 for t in tool_status.values() if t["available"])

    summary = {
        "tools_checked": len(tool_names),
        "tools_available": available_count,
        "tool_status": tool_status,
    }

    if available_count == len(tool_names):
        await emitter.success("All network tools are available.")
    else:
        await emitter.warning(f"{available_count}/{len(tool_names)} tools available.")

    await emitter.complete(summary)
