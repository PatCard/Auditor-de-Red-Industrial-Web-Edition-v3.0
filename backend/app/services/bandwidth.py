"""Phase 6 — Bandwidth testing with iPerf3."""

import asyncio
import json
import logging
from datetime import datetime

from app.config import settings
from app.database import async_session
from app.models.bandwidth import IperfResult
from app.services.os_abstraction import tools
from app.workers.async_subprocess import run_tool

logger = logging.getLogger(__name__)


async def run_bandwidth(project_id, phase_number, config, emitter, abort_event):
    """Run Phase 6: Bandwidth testing."""
    await emitter.info("Starting bandwidth tests...")
    await emitter.progress(0.0)

    iperf_path = tools.find_tool("iperf3")
    if not iperf_path:
        await emitter.warning("iPerf3 not available. Skipping bandwidth test.")
        await emitter.complete({"bandwidth_tests": 0})
        return

    server = getattr(config, "iperf_server", None)
    if not server:
        await emitter.warning("No iPerf3 server configured. Skipping.")
        await emitter.info("Run 'iperf3 -s' on a remote machine and provide its IP.")
        await emitter.complete({"bandwidth_tests": 0})
        return

    # ─── TCP Test ──────────────────────────────────────────
    await emitter.info(f"TCP bandwidth test to {server}...")
    await emitter.progress(0.2)

    try:
        args = tools.iperf3_tcp_cmd(server, duration=settings.IPERF_DEFAULT_DURATION)
        _, stdout, _ = await run_tool(args, timeout=60.0)

        try:
            data = json.loads(stdout)
            bps = data["end"]["sum_received"]["bits_per_second"]
            mbps = round(bps / 1_000_000, 1)

            await emitter.success(f"TCP throughput: {mbps} Mbps")

            async with async_session() as db:
                result = IperfResult(
                    project_id=project_id,
                    server=server,
                    protocol="tcp",
                    duration=settings.IPERF_DEFAULT_DURATION,
                    parallel_streams=4,
                    bits_per_second=bps,
                    mbps=mbps,
                    raw_json=stdout[:5000],
                )
                db.add(result)
                await db.commit()

        except (json.JSONDecodeError, KeyError) as e:
            await emitter.warning(f"Failed to parse iPerf3 TCP results: {e}")

    except Exception as e:
        await emitter.error(f"TCP test failed: {e}")

    await emitter.progress(0.6)

    if abort_event.is_set():
        return

    # ─── UDP Test ──────────────────────────────────────────
    await emitter.info(f"UDP jitter test to {server}...")
    await emitter.progress(0.7)

    try:
        args = tools.iperf3_udp_cmd(server)
        _, stdout, _ = await run_tool(args, timeout=40.0)

        try:
            data = json.loads(stdout)
            jitter = data["end"]["sum"]["jitter_ms"]
            loss = data["end"]["sum"]["lost_percent"]

            await emitter.success(f"UDP jitter: {jitter:.2f} ms | Loss: {loss:.2f}%")

            async with async_session() as db:
                result = IperfResult(
                    project_id=project_id,
                    server=server,
                    protocol="udp",
                    duration=20,
                    jitter_ms=jitter,
                    lost_percent=loss,
                    raw_json=stdout[:5000],
                )
                db.add(result)
                await db.commit()

        except (json.JSONDecodeError, KeyError) as e:
            await emitter.warning(f"Failed to parse iPerf3 UDP results: {e}")

    except Exception as e:
        await emitter.error(f"UDP test failed: {e}")

    await emitter.progress(1.0)
    await emitter.success("Bandwidth testing complete.")
    await emitter.complete({"bandwidth_tests": 2})
