# Database

## Setup

The system reuses the existing `n8n_postgres` Docker container (PostgreSQL 16) that runs as part of the n8n stack. A **separate database** called `media_enhancement` was created inside it — the `n8n` database is never touched.

| Property | Value |
|---|---|
| Container | `n8n_postgres` |
| Host | `localhost` |
| Port | `5432` (exposed to host in n8n's docker-compose.yml) |
| User | `n8n` |
| Database | `media_enhancement` |
| Driver | asyncpg (async) |

## Schema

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

## Column Definitions

| Column | Type | Nullable | Description |
|---|---|---|---|
| `id` | SERIAL | No | Auto-incremented primary key |
| `product_id` | VARCHAR(50) | No | Derived from input filename stem (e.g. `product_001`) |
| `original_path` | TEXT | No | Absolute path to the source image |
| `enhanced_path` | TEXT | Yes | Absolute path to the output image; NULL until processing completes |
| `original_width` | INTEGER | Yes | Width of the original image in pixels |
| `original_height` | INTEGER | Yes | Height of the original image in pixels |
| `enhanced_width` | INTEGER | Yes | Width of the enhanced image (4× original); NULL until done |
| `enhanced_height` | INTEGER | Yes | Height of the enhanced image (4× original); NULL until done |
| `file_size_kb` | INTEGER | Yes | File size of the original image in kilobytes |
| `status` | VARCHAR(20) | Yes | Lifecycle state: `pending`, `done`, or `failed` |
| `version` | INTEGER | Yes | Enhancement version (1 for first run; can be incremented for re-processing) |
| `created_at` | TIMESTAMP | Yes | When the record was inserted (set by Postgres `NOW()`) |
| `processed_at` | TIMESTAMP | Yes | When upscaling completed or failed; NULL until then |
| `tags` | JSONB | Yes | Flexible metadata bag; on failure: `{"error": "...message..."}` |

## Status Lifecycle

```
INSERT            Celery task done      Celery task fails
  │                     │                     │
  ▼                     ▼                     ▼
pending  ──────────►  done            ──►  failed
```

## SQL Operations (app/db.py)

### ensure_schema
Runs once at FastAPI startup. Idempotent — uses `CREATE TABLE IF NOT EXISTS`.

### insert_asset
```sql
INSERT INTO image_assets
    (product_id, original_path, original_width, original_height, file_size_kb, status)
VALUES ($1, $2, $3, $4, $5, 'pending')
RETURNING id
```
Called per image in `/scan`. Returns the new row's `id` which is passed to the Celery task.

### update_asset_enhanced
```sql
UPDATE image_assets
SET enhanced_path   = $1,
    enhanced_width  = $2,
    enhanced_height = $3,
    status          = 'done',
    processed_at    = NOW()
WHERE id = $4
```
Called by the Celery task after successful upscaling.

### update_asset_failed
```sql
UPDATE image_assets
SET status       = 'failed',
    processed_at = NOW(),
    tags         = tags || jsonb_build_object('error', $1::text)
WHERE id = $2
```
Called by the Celery task if upscaling throws an exception. Error message is merged into the `tags` JSONB column.

### fetch_all_assets
```sql
SELECT * FROM image_assets ORDER BY created_at DESC
```
Returns all rows, newest first. Used by `GET /results`.

### check_db_health
```sql
SELECT 1
```
Simple liveness check used by `GET /health`.

## Connection Pooling

`asyncpg.create_pool()` creates a connection pool on first use (lazy init). The pool is a module-level singleton in `db.py`.

In the Celery worker, the pool is explicitly closed after each task (`close_pool()`) because each `asyncio.run()` call creates a new event loop. If the pool from the previous loop is reused in a new loop, asyncpg raises `InterfaceError: Future attached to a different loop`. Closing and recreating the pool per task avoids this.

In the FastAPI app the pool lives for the full server lifetime (created on startup, closed on shutdown via the lifespan context manager).
