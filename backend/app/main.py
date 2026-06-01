"""FastAPI application — Network Industrial Auditor Web Edition."""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.ws.manager import manager

# --- Logging ---
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# --- Lifespan ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    logger.info("Starting Network Auditor backend...")
    await init_db()
    logger.info("Database initialized.")
    yield
    logger.info("Shutting down Network Auditor backend...")


# --- App ---
app = FastAPI(
    title="Auditor de Red Industrial - Web Edition",
    description="Network discovery, stability, Layer 2, routing, industrial traffic, and bandwidth analysis",
    version="3.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- REST API ---
from app.api.projects import router as projects_router
from app.api.phases import router as phases_router
from app.api.results import router as results_router
from app.api.reports import router as reports_router

app.include_router(projects_router)
app.include_router(phases_router)
app.include_router(results_router)
app.include_router(reports_router)

from app.api.interfaces import router as interfaces_router
app.include_router(interfaces_router)


# --- Health Check ---
@app.get("/health")
async def health():
    return {"status": "ok", "version": "3.0.0", "connections": manager.total_connections}


# --- WebSocket Endpoint ---
@app.websocket("/ws/projects/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket endpoint for real-time project communication.

    Receives: { type: "phase.start"|"phase.stop"|..., payload: {...} }
    Sends: { type: "phase.status"|"ping.result"|"host.found"|..., payload: {...} }
    """
    await manager.connect(websocket, project_id)

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await manager.send_personal(
                    websocket, "error",
                    {"message": "Invalid JSON"},
                )
                continue

            msg_type = message.get("type", "")
            payload = message.get("payload", {})

            if msg_type == "phase.start":
                # Phase start is handled via REST API (POST /phases/{n}/run)
                # because it requires DB access
                await manager.send_personal(
                    websocket, "phase.log",
                    {
                        "phase": payload.get("phase", 0),
                        "level": "info",
                        "message": "Use POST /api/projects/{id}/phases/{n}/run to start a phase",
                        "timestamp": "",
                    },
                )

            elif msg_type == "phase.stop":
                from app.api.phases import get_abort_event
                phase = payload.get("phase", 0)
                abort_event = get_abort_event(project_id, phase)
                abort_event.set()
                await manager.broadcast(
                    project_id, "phase.log",
                    {
                        "phase": phase,
                        "level": "warning",
                        "message": "Abort requested via WebSocket",
                        "timestamp": "",
                    },
                )

            elif msg_type == "ping":
                # Heartbeat
                await manager.send_personal(
                    websocket, "pong", {"timestamp": payload.get("timestamp", "")},
                )

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected from project {project_id}")
    except Exception as e:
        logger.error(f"WebSocket error for project {project_id}: {e}")
    finally:
        await manager.disconnect(websocket)
