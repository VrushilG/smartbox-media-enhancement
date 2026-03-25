# smartbox-media-enhancement — POC

## Project purpose
Automated image quality detection and enhancement pipeline for Smartbox marketing/DAM team.
Scans a local image directory, filters images below 1000px width or height, upscales them
using Real-ESRGAN (local, CUDA-accelerated), saves output with standardised naming, and
records full metadata in Postgres.

## Architecture confirmed
- n8n (already running at localhost:5678 via Docker) — manual trigger → HTTP Request node → POST /scan
- FastAPI (localhost:8000) — scan endpoint, results endpoint, health endpoint
- Redis (Docker) — Celery message broker
- Celery worker — processes upscale jobs async, Windows requires -P solo pool
- Real-ESRGAN via py-real-esrgan — local inference, NVIDIA GPU / CUDA
- Postgres (reuse existing n8n_postgres container) — new database called media_enhancement

## Package manager
Use uv exclusively. Never use pip directly.
- Install packages: uv add <package>
- Run scripts: uv run python <script>
- Virtual env is managed automatically by uv

## Project path
D:\Projects\smartbox-group\smartbox-media-enhancement

## Folder structure to create
```
smartbox-media-enhancement/
├── CLAUDE.md
├── docker-compose.yml        # Redis only — postgres reused from n8n stack
├── .env                      # all config lives here
├── pyproject.toml            # uv manages this
├── app/
│   ├── __init__.py
│   ├── main.py               # FastAPI app — routes only
│   ├── tasks.py              # Celery task — upscale_image()
│   ├── celery_app.py         # Celery instance + Redis config
│   ├── upscaler.py           # Real-ESRGAN wrapper — swappable to Claid in prod
│   ├── scanner.py            # Pillow quality check — width/height < threshold
│   ├── db.py                 # Postgres connection + all SQL (asyncpg)
│   └── naming.py             # PROD-{id}_v{version}_{YYYYMMDD}.jpg convention
└── images/
    ├── input/                # drop test images here
    └── output/               # enhanced images land here
```

## Environment variables (.env)
```
DATABASE_URL=postgresql://n8n:<password>@localhost:5432/media_enhancement
REDIS_URL=redis://localhost:6379/0
INPUT_DIR=D:/Projects/smartbox-group/smartbox-media-enhancement/images/input
OUTPUT_DIR=D:/Projects/smartbox-group/smartbox-media-enhancement/images/output
QUALITY_THRESHOLD=1000
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

## Postgres setup
- Reuse the existing container: n8n_postgres (already running)
- Create a NEW database inside it: media_enhancement
- Do NOT touch the n8n database
- Connection: same host/user/password as n8n's postgres

## Database schema — image_assets table
```sql
CREATE TABLE IF NOT EXISTS image_assets (
    id              SERIAL PRIMARY KEY,
    product_id      VARCHAR(50) NOT NULL,
    original_path   TEXT NOT NULL,
    enhanced_path   TEXT,
    original_width  INTEGER,
    original_height INTEGER,
    enhanced_width  INTEGER,
    enhanced_height INTEGER,
    file_size_kb    INTEGER,
    status          VARCHAR(20) DEFAULT 'pending',
    version         INTEGER DEFAULT 1,
    created_at      TIMESTAMP DEFAULT NOW(),
    processed_at    TIMESTAMP,
    tags            JSONB DEFAULT '{}'
);
```

## Quality check logic
Use Pillow (PIL) to read image dimensions.
Flag for upscaling if: width < QUALITY_THRESHOLD OR height < QUALITY_THRESHOLD
This is pixel dimensions (not DPI). QUALITY_THRESHOLD defaults to 1000.

## Upscaler
- Library: py-real-esrgan
- Device: CUDA (NVIDIA GPU) with CPU fallback
- Scale: 4x
- Model weights auto-download on first run to weights/ directory
- The upscaler.py must be swappable — production version replaces model.predict()
  with a Claid.ai API call, nothing else changes

## File naming convention
Pattern: PROD-{product_id}_v{version}_{YYYYMMDD}.jpg
Example: PROD-001_v1_20260322.jpg
Logic lives entirely in naming.py

## Celery — Windows requirement
ALWAYS use -P solo pool on Windows to avoid multiprocessing issues.
The celery_app.py must set: worker_pool = 'solo' in config.

## FastAPI endpoints to build
1. POST /scan
   - Scans INPUT_DIR
   - For each image: run quality check
   - If below threshold: INSERT into image_assets (status=pending), push Celery task
   - If above threshold: log as skipped
   - Returns: { scanned: N, queued: N, skipped: N }

2. GET /results
   - Returns all rows from image_assets ordered by created_at DESC
   - Include all columns including tags

3. GET /health
   - Returns: { status: ok, redis: ok/fail, db: ok/fail }

## docker-compose.yml — Redis only
```yaml
services:
  redis:
    image: redis:alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
volumes:
  redis_data:
```

## How to run (4 terminals)
```
T1: docker compose up redis
T2: uv run uvicorn app.main:app --reload --port 8000
T3: uv run celery -A app.celery_app worker --loglevel=info -P solo
T4: uv run celery -A app.celery_app flower --port=5555
```

## What the demo shows
1. n8n manual trigger → clicks Execute workflow
2. Celery terminal shows tasks being received and succeeded
3. Flower dashboard (localhost:5555) shows task status
4. FastAPI /docs (localhost:8000/docs) → GET /results shows metadata
5. images/output/ shows renamed enhanced files
6. Before/after file size and dimensions visible in Windows Explorer

## Dependencies to install via uv
- fastapi
- uvicorn[standard]
- celery[redis]
- redis
- Pillow
- torch (CUDA build — user must install manually, see note)
- py-real-esrgan
- asyncpg
- python-dotenv
- flower
- psycopg2-binary

## PyTorch CUDA note
torch must be installed with the CUDA build matching the user's driver.
Do NOT install torch via uv add directly — it will install the CPU version.
The user must run this separately:
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
(or the correct CUDA version for their system)
All other packages install normally via uv add.

## Code style
- Type hints on all functions
- Docstrings on all public functions
- No print statements — use Python logging module
- All config from .env via python-dotenv — no hardcoded values
- Each file does ONE thing only — no mixing concerns
```
