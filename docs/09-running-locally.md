# Running Locally

## Prerequisites

| Requirement | Notes |
|---|---|
| Windows 11 | Current target platform |
| Python 3.12 | Managed by uv |
| uv | Package manager — `pip install uv` once globally |
| Docker Desktop | For Redis (and n8n + Postgres if not already running) |
| n8n stack running | `n8n_postgres` container must be up for the DB connection |

## Environment Variables

All configuration lives in `.env` at the project root. **Never commit this file.**

| Variable | Example Value | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql://n8n:password@localhost:5432/media_enhancement` | Postgres connection string to the media_enhancement database |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis URL (used for health check) |
| `INPUT_DIR` | `D:/Projects/.../images/input` | Absolute path to the folder containing images to scan |
| `OUTPUT_DIR` | `D:/Projects/.../images/output` | Absolute path to the folder where enhanced images are saved |
| `QUALITY_THRESHOLD` | `1000` | Images with width OR height below this pixel value are queued |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis URL for Celery task broker |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | Redis URL for Celery result storage |

## Startup Order

Start services in this order — each depends on the previous:

### Terminal 1 — Redis (Docker)
```powershell
docker compose up redis
```
Redis must be running before the Celery worker or FastAPI start, as both connect to it on startup.

### Terminal 2 — FastAPI
```powershell
uv run uvicorn app.main:app --reload --port 8000
```
- `--reload` enables hot-reload on file changes (dev mode)
- On startup: connects to Postgres, creates `image_assets` table if it doesn't exist
- Swagger UI available at: `http://localhost:8000/docs`

### Terminal 3 — Celery Worker
```powershell
uv run celery -A app.celery_app worker --loglevel=info -P solo
```
- `-P solo` is **required on Windows** — avoids multiprocessing fork failures
- The worker registers the `app.tasks.upscale_image` task
- Real-ESRGAN model is loaded on first task (not at startup)

### Terminal 4 — Flower (optional)
```powershell
uv run celery -A app.celery_app flower --port=5555
```
- Celery monitoring dashboard at: `http://localhost:5555`
- Shows task status, history, worker info
- Not required for the pipeline to function

## File Naming Convention

Output files follow a strict pattern:

```
PROD-{product_id}_v{version}_{YYYYMMDD}.jpg
```

| Segment | Source | Example |
|---|---|---|
| `PROD-` | Fixed prefix | `PROD-` |
| `{product_id}` | Input filename stem | `product_001` |
| `_v{version}` | Version from DB record | `_v1` |
| `_{YYYYMMDD}` | Today's date at processing time | `_20260323` |
| `.jpg` | Fixed format | `.jpg` |

Full example: `PROD-product_001_v1_20260323.jpg`

The logic lives entirely in `app/naming.py` — `build_output_filename(product_id, version, output_dir)`.

## How to Add Test Images

Drop any `.jpg`, `.jpeg`, `.png`, `.webp`, `.tiff`, or `.bmp` file into:
```
images/input/
```

Images with width OR height below 1000px will be queued when you hit `/scan`.

To test with images that will be skipped, use images ≥ 1000px on both dimensions.

## Checking Results

**Via Swagger UI:**
1. Open `http://localhost:8000/docs`
2. Expand `GET /results`
3. Click "Try it out" → "Execute"

**Via Flower:**
1. Open `http://localhost:5555`
2. View task history, success/failure status, timing

**Via filesystem:**
- Enhanced images appear in `images/output/` as each Celery task completes

## Known Limitations (POC)

| Limitation | Impact | Future fix |
|---|---|---|
| CPU-only inference | ~90 seconds per image | Cloud GPU or Claid.ai API in production |
| No deduplication | Re-scanning the same directory inserts duplicate records | Add a unique index on `original_path` or check before insert |
| No retry logic | `max_retries=0` — failed tasks are not retried | Add Celery retry with exponential backoff |
| Solo worker pool | Only one task runs at a time | Multiple workers on Linux/cloud |
| Weights downloaded on first run | Requires internet access on first use | Bundle weights in Docker image for production |
| No authentication | API is open on localhost | Add API key middleware for production |
| Local file paths in DB | Paths are machine-specific | Use cloud storage URLs in production |
