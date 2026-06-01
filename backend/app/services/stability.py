"""Phase 2 — Stability monitoring: continuous ping, micro-outage detection."""

import asyncio
import logging
import re
from datetime import datetime

from app.config import settings
from app.database import async_session
from app.models.monitoring import PingSample, MicroOutage
from app.models.discovery import Target
from app.services.os_abstraction import tools
from app.workers.async_subprocess import run_tool
from app.workers.concurrency import TaskPool

logger = logging.getLogger(__name__)


async def run_stability(
    project_id: str,
    phase_number: int,
    config,
    emitter,
    abort_event: asyncio.Event,
):
    """Run Phase 2: Stability monitoring."""
    duration = getattr(config, "monitor_duration", 120)
    interval = getattr(config, "monitor_interval", 0.5)

    await emitter.info(f"Stability monitoring: {duration}s with {interval}s interval")
    await emitter.progress(0.0)

    # Get alive targets
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(
            select(Target).where(
                Target.project_id == project_id,
                Target.status == "alive",
            )
        )
        targets = result.scalars().all()

    if not targets:
        await emitter.warning("No alive targets found. Run Phase 1 first.")
        await emitter.complete({"targets_monitored": 0})
        return

    # Build monitoring target list
    monitor_targets = [{"label": t.ip_address, "ip": t.ip_address} for t in targets[:20]]
    # Also include gateway if configured
    from sqlalchemy import select
    from app.models.project import Project
    async with async_session() as db:
        result = await db.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one_or_none()
        if project and project.gateway:
            monitor_targets.insert(0, {"label": "Gateway", "ip": project.gateway})

    await emitter.info(f"Monitoring {len(monitor_targets)} targets...")

    # Per-target statistics
    stats = {
        t["label"]: {
            "rtts": [], "losses": 0, "cur_streak": 0,
            "max_streak": 0, "streaks": [], "ip": t["ip"],
        }
        for t in monitor_targets
    }

    pool = TaskPool(max_workers=20)
    iterations = int(duration / interval)
    start_time = datetime.utcnow()

    for i in range(iterations):
        if abort_event.is_set():
            await emitter.warning("Monitoring aborted.")
            break

        async def ping_target(target):
            ip = target["ip"]
            args = tools.ping_cmd(ip, count=1, timeout=1.0)
            _, stdout, _ = await run_tool(args, timeout=2.0)

            if tools.is_windows:
                up = "TTL=" in stdout.upper()
            else:
                up = "ttl=" in stdout.lower()

            rtt = None
            if up:
                match = re.search(r"time[=<](\d+\.?\d*)\s*ms", stdout, re.IGNORECASE)
                if match:
                    rtt = float(match.group(1))

            return target["label"], target["ip"], up, rtt

        # Ping all targets concurrently
        tasks = [ping_target(t) for t in monitor_targets]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                continue

            label, ip, up, rtt = result
            s = stats[label]

            if up:
                s["rtts"].append(rtt or 0)
                if s["cur_streak"] >= 3:
                    s["streaks"].append(s["cur_streak"])
                s["cur_streak"] = 0

                await emitter.emit_ping_result(
                    target=ip, target_label=label, rtt_ms=rtt,
                )

                # Persist sample
                async with async_session() as db:
                    from sqlalchemy import select
                    target_result = await db.execute(
                        select(Target).where(
                            Target.project_id == project_id,
                            Target.ip_address == ip,
                        )
                    )
                    t = target_result.scalar_one_or_none()
                    if t:
                        sample = PingSample(
                            project_id=project_id,
                            target_id=t.id,
                            target_ip=ip,
                            target_label=label,
                            rtt_ms=rtt,
                            loss=False,
                        )
                        db.add(sample)
                        await db.commit()
            else:
                s["losses"] += 1
                s["cur_streak"] += 1
                s["max_streak"] = max(s["max_streak"], s["cur_streak"])

                if s["cur_streak"] == 1:
                    await emitter.warning(f"Micro-outage detected: {label} ({ip})")

                await emitter.emit_ping_result(
                    target=ip, target_label=label, loss=True,
                )

                # Persist loss
                async with async_session() as db:
                    from sqlalchemy import select
                    target_result = await db.execute(
                        select(Target).where(
                            Target.project_id == project_id,
                            Target.ip_address == ip,
                        )
                    )
                    t = target_result.scalar_one_or_none()
                    if t:
                        sample = PingSample(
                            project_id=project_id,
                            target_id=t.id,
                            target_ip=ip,
                            target_label=label,
                            loss=True,
                        )
                        db.add(sample)
                        await db.commit()

        progress = 0.1 + (0.85 * (i + 1) / iterations)
        await emitter.progress(progress)

        if not abort_event.is_set():
            await asyncio.sleep(interval)

    # Record micro-outages
    for label, s in stats.items():
        if s["max_streak"] >= 3:
            async with async_session() as db:
                from sqlalchemy import select
                target_result = await db.execute(
                    select(Target).where(
                        Target.project_id == project_id,
                        Target.ip_address == s["ip"],
                    )
                )
                t = target_result.scalar_one_or_none()
                if t:
                    outage = MicroOutage(
                        project_id=project_id,
                        target_id=t.id,
                        target_ip=s["ip"],
                        target_label=label,
                        start_time=datetime.utcnow(),
                        end_time=datetime.utcnow(),
                        duration_ms=s["max_streak"] * int(interval * 1000),
                        consecutive_losses=s["max_streak"],
                    )
                    db.add(outage)
                    await db.commit()

    # Build summary
    summary = {
        "targets_monitored": len(monitor_targets),
        "duration_s": (datetime.utcnow() - start_time).total_seconds(),
        "targets": {
            label: {
                "ip": s["ip"],
                "rtt_avg": round(sum(s["rtts"]) / len(s["rtts"]), 1) if s["rtts"] else None,
                "rtt_min": min(s["rtts"]) if s["rtts"] else None,
                "rtt_max": max(s["rtts"]) if s["rtts"] else None,
                "losses": s["losses"],
                "pct_loss": round(s["losses"] / iterations * 100, 2),
                "max_streak": s["max_streak"],
            }
            for label, s in stats.items()
        },
    }

    # Check for critical findings
    for label, ts in summary["targets"].items():
        if ts["pct_loss"] > 1:
            await emitter.emit_finding(
                severity="ALTA",
                description=f"Pérdida de paquetes crítica en {label} ({ts['ip']}): {ts['pct_loss']}%",
                layer="L3/L1",
                category="packet_loss",
                source=ts["ip"],
                evidence=f"RTT_avg={ts['rtt_avg']}ms, max_streak={ts['max_streak']}",
                action="Revisar cableado, duplex, carga del enlace",
            )

    await emitter.success(f"Stability monitoring complete. {len(monitor_targets)} targets.")
    await emitter.complete(summary)
