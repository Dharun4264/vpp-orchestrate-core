# VPP Orchestrate Core

Virtual Power Plant (VPP) Software Coordination Layer MVP for **Smart India Hackathon 2026 — Problem Statement 25105**.

## Architecture

```text
Telemetry Simulator ──MQTT──► Mosquitto Broker ──MQTT──► FastAPI Backend ──REST──► Next.js Dashboard
                                    │                           │
                                    │                           └── PuLP Optimizer
                                    └── topic: vpp/telemetry
```

## Quick Start (Docker)

```bash
docker compose up --build
```

| Service            | URL                     |
| ------------------ | ----------------------- |
| Frontend Dashboard | http://localhost:3000   |
| Backend API        | http://localhost:8000   |
| API Docs           | http://localhost:8000/docs |
| MQTT Broker        | localhost:1883          |

## Local Development (without Docker)

### 1. MQTT Broker

Run Mosquitto locally on port `1883`, or start only the broker:

```bash
docker compose up mosquitto
```

### 2. Backend

```bash
cd backend-api
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Telemetry Simulator

```bash
cd data-adapters
pip install -r requirements.txt
python simulator.py
```

### 4. Frontend

```bash
cd frontend-dashboard
npm install
npm run dev
```

## API

**GET** `/api/live-metrics` — Latest MQTT telemetry plus optimization dispatch recommendation.

## Project Layout

```text
vpp-orchestrate-core/
├── docker-compose.yml
├── mosquitto/
├── data-adapters/simulator.py
├── optimization-engine/solver.py
├── backend-api/main.py
└── frontend-dashboard/app/page.tsx
```
