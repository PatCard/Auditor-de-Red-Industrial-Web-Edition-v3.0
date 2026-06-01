# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Backend (FastAPI + SQLAlchemy async + SQLite)

```bash
cd backend
source ../.venv/bin/activate
# Run on port 8002 (default for this dev environment; note different from Docker port 8000)
PYTHONPATH=. uvicorn app.main:app --port 8002 --reload
```

### Frontend (React 19 + Vite + Tailwind CSS v4)

```bash
cd frontend
npx vite --port 5173 --host
# Vite proxies /api and /ws to localhost:8002 automatically
```

### Docker

```bash
docker compose up -d          # Frontend on :3000, Backend on :8000
```

### Linting

```bash
cd frontend && npm run lint    # ESLint + typescript-eslint
```

The backend has no lint step configured — use `python3 -m py_compile` to check for syntax errors on changed files.

## Architecture

This is an industrial network auditor (Auditor de Red Industrial v3.0) — a web platform for network discovery, stability monitoring, Layer 2 analysis, routing, industrial protocol scanning, and bandwidth testing. It wraps a former CLI script (`audit_red_industrial.py`) into a real-time web dashboard.

### Backend (`backend/app/`)

**Entry point**: `main.py` — creates the FastAPI app, registers CORS middleware, mounts API routers and the WebSocket endpoint.

**Phase execution model** (the core workflow):
- The system runs 7 sequential audit phases (0–6), each implemented as a separate service in `services/`.
- Phases are launched via `POST /api/projects/{id}/phases/{n}/run` → `api/phases.py` creates an `asyncio.Task` in `_running_phases` (in-memory dict).
- `services/phase_orchestrator.py` dispatches to the correct phase service based on `phase_number`.
- **All real-time feedback** flows through `ProgressEmitter` → `ws/manager.py` → WebSocket broadcasts. The emitter also persists progress to the `phase_runs` DB table as a fallback for polling clients.
- Phase abort: `api/phases.py` manages in-memory `asyncio.Event` objects (`_abort_events`). Setting the event signals the running phase service to stop (they all accept an `abort_event` parameter).

**Key backend modules**:
| Module | Role |
|--------|------|
| `config.py` | Settings via `pydantic-settings`. Loads from env/`.env`. Defines `INDUSTRIAL_PORTS` (Modbus, EtherNet/IP, Profinet, etc.) and worker limits. |
| `database.py` | Async SQLAlchemy engine (SQLite in WAL mode). `get_db()` is the FastAPI dependency. `init_db()` runs at startup. |
| `models/` | 11 SQLAlchemy ORM models across 7 files. `Project` is the root entity with cascading deletes to targets, phase_runs, findings. |
| `schemas/` | Pydantic models for API validation: `ProjectCreate`, `PhaseConfig`, `PhaseStatus`, etc. |
| `api/` | 5 routers: `projects` (CRUD + targets), `phases` (run/stop/status), `results` (pings/ports/outages/findings), `reports`, `interfaces` |
| `services/` | Phase implementations: `tool_verifier` (0), `discovery` (1), `stability` (2), `layer2` (3), `routing` (4), `industrial` (5), `bandwidth` (6). Plus `os_abstraction.py` (cross-platform command builders) and `phase_orchestrator.py` (dispatcher). |
| `workers/` | `async_subprocess.py`: runs external tools (nmap, ping, iperf3) via `asyncio.create_subprocess_exec`. `concurrency.py`: `TaskPool` — semaphore-gated async concurrency (max 80 workers for ping sweeps). |
| `ws/manager.py` | Singleton `ConnectionManager` with per-project rooms. `broadcast()` sends JSON to all connections in a project; `send_personal()` for single-socket messages. |

**Database**: SQLite via `aiosqlite`. WAL mode enabled at startup for concurrent read/write. The DB file lives in `./data/auditor.db`. Models use SQLAlchemy 2.0 Mapped-style column definitions. JSON fields (subnets, config) use `sqlalchemy.dialects.sqlite.JSON`.

### Frontend (`frontend/src/`)

**Stack**: React 19, TypeScript 6, Vite 8, Tailwind CSS v4, Zustand 5, React Router 6, Recharts 3.

**Routing** (`App.tsx`): BrowserRouter with a layout wrapper (`AppLayout`). Routes: `/` (Dashboard), `/projects/:id` (ProjectDetail), `/projects/:id/phase/:phase` (PhaseRunner). CreateProject is likely rendered as a modal/sheet within Dashboard.

**State management** (Zustand):
- `projectStore.ts`: projects list + current project, with CRUD actions that call the API.
- `phaseStore.ts`: per-phase state buckets (`Record<number, PhaseState>`). Each bucket holds status, logs (capped at 500), pingResults (capped at 500), hostsFound, portsFound. The WebSocket hook writes into this store.

**WebSocket** (`useWebSocket.ts`): Connects to `/ws/projects/{id}`, dispatches incoming events to the phase store by type (`phase.status`, `phase.log`, `ping.result`, `host.found`, `port.found`, `phase.complete`, `phase.error`, `finding`, `tool.status`). Reconnects with exponential backoff (1s → 30s max).

**API client** (`lib/api.ts`): Thin wrappers around `fetch` (`apiGet`, `apiPost`, `apiPatch`, `apiDelete`). In dev, uses relative URLs through Vite proxy; in prod, uses `VITE_API_URL` / `VITE_WS_URL` env vars. `wsUrl()` constructs the WebSocket URL similarly.

### Docker Architecture

- Backend container uses `network_mode: host` — required for ICMP ping to work. Without host networking, raw sockets are unavailable.
- Nginx serves React static files and proxies `/api/` and `/ws/` to the backend.
- The `data/` directory is volume-mounted for DB persistence.

### WebSocket Event Protocol

All WS messages are JSON: `{ type: string, payload: object }`.

**Server → Client events**: `phase.status`, `phase.log`, `ping.result`, `host.found`, `port.found`, `finding`, `phase.complete`, `phase.error`, `tool.status`, `pong`.

**Client → Server messages**: `phase.start` (redirected to REST API), `phase.stop` (sets abort event), `ping` (heartbeat).

## Run Configuration Notes

The dev server runs on **port 8002** (not 8000). The Vite frontend proxies to 8002. In Docker, the backend uses port 8000. This distinction matters when running `curl` health checks or testing API endpoints locally.

## External Tool Dependencies

The app shells out to these tools (checked at Phase 0):
- **nmap** — port scanning, OS detection, NSE scripts (industrial protocols)
- **iperf3** — bandwidth testing (Phase 6)
- **tshark** — packet capture and analysis (Phase 3)
- **ping** — latency measurement (all phases)

These are required at the OS level. The `services/os_abstraction.py` module provides platform-aware command building (Linux vs Windows).
