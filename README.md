# Auditor de Red Industrial — Web Edition v3.0

Aplicación web moderna para auditoría de redes industriales. Convierte el script CLI `audit_red_industrial.py` en una plataforma web con dashboards en tiempo real.

## Arquitectura

- **Frontend**: React 19 + TypeScript + Tailwind CSS v4 + Recharts + Zustand
- **Backend**: FastAPI + SQLAlchemy async + SQLite (WAL mode) + WebSockets
- **Despliegue**: Docker Compose (backend + frontend + nginx)

## Inicio rápido (desarrollo)

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend

```bash
cd frontend
npm install
npx vite --port 5173
```

El frontend en `http://localhost:5173` hace proxy de `/api` y `/ws` al backend en `localhost:8000` automáticamente.

## Docker

```bash
docker compose up -d
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`

**Nota sobre ping en Docker**: El contenedor backend usa `network_mode: host` para permitir ICMP ping. Si no funciona, el sistema usa TCP ping como fallback.

## Fases de Auditoría

| Fase | Nombre | Descripción |
|------|--------|-------------|
| 0 | Verificación | Comprueba nmap, iperf3, tshark, ping |
| 1 | Descubrimiento | Ping sweep + escaneo de puertos industriales + detección OS |
| 2 | Estabilidad | Monitoreo continuo de latencia, pérdida, microcortes |
| 3 | Capa 2 | Broadcast, STP, errores CRC, tabla ARP, captura tshark |
| 4 | Routing | Tabla de rutas, traceroute, MTU, pathping |
| 5 | Industrial | Modbus TCP, EtherNet/IP, Profinet, SNMP |
| 6 | Ancho de banda | iPerf3 TCP y UDP (requiere servidor iPerf3 remoto) |

## API Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET/POST | `/api/projects` | Listar/crear proyectos |
| GET/PATCH/DELETE | `/api/projects/{id}` | Gestionar proyecto |
| GET/POST | `/api/projects/{id}/targets` | Gestionar targets |
| POST | `/api/projects/{id}/phases/{n}/run` | Ejecutar fase |
| POST | `/api/projects/{id}/phases/{n}/stop` | Detener fase |
| GET | `/api/projects/{id}/phases/{n}/status` | Estado de fase |
| GET | `/api/projects/{id}/results/pings` | Muestras de ping |
| GET | `/api/projects/{id}/results/ports` | Puertos escaneados |
| GET | `/api/projects/{id}/results/findings` | Hallazgos |
| POST | `/api/projects/{id}/reports/generate` | Generar reporte |
| WS | `/ws/projects/{id}` | WebSocket (eventos en tiempo real) |

## WebSocket Events

El backend emite eventos en tiempo real durante la ejecución de fases:

- `phase.status` — progreso de fase
- `phase.log` — mensajes de log
- `ping.result` — resultado de ping individual
- `host.found` — host descubierto
- `port.found` — puerto abierto detectado
- `finding` — hallazgo de seguridad/rendimiento
- `phase.complete` — fase finalizada
- `phase.error` — error en fase
- `tool.status` — disponibilidad de herramientas

## Requisitos del sistema

### Herramientas de red (opcionales pero recomendadas)
- **nmap**: escaneo de puertos y detección de servicios industriales
- **iperf3**: pruebas de ancho de banda
- **tshark** (Wireshark): captura y análisis de capa 2
- **ping**: medición de latencia

### Instalación en Linux
```bash
sudo apt install nmap iperf3 tshark iputils-ping traceroute
```

### Instalación en Windows
```bash
winget install Insecure.Nmap iPerf3.iPerf3 WiresharkFoundation.Wireshark
```

## Estructura del proyecto

```
primer_cc/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry
│   │   ├── config.py            # Settings
│   │   ├── database.py          # SQLAlchemy async + SQLite
│   │   ├── models/              # 16 modelos SQLAlchemy
│   │   ├── schemas/             # Pydantic validation
│   │   ├── api/                 # REST routers
│   │   ├── ws/                  # WebSocket manager
│   │   ├── services/            # Phase logic (0-6)
│   │   ├── workers/             # Async subprocess + TaskPool
│   │   └── utils/               # Network utilities
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── pages/               # Dashboard, CreateProject, ProjectDetail, PhaseRunner
│   │   ├── components/          # Layout + phase components
│   │   ├── hooks/               # useWebSocket + stores
│   │   ├── stores/              # Zustand state management
│   │   ├── types/               # TypeScript interfaces
│   │   └── lib/                 # API client + utilities
│   ├── Dockerfile
│   └── nginx.conf
├── docker-compose.yml
└── README.md
```
