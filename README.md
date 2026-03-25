# Smartbox Media Enhancement

Automated image quality detection and AI upscaling pipeline for the Smartbox marketing and DAM team.

Scans a local image directory, identifies images below 1000px (width or height), upscales them 4× using Real-ESRGAN, saves output with standardised naming, and records full metadata in Postgres — all triggered from n8n with a single click.

---

## How It Works

```
n8n Manual Trigger
      │
      ▼
POST /scan  (FastAPI)
      │
      ├─► Pillow reads each image → checks dimensions
      ├─► Below 1000px? → INSERT to Postgres + queue Celery task
      └─► Returns { scanned, queued, skipped }

Celery Worker (background)
      │
      ├─► Real-ESRGAN 4x upscale (CPU, patch-based)
      ├─► Saves to images/output/PROD-{id}_v1_{YYYYMMDD}.jpg
      └─► Updates Postgres: status=done, enhanced dimensions

GET /results  → full metadata for all processed images
```

---

## Quick Start

**Prerequisites:** Python 3.12, uv, Docker Desktop, n8n stack running (`n8n_postgres` container must be up)

```powershell
# T1 — Redis
docker compose up redis

# T2 — API server
uv run uvicorn app.main:app --reload --port 8000

# T3 — Celery worker
uv run celery -A app.celery_app worker --loglevel=info -P solo

# T4 — Flower dashboard (optional)
uv run celery -A app.celery_app flower --port=5555
```

Then trigger via n8n or directly:

```
POST http://localhost:8000/scan
```

Drop test images into `images/input/` before triggering. Enhanced images appear in `images/output/`.

---

## Project Structure

```
smartbox-media-enhancement/
├── app/
│   ├── main.py          # FastAPI routes: /scan, /results, /health
│   ├── scanner.py       # Pillow quality check — width/height < threshold
│   ├── naming.py        # PROD-{id}_v{version}_{YYYYMMDD}.jpg convention
│   ├── celery_app.py    # Celery instance + Redis config
│   ├── upscaler.py      # Real-ESRGAN wrapper — swap point for Claid.ai in prod
│   ├── tasks.py         # upscale_image Celery task
│   └── db.py            # asyncpg pool + all SQL operations
├── images/
│   ├── input/           # Drop images here
│   └── output/          # Enhanced images saved here
├── weights/             # RealESRGAN_x4.pth (auto-downloaded on first run)
├── docs/                # Full documentation (see below)
├── docker-compose.yml   # Redis only — Postgres reused from n8n stack
├── .env                 # All config (not committed)
└── pyproject.toml       # uv-managed dependencies
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/scan` | Scan input dir, queue low-quality images |
| `GET` | `/results` | All processed image records from Postgres |
| `GET` | `/health` | Redis + Postgres connectivity check |

Interactive docs: `http://localhost:8000/docs`

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Orchestration | n8n (manual trigger + HTTP node) |
| API | FastAPI + Uvicorn |
| Task queue | Celery + Redis |
| AI upscaling | Real-ESRGAN (py-real-esrgan, RRDBNet 4×) |
| ML runtime | PyTorch 2.5.1 (CUDA 12.1 build) |
| Database | PostgreSQL 16 (asyncpg) |
| Package manager | uv |

---

## Configuration

All config lives in `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | — | Postgres connection string |
| `INPUT_DIR` | `images/input` | Source images directory |
| `OUTPUT_DIR` | `images/output` | Enhanced images directory |
| `QUALITY_THRESHOLD` | `1000` | Min pixel dimension — images below this are queued |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis broker |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | Redis result store |

---

## Documentation

Full documentation is in the [`docs/`](docs/) folder:

| Document | Description |
|----------|-------------|
| [01 — Overview](docs/01-overview.md) | Purpose, problem statement, current status |
| [02 — Architecture](docs/02-architecture.md) | System diagram, component breakdown |
| [03 — Tech Stack](docs/03-tech-stack.md) | All technologies, versions, and why |
| [04 — Data Flow](docs/04-data-flow.md) | Step-by-step journey from trigger to output |
| [05 — Image Enhancement](docs/05-image-enhancement.md) | Real-ESRGAN deep dive, patch strategy |
| [06 — Database](docs/06-database.md) | Schema, SQL operations, connection pooling |
| [07 — API Reference](docs/07-api-reference.md) | Full endpoint docs with examples |
| [08 — n8n Integration](docs/08-n8n-integration.md) | Workflow setup, HTTP node config |
| [09 — Running Locally](docs/09-running-locally.md) | Env vars, startup order, known limitations |
| [10 — Production Roadmap](docs/10-production-roadmap.md) | How to take this to production |

---

## Production Note

`app/upscaler.py` is designed as a **single swap point**. In production, replace `model.predict()` with a [Claid.ai](https://claid.ai) API call — nothing else in the codebase changes. See [Production Roadmap](docs/10-production-roadmap.md) for the full upgrade path.
