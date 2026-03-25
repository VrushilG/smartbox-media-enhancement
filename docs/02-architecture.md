# Architecture

## System Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│  n8n  (localhost:5678)                                              │
│                                                                     │
│   [Manual Trigger] ──► [HTTP Request: POST /scan]                  │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ HTTP POST
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  FastAPI  (localhost:8000)                                          │
│                                                                     │
│   /scan ──► scanner.py ──► insert_asset() ──► upscale_image.delay()│
│   /results ◄── fetch_all_assets()                                  │
│   /health ◄── check_db_health() + redis.ping()                     │
└──────────┬──────────────────────────────────┬───────────────────────┘
           │ asyncpg                          │ Celery .delay()
           ▼                                  ▼
┌──────────────────────┐          ┌──────────────────────────────────┐
│  Postgres            │          │  Redis  (localhost:6379)         │
│  (n8n_postgres       │          │                                  │
│   container:5432)    │          │  Celery task queue               │
│                      │          └──────────────┬───────────────────┘
│  media_enhancement   │                         │ task pickup
│  ├─ image_assets     │          ┌──────────────▼───────────────────┐
│    (metadata table)  │          │  Celery Worker  (-P solo)        │
│                      │          │                                  │
│  UPDATE status=done ◄┼──────────┤  upscale_image()                 │
│                      │ asyncpg  │   ├─ naming.py (output path)     │
└──────────────────────┘          │   ├─ upscaler.py (Real-ESRGAN)   │
                                  │   └─ db.py (update metadata)     │
                                  └──────────────┬───────────────────┘
                                                 │ writes file
                                                 ▼
                                  ┌──────────────────────────────────┐
                                  │  images/output/                  │
                                  │  PROD-{id}_v{n}_{YYYYMMDD}.jpg   │
                                  └──────────────────────────────────┘
```

## Component Breakdown

### `app/main.py` — FastAPI Routes

The entry point for all HTTP traffic. Three endpoints only — no business logic lives here.

- **Startup:** calls `ensure_schema()` to create the DB table if it doesn't exist
- **Shutdown:** calls `close_pool()` to cleanly release Postgres connections
- Imports from scanner, db, tasks — delegates everything, touches nothing directly

### `app/scanner.py` — Image Quality Gate

Reads the input directory using Python's `pathlib`. For each supported image file (jpg, png, webp, tiff, bmp), opens it with Pillow to read dimensions without fully decoding pixel data. Returns a list of dicts classifying each image as `queue` or `skip`.

The quality check is: `width < threshold OR height < threshold`. Both dimensions must pass for an image to be skipped. A landscape image that is tall but narrow will still be queued.

### `app/naming.py` — Output Filename Convention

Single pure function. No IO, no side effects. Takes `product_id`, `version`, and `output_dir` and returns the full path string. The datestamp is always today's date at call time. See [Running Locally](09-running-locally.md) for the naming pattern.

### `app/celery_app.py` — Celery Configuration

Creates the Celery application instance. Configures:
- Redis as both the message broker and result backend
- JSON serialisation for tasks and results
- `worker_pool = 'solo'` — required on Windows to avoid multiprocessing fork failures

This file is imported by both the FastAPI app (to call `.delay()`) and the worker process (to discover tasks).

### `app/upscaler.py` — Real-ESRGAN Wrapper

Wraps `py_real_esrgan.model.RealESRGAN` behind a single public function: `upscale(input_path, output_path)`. The model is loaded once per worker process (singleton pattern via `_model` global).

**This file is the production swap point.** In production, replace `model.predict(src)` with a Claid.ai API call. Nothing else in the codebase changes.

### `app/tasks.py` — Celery Task

Defines `upscale_image` — the single async job. Receives asset metadata, calls `upscale()`, then writes the result to Postgres. Uses `asyncio.run()` to call async DB functions from the synchronous Celery context. Closes the connection pool after each task to prevent event loop conflicts between sequential tasks.

### `app/db.py` — Database Layer

All Postgres interaction lives here. Uses `asyncpg` for async connection pooling. Exposes five async functions:
- `ensure_schema()` — idempotent table creation
- `insert_asset()` — creates a pending record, returns the new `id`
- `update_asset_enhanced()` — marks a record done with output metadata
- `update_asset_failed()` — marks a record failed, stores error in `tags` JSONB
- `fetch_all_assets()` — returns all rows for the `/results` endpoint
- `check_db_health()` — runs `SELECT 1` for the `/health` endpoint

### `docker-compose.yml` — Redis Only

Runs Redis on port 6379. Postgres is **not** in this file — it reuses the existing `n8n_postgres` container from the n8n Docker stack. The n8n compose file was updated to expose port 5432 to the host.
