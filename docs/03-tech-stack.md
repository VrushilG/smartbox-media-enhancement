# Tech Stack

## Full Stack Overview

| Layer | Technology | Version | Role |
|---|---|---|---|
| **Orchestration** | n8n | latest | Workflow trigger — Manual Trigger + HTTP Request node |
| **API** | FastAPI | 0.115+ | HTTP endpoints: /scan, /results, /health |
| **API Server** | Uvicorn | 0.30+ | ASGI server running FastAPI |
| **Task Queue** | Celery | 5.6.2 | Async job queue for upscaling tasks |
| **Message Broker** | Redis | alpine | Celery broker + result backend |
| **AI Inference** | py-real-esrgan | 2.0.0 | Super-resolution model wrapper |
| **ML Model** | RealESRGAN_x4.pth | — | Pre-trained 4x upscale weights (sberbank-ai) |
| **ML Framework** | PyTorch | 2.5.1+cu121 | Deep learning inference runtime |
| **Image I/O** | Pillow | 12+ | Open images, read dimensions, save output |
| **Database** | PostgreSQL 16 | 16 | Persistent metadata storage |
| **DB Driver** | asyncpg | 0.31+ | Async Postgres connection pool |
| **Containers** | Docker / Docker Compose | — | Redis container; Postgres reused from n8n |
| **Package Manager** | uv | 0.9+ | Python dependency management and venv |
| **Language** | Python | 3.12 | Application runtime |
| **Monitoring** | Flower | 2.0.1 | Celery task dashboard (optional) |

## Why These Choices

### FastAPI over Flask / Django
FastAPI provides async support natively (needed for asyncpg), automatic OpenAPI docs at `/docs`, and Pydantic validation — all with minimal boilerplate. The `/docs` UI is used directly in the demo to trigger scans and inspect results.

### Celery over background threads
Upscaling a single image takes 30–120 seconds on CPU. A synchronous HTTP request would time out. Celery decouples the slow inference from the API response, allowing `/scan` to return immediately while work happens asynchronously.

### Redis over RabbitMQ
Redis is already running in the n8n infrastructure. Using it as both the Celery broker and result backend avoids an extra container dependency.

### asyncpg over psycopg2
asyncpg is a pure-async Postgres driver — it integrates cleanly with FastAPI's async route handlers without blocking the event loop. psycopg2-binary is installed but only used for compatibility purposes.

### py-real-esrgan over other upscalers
- Open source, no API cost for the POC
- The `upscale()` function is a single swap point — production replaces the model call with Claid.ai
- Weights auto-download from HuggingFace on first run
- Produces visually superior results vs. bicubic interpolation for product photography

### n8n over custom scheduler
n8n is already deployed at Smartbox. Using it as the trigger means no new infrastructure and gives the marketing team a no-code interface to fire the pipeline manually or on a schedule in the future.

### uv over pip / poetry
uv manages the virtual environment, dependency resolution, and lock file in a single tool. It is significantly faster than pip and reproducible across machines via `uv.lock`.

## Python Dependencies (direct)

| Package | Purpose |
|---|---|
| `fastapi` | Web framework |
| `uvicorn[standard]` | ASGI server with WebSocket and hot-reload support |
| `celery[redis]` | Task queue with Redis transport |
| `redis` | Redis client for health checks |
| `py-real-esrgan` | Real-ESRGAN model and inference wrapper |
| `torch` | PyTorch ML runtime (CUDA 12.1 build installed) |
| `torchvision` | Image transforms used by Real-ESRGAN internals |
| `Pillow` | Image reading, dimension checks, saving output |
| `asyncpg` | Async PostgreSQL driver |
| `psycopg2-binary` | Sync PostgreSQL driver (compatibility) |
| `python-dotenv` | Load `.env` file into `os.environ` |
| `flower` | Celery monitoring web UI |

## Infrastructure Diagram

```
Windows 11 Host
├── Python 3.12 (.venv managed by uv)
│   ├── FastAPI process (uvicorn, port 8000)
│   └── Celery worker process (-P solo)
│
└── Docker Desktop
    ├── redis:alpine  (port 6379)  ← this project's compose
    ├── n8n_postgres  (port 5432)  ← n8n's compose (reused)
    └── n8n           (port 5678)  ← n8n's compose
```
