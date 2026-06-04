# Voice AI Platform

Real-time voice agents for dental clinics — inbound call handling, appointment booking, SMS confirmations, and an operations dashboard with latency and cost KPIs.

**Milestone:** M1 (receptionist agent, streaming voice pipeline, live monitoring)

---

## Overview

Voice AI Platform connects clinic phone lines to an AI receptionist that answers calls, collects booking details, schedules appointments via a PMS connector, and sends SMS confirmations. A Next.js dashboard gives clinic staff live call visibility, call history, IVR analytics, and a KPI board aligned to sub-500ms end-to-end latency targets.

```
Caller → Twilio → FastAPI (webhooks + WebSocket media stream)
                      ↓
              Deepgram STT → Claude (receptionist) → Cartesia TTS
                      ↓
         Supabase Postgres + Redis sessions → Dashboard API → Next.js UI
```

## Features


| Area          | Capabilities                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------- |
| **Voice**     | Twilio Media Streams, Deepgram Nova STT, Cartesia Sonic TTS, barge-in and utterance-end tuning                |
| **Agent**     | Receptionist agent with structured booking extraction, streaming LLM responses, appointment confirmation flow |
| **Telephony** | Inbound webhooks, gather fallback, call status callbacks, dev SMS mock                                        |
| **Data**      | Clinics, patients, calls, transcripts; per-turn latency metrics and cost tracking                             |
| **Dashboard** | Live calls, call history, IVR paths, agent config, KPI board with p95 latency and cost/min                    |
| **Ops**       | Health and Prometheus metrics, M1 acceptance scripts, simulated call testing (no phone required)              |


## Architecture

```mermaid
flowchart LR
  subgraph Telephony
    TW[Twilio]
  end

  subgraph Backend["FastAPI Backend"]
    WH[Webhooks]
    WS[Media Stream WS]
    CC[Call Controller]
    VP[Voice Pipeline]
    AG[Receptionist Agent]
    WH --> CC
    WS --> VP --> AG
    CC --> AG
  end

  subgraph Voice["Voice Providers"]
    DG[Deepgram STT]
    CL[Anthropic Claude]
    CA[Cartesia TTS]
  end

  subgraph Storage
    PG[(Supabase Postgres)]
    RD[(Redis)]
  end

  subgraph Frontend
    DB[Next.js Dashboard]
  end

  TW --> WH
  TW --> WS
  VP --> DG
  AG --> CL
  VP --> CA
  CC --> PG
  CC --> RD
  DB --> Backend
```



## Tech Stack


| Layer     | Technologies                                                 |
| --------- | ------------------------------------------------------------ |
| API       | Python 3.11+, FastAPI, Uvicorn, SQLAlchemy (async), Pydantic |
| Voice     | Deepgram, Anthropic Claude, Cartesia, Twilio                 |
| Data      | Supabase (Postgres), Redis                                   |
| Dashboard | Next.js 14, React 18, Tailwind CSS, SWR, Recharts            |
| Deploy    | Railway (backend), Vercel (dashboard)                        |


## Repository Structure

```
voice-ai/
├── backend/              # FastAPI application
│   ├── app/
│   │   ├── agents/       # Receptionist and future agents
│   │   ├── api/          # REST, webhooks, metrics
│   │   ├── orchestration/# Call sessions and controller
│   │   ├── telephony/    # TwiML, media streams, audio
│   │   ├── tools/        # PMS, scheduler, SMS
│   │   └── voice_pipeline/
│   └── tests/
├── dashboard/            # Next.js operations UI
├── supabase/             # Migrations and seed data
├── scripts/              # Env sync, KPI reports, DB helpers
├── Makefile              # Local dev automation
└── docker-compose.yml    # Redis for local development
```

## Prerequisites

- **Docker** — Redis and Supabase local stack
- **Make** — dev workflows (`make help`)
- **Supabase CLI** — installed via `make install-cli`
- **Python 3.11+** — backend (uv or venv recommended)
- **Node.js 20+** — dashboard
- **API keys** (for live calls): Twilio, Deepgram, Anthropic, Cartesia

## Quick Start

### 1. Bootstrap

```bash
make setup
```

Creates the Python virtualenv and copies `backend/.env` from `backend/.env.example`.

### 2. Start infrastructure

```bash
make infra-up
make db-reset
```

Starts Supabase locally, Redis, syncs database credentials into `backend/.env`, and applies migrations plus seed data.

### 3. Configure secrets

Edit `backend/.env` and add your provider keys:

```env
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_PHONE_NUMBER=
DEEPGRAM_API_KEY=
ANTHROPIC_API_KEY=
CARTESIA_API_KEY=
CARTESIA_VOICE_ID=
PUBLIC_BASE_URL=          # ngrok HTTPS URL in dev
```

For local dashboard development:

```bash
make dashboard-install
```

### 4. Run services

**Terminal 1 — API**

```bash
make backend-dev
```

**Terminal 2 — Dashboard** (optional)

```bash
make dashboard-dev
```


| Service         | URL                                                      |
| --------------- | -------------------------------------------------------- |
| API             | [http://localhost:8000](http://localhost:8000)           |
| API docs        | [http://localhost:8000/docs](http://localhost:8000/docs) |
| Dashboard       | [http://localhost:3000](http://localhost:3000)           |
| Supabase Studio | [http://127.0.0.1:54323](http://127.0.0.1:54323)         |


### 5. Verify M1 health

```bash
make m1-check
make m1-simulate    # simulated booking turn (no phone)
make m1-kpis        # full KPI gate report
```

## Twilio Webhook Setup

Expose the API to Twilio (development):

```bash
make ngrok
# Set PUBLIC_BASE_URL in backend/.env to your ngrok HTTPS URL
make env-sync
make twilio-urls      # prints webhook URLs for the Twilio console
```

Configure your Twilio phone number:


| Setting                | Value                                      |
| ---------------------- | ------------------------------------------ |
| Voice URL (POST)       | `{PUBLIC_BASE_URL}/webhooks/twilio/voice`  |
| Status callback (POST) | `{PUBLIC_BASE_URL}/webhooks/twilio/status` |


When Deepgram and Cartesia keys are set, calls use the WebSocket media stream at `wss://{host}/ws/twilio/media` for low-latency streaming.

## Make Targets

Run `make help` for the full list. Common commands:


| Command                             | Description                               |
| ----------------------------------- | ----------------------------------------- |
| `make setup`                        | First-time install (CLI, venv, env file)  |
| `make infra-up` / `make infra-down` | Start/stop Supabase + Redis               |
| `make db-reset`                     | Reset DB with migrations and seed         |
| `make backend-dev`                  | FastAPI with hot reload on :8000          |
| `make dashboard-dev`                | Next.js on :3000                          |
| `make backend-test`                 | Run pytest suite                          |
| `make m1-check`                     | Health, metrics, infra smoke test         |
| `make m1-kpis`                      | M1 KPI gate report                        |
| `make m1-watch`                     | Live KPI board (polls every 5s)           |
| `make sync-clinic`                  | Sync dev clinic Twilio number from `.env` |
| `make clean`                        | Stop stale :8000 process, clear caches    |


## Deployment

### Backend (Railway)

1. Set the service **Root Directory** to `backend`.
2. Point **Railway Config File** to `/backend/railway.toml`.
3. Configure environment variables from `backend/.env.example` (production values).
4. Set `DATABASE_URL` to your hosted Supabase Postgres connection string.
5. Health check: `GET /health`.

### Dashboard (Vercel)

1. Import the `dashboard/` directory as a Next.js project.
2. Set `NEXT_PUBLIC_API_URL` to your production API origin if not using a reverse proxy.
3. Add the Vercel origin to `CORS_ORIGINS` in the backend environment.

### Production database

```bash
make db-migrate-prod
```

Applies migrations and seed against `backend/.env.production`.

## M1 KPI Gates


| Metric                  | Target                                               |
| ----------------------- | ---------------------------------------------------- |
| End-to-end p95 latency  | < 500 ms                                             |
| Cost per inbound minute | Tracked against CEO model (~$0.024/min dev estimate) |
| Booking flow            | Structured output + optional SMS confirmation        |
| Observability           | Per-turn STT / LLM / TTS breakdown via `/metrics`    |


Use `make m1-kpis` or the dashboard **KPI board** (`/dashboard/kpis`) to monitor gates during testing.

## API Overview


| Endpoint                       | Purpose                                          |
| ------------------------------ | ------------------------------------------------ |
| `GET /health`                  | Liveness (degraded mode if DB/Redis unavailable) |
| `GET /metrics/latency`         | Latency histograms                               |
| `GET /metrics/kpi-summary`     | M1 KPI aggregates                                |
| `GET /api/dashboard/`*         | Dashboard data (calls, KPIs, clinics)            |
| `POST /webhooks/twilio/voice`  | Inbound call handler                             |
| `WS /ws/twilio/media`          | Streaming audio pipeline                         |
| `POST /api/test/simulate-turn` | Dev booking simulation                           |


Interactive API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)



