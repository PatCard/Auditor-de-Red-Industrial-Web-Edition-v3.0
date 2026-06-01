"""Phase orchestrator — manages phase execution lifecycle."""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from app.database import async_session
from app.models.report import PhaseRun, Finding
from app.schemas.phase import PhaseConfig
from app.ws.manager import manager

logger = logging.getLogger(__name__)

# In-memory counter for finding IDs per project
_finding_counters: dict[str, int] = {}


def _next_finding_id(project_id: str) -> str:
    """Generate sequential finding IDs (HAL-001, HAL-002, ...)."""
    _finding_counters[project_id] = _finding_counters.get(project_id, 0) + 1
    return f"HAL-{_finding_counters[project_id]:03d}"


class ProgressEmitter:
    """Helper to emit progress and log events via WebSocket."""

    def __init__(self, project_id: str, phase_number: int):
        self.project_id = project_id
        self.phase_number = phase_number
        self._current_progress = 0.0

    async def progress(self, value: float):
        """Update progress (0.0 to 1.0) — broadcasts WS + persists to DB."""
        self._current_progress = value
        await manager.broadcast(
            self.project_id,
            "phase.status",
            {"phase": self.phase_number, "status": "running", "progress": value},
        )
        # Persist to DB so polling works
        try:
            async with async_session() as db:
                from sqlalchemy import select
                result = await db.execute(
                    select(PhaseRun).where(
                        PhaseRun.project_id == self.project_id,
                        PhaseRun.phase_number == self.phase_number,
                        PhaseRun.status == "running",
                    ).order_by(PhaseRun.started_at.desc()).limit(1)
                )
                run = result.scalar_one_or_none()
                if run:
                    run.progress = value
                    await db.commit()
        except Exception:
            pass  # Don't break the scan if DB update fails

    async def log(self, level: str, message: str):
        """Emit a log message."""
        await manager.broadcast(
            self.project_id,
            "phase.log",
            {
                "phase": self.phase_number,
                "level": level,
                "message": message,
                "timestamp": datetime.utcnow().strftime("%H:%M:%S.%f")[:-3],
            },
        )

    async def info(self, msg: str):
        await self.log("info", msg)

    async def success(self, msg: str):
        await self.log("success", msg)

    async def warning(self, msg: str):
        await self.log("warning", msg)

    async def error(self, msg: str):
        await self.log("error", msg)

    async def complete(self, summary: dict):
        """Emit phase.complete event + persist summary to DB."""
        await manager.broadcast(
            self.project_id,
            "phase.complete",
            {"phase": self.phase_number, "summary": summary},
        )
        try:
            async with async_session() as db:
                from sqlalchemy import select
                result = await db.execute(
                    select(PhaseRun).where(
                        PhaseRun.project_id == self.project_id,
                        PhaseRun.phase_number == self.phase_number,
                        PhaseRun.status == "running",
                    ).order_by(PhaseRun.started_at.desc()).limit(1)
                )
                run = result.scalar_one_or_none()
                if run:
                    run.summary = summary
                    await db.commit()
        except Exception:
            pass

    async def fail(self, error_msg: str, recoverable: bool = False):
        """Emit phase.error event."""
        await manager.broadcast(
            self.project_id,
            "phase.error",
            {"phase": self.phase_number, "error": error_msg, "recoverable": recoverable},
        )

    async def emit_finding(
        self,
        severity: str,
        description: str,
        phase: int = None,
        layer: str = None,
        category: str = None,
        source: str = None,
        evidence: str = None,
        action: str = None,
    ):
        """Emit a finding event and persist to DB."""
        phase = phase or self.phase_number
        finding_id = _next_finding_id(self.project_id)

        # Emit via WebSocket
        await manager.broadcast(
            self.project_id,
            "finding",
            {
                "phase": phase,
                "severity": severity,
                "category": category,
                "description": description,
            },
        )

        # Persist to DB
        async with async_session() as db:
            finding = Finding(
                project_id=self.project_id,
                finding_id=finding_id,
                phase=phase,
                severity=severity,
                layer=layer,
                category=category,
                description=description,
                evidence=evidence,
                action=action,
                source=source,
            )
            db.add(finding)
            await db.commit()

    async def emit_host_found(self, ip: str, hostname: str = None, os_family: str = None,
                               vendor: str = None, latency_ms: float = None):
        """Emit a host.found event."""
        await manager.broadcast(
            self.project_id,
            "host.found",
            {"ip": ip, "hostname": hostname, "os_family": os_family,
             "vendor": vendor, "latency_ms": latency_ms},
        )

    async def emit_port_found(self, target: str, port: int, protocol: str = "tcp",
                               state: str = "open", service: str = None, version: str = None):
        """Emit a port.found event."""
        await manager.broadcast(
            self.project_id,
            "port.found",
            {"target": target, "port": port, "protocol": protocol,
             "state": state, "service": service, "version": version},
        )

    async def emit_ping_result(self, target: str, target_label: str, rtt_ms: float = None, loss: bool = False):
        """Emit a ping.result event."""
        await manager.broadcast(
            self.project_id,
            "ping.result",
            {
                "target": target,
                "target_label": target_label,
                "rtt_ms": rtt_ms,
                "loss": loss,
                "timestamp": datetime.utcnow().strftime("%H:%M:%S.%f")[:-3],
            },
        )


async def execute_phase(
    project_id: str,
    phase_number: int,
    config: PhaseConfig,
    phase_run_id: int,
    abort_event: asyncio.Event,
):
    """Execute a specific phase. Dispatches to the appropriate service.

    Args:
        project_id: UUID of the project.
        phase_number: 0-6.
        config: Phase configuration from the API.
        phase_run_id: Database ID of the PhaseRun record.
        abort_event: Set to abort the phase mid-execution.
    """
    emitter = ProgressEmitter(project_id, phase_number)

    await emitter.info(f"Starting Phase {phase_number}")

    try:
        if phase_number == 0:
            from app.services.tool_verifier import run_tool_verification
            await run_tool_verification(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 1:
            from app.services.discovery import run_discovery
            await run_discovery(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 2:
            from app.services.stability import run_stability
            await run_stability(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 3:
            from app.services.layer2 import run_layer2
            await run_layer2(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 4:
            from app.services.routing import run_routing
            await run_routing(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 5:
            from app.services.industrial import run_industrial
            await run_industrial(project_id, phase_number, config, emitter, abort_event)

        elif phase_number == 6:
            from app.services.bandwidth import run_bandwidth
            await run_bandwidth(project_id, phase_number, config, emitter, abort_event)

        else:
            await emitter.fail(f"Unknown phase: {phase_number}")

    except asyncio.CancelledError:
        await emitter.warning("Phase aborted by user")
        raise

    except Exception as e:
        logger.exception(f"Phase {phase_number} failed")
        await emitter.fail(str(e))
        raise
