"""Phase execution API."""

import asyncio
import logging
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.project import Project
from app.models.report import PhaseRun
from app.schemas.phase import PhaseConfig, PhaseStatus, PhaseRunResponse
from app.ws.manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects/{project_id}/phases", tags=["phases"])

# In-memory registry of running phase tasks: (project_id, phase_number) -> asyncio.Task
_running_phases: dict[tuple, asyncio.Task] = {}
# Abort events: (project_id, phase_number) -> asyncio.Event
_abort_events: dict[tuple, asyncio.Event] = {}


def get_abort_event(project_id: str, phase: int) -> asyncio.Event:
    """Get or create an abort event for a phase."""
    key = (project_id, phase)
    if key not in _abort_events:
        _abort_events[key] = asyncio.Event()
    return _abort_events[key]


@router.get("", response_model=List[PhaseRunResponse])
async def list_phase_runs(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get phase run history for a project."""
    result = await db.execute(
        select(PhaseRun)
        .where(PhaseRun.project_id == project_id)
        .order_by(PhaseRun.phase_number, PhaseRun.started_at.desc())
    )
    runs = result.scalars().all()
    return [PhaseRunResponse.model_validate(r) for r in runs]


@router.get("/{phase_number}/status", response_model=PhaseStatus)
async def get_phase_status(
    project_id: str, phase_number: int, db: AsyncSession = Depends(get_db)
):
    """Get the current status of a phase."""
    result = await db.execute(
        select(PhaseRun)
        .where(PhaseRun.project_id == project_id, PhaseRun.phase_number == phase_number)
        .order_by(PhaseRun.started_at.desc())
        .limit(1)
    )
    run = result.scalar_one_or_none()

    if not run:
        return PhaseStatus(phase_number=phase_number, status="pending")

    return PhaseStatus(
        phase_number=run.phase_number,
        status=run.status,
        progress=run.progress,
        started_at=run.started_at,
        completed_at=run.completed_at,
        summary=run.summary,
        error_message=run.error_message,
    )


@router.post("/{phase_number}/run", status_code=202)
async def start_phase(
    project_id: str,
    phase_number: int,
    config: PhaseConfig = PhaseConfig(),
    db: AsyncSession = Depends(get_db),
):
    """Start a phase execution. Returns immediately; progress via WebSocket."""
    # Validate project
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Check if phase is already running
    key = (project_id, phase_number)
    if key in _running_phases and not _running_phases[key].done():
        raise HTTPException(status_code=409, detail=f"Phase {phase_number} is already running")

    # Validate phase number
    if phase_number not in range(0, 7):  # 0-6
        raise HTTPException(status_code=400, detail="Invalid phase number (0-6)")

    # Create PhaseRun record
    phase_run = PhaseRun(
        project_id=project_id,
        phase_number=phase_number,
        status="running",
        progress=0.0,
        config=config.model_dump(),
        started_at=datetime.utcnow(),
    )
    db.add(phase_run)

    # Update project status
    project.status = "running"

    await db.commit()
    await db.refresh(phase_run)

    # Launch phase in background
    abort_event = get_abort_event(project_id, phase_number)
    abort_event.clear()

    task = asyncio.create_task(
        _execute_phase(project_id, phase_number, config, phase_run.id, abort_event),
        name=f"phase_{project_id}_{phase_number}",
    )
    _running_phases[key] = task

    return {"message": f"Phase {phase_number} started", "phase_run_id": phase_run.id}


@router.post("/{phase_number}/stop", status_code=200)
async def stop_phase(project_id: str, phase_number: int):
    """Abort a running phase."""
    key = (project_id, phase_number)
    if key not in _running_phases or _running_phases[key].done():
        raise HTTPException(status_code=404, detail="Phase is not running")

    abort_event = get_abort_event(project_id, phase_number)
    abort_event.set()
    await manager.broadcast(
        project_id,
        "phase.log",
        {
            "phase": phase_number,
            "level": "warning",
            "message": "Phase abort requested. Waiting for cleanup...",
            "timestamp": "",
        },
    )
    return {"message": f"Abort signal sent to phase {phase_number}"}


async def _execute_phase(
    project_id: str,
    phase_number: int,
    config: PhaseConfig,
    phase_run_id: int,
    abort_event: asyncio.Event,
):
    """Background task that runs a phase and manages its lifecycle."""
    from app.database import async_session
    from app.services.phase_orchestrator import execute_phase

    try:
        await execute_phase(
            project_id=project_id,
            phase_number=phase_number,
            config=config,
            phase_run_id=phase_run_id,
            abort_event=abort_event,
        )
        # Mark as completed
        async with async_session() as db:
            result = await db.execute(select(PhaseRun).where(PhaseRun.id == phase_run_id))
            run = result.scalar_one_or_none()
            if run:
                run.status = "completed"
                run.progress = 1.0
                run.completed_at = datetime.utcnow()

            # Update project status if all phases done
            project_result = await db.execute(select(Project).where(Project.id == project_id))
            project = project_result.scalar_one_or_none()
            if project:
                project.status = "completed"

            await db.commit()

    except asyncio.CancelledError:
        async with async_session() as db:
            result = await db.execute(select(PhaseRun).where(PhaseRun.id == phase_run_id))
            run = result.scalar_one_or_none()
            if run:
                run.status = "aborted"
                run.completed_at = datetime.utcnow()
            await db.commit()

        await manager.broadcast(
            project_id, "phase.status",
            {"phase": phase_number, "status": "aborted", "progress": 0},
        )

    except Exception as e:
        logger.exception(f"Phase {phase_number} failed for project {project_id}")
        async with async_session() as db:
            result = await db.execute(select(PhaseRun).where(PhaseRun.id == phase_run_id))
            run = result.scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = str(e)
                run.completed_at = datetime.utcnow()

            project_result = await db.execute(select(Project).where(Project.id == project_id))
            project = project_result.scalar_one_or_none()
            if project:
                project.status = "failed"

            await db.commit()

        await manager.broadcast(
            project_id, "phase.error",
            {"phase": phase_number, "error": str(e), "recoverable": False},
        )

    finally:
        key = (project_id, phase_number)
        _running_phases.pop(key, None)
