"""WebSocket connection manager with per-project rooms."""

import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, Set

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections grouped by project ID."""

    def __init__(self):
        # project_id -> set of WebSocket connections
        self._rooms: Dict[str, Set[WebSocket]] = {}
        # connection -> project_id mapping
        self._conn_project: Dict[WebSocket, str] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, project_id: str):
        """Accept a WebSocket connection and join a project room."""
        await websocket.accept()
        async with self._lock:
            if project_id not in self._rooms:
                self._rooms[project_id] = set()
            self._rooms[project_id].add(websocket)
            self._conn_project[websocket] = project_id
        logger.info(f"WebSocket connected to project {project_id} (room size: {len(self._rooms[project_id])})")

    async def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket from its room."""
        async with self._lock:
            project_id = self._conn_project.pop(websocket, None)
            if project_id and project_id in self._rooms:
                self._rooms[project_id].discard(websocket)
                if not self._rooms[project_id]:
                    del self._rooms[project_id]
                logger.info(f"WebSocket disconnected from project {project_id}")

    async def broadcast(self, project_id: str, event_type: str, payload: dict):
        """Send an event to all connections in a project room."""
        message = json.dumps({
            "type": event_type,
            "payload": payload,
        })
        async with self._lock:
            connections = list(self._rooms.get(project_id, set()))

        dead_connections = []
        for ws in connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead_connections.append(ws)

        # Clean up dead connections
        if dead_connections:
            async with self._lock:
                for ws in dead_connections:
                    pid = self._conn_project.pop(ws, None)
                    if pid and pid in self._rooms:
                        self._rooms[pid].discard(ws)

    async def broadcast_to_all(self, event_type: str, payload: dict):
        """Send an event to all connected clients across all projects."""
        message = json.dumps({"type": event_type, "payload": payload})
        async with self._lock:
            all_connections = [
                (ws, pid) for pid, conns in self._rooms.items() for ws in conns
            ]

        dead = []
        for ws, _ in all_connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    pid = self._conn_project.pop(ws, None)
                    if pid and pid in self._rooms:
                        self._rooms[pid].discard(ws)

    async def send_personal(self, websocket: WebSocket, event_type: str, payload: dict):
        """Send an event to a single connection."""
        try:
            await websocket.send_text(json.dumps({"type": event_type, "payload": payload}))
        except Exception:
            await self.disconnect(websocket)

    def get_room_size(self, project_id: str) -> int:
        """Get the number of connections in a project room."""
        return len(self._rooms.get(project_id, set()))

    @property
    def total_connections(self) -> int:
        return sum(len(room) for room in self._rooms.values())


# Singleton instance
manager = ConnectionManager()
