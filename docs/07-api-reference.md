# API Reference

Base URL: `http://localhost:8000`

Interactive docs (Swagger UI): `http://localhost:8000/docs`

---

## POST /scan

Scans the input directory, queues low-quality images for upscaling, and returns a summary.

### Request

No request body required.

```
POST http://localhost:8000/scan
```

### What it does

1. Reads `INPUT_DIR` from environment (default: `images/input`)
2. Reads `QUALITY_THRESHOLD` from environment (default: `1000`)
3. For each image in the directory:
   - Reads pixel dimensions with Pillow
   - If `width < threshold OR height < threshold`: inserts a DB record and queues a Celery task
   - Otherwise: logs as skipped
4. Returns immediately — does not wait for upscaling to complete

### Response

```json
{
  "scanned": 2,
  "queued": 2,
  "skipped": 0
}
```

| Field | Type | Description |
|---|---|---|
| `scanned` | integer | Total number of image files found in the input directory |
| `queued` | integer | Number of images below threshold and sent to the upscale queue |
| `skipped` | integer | Number of images that already meet the quality threshold |

### Notes
- Re-scanning the same directory will insert new records each time (no deduplication)
- Files that are not images (non-supported extension) are silently ignored
- Supported formats: `.jpg`, `.jpeg`, `.png`, `.webp`, `.tiff`, `.bmp`

---

## GET /results

Returns all image asset records from the database, ordered newest first.

### Request

```
GET http://localhost:8000/results
```

No parameters.

### Response

Array of objects. One entry per record in `image_assets`.

```json
[
  {
    "id": 7,
    "product_id": "product_001",
    "original_path": "D:/Projects/.../images/input/product_001.jpg",
    "enhanced_path": "D:/Projects/.../images/output/PROD-product_001_v1_20260323.jpg",
    "original_width": 500,
    "original_height": 375,
    "enhanced_width": 2000,
    "enhanced_height": 1500,
    "file_size_kb": 45,
    "status": "done",
    "version": 1,
    "created_at": "2026-03-23T20:05:46.999000",
    "processed_at": "2026-03-23T20:07:48.449000",
    "tags": {}
  },
  {
    "id": 6,
    "product_id": "product_002",
    "original_path": "D:/Projects/.../images/input/product_002.jpg",
    "enhanced_path": "D:/Projects/.../images/output/PROD-product_002_v1_20260323.jpg",
    "original_width": 300,
    "original_height": 300,
    "enhanced_width": 1200,
    "enhanced_height": 1200,
    "file_size_kb": 22,
    "status": "done",
    "version": 1,
    "created_at": "2026-03-23T19:59:45.164000",
    "processed_at": "2026-03-23T20:00:08.449000",
    "tags": {}
  }
]
```

| Field | Type | Description |
|---|---|---|
| `id` | integer | Database primary key |
| `product_id` | string | Filename stem of the original image |
| `original_path` | string | Absolute path to the original file |
| `enhanced_path` | string \| null | Absolute path to the enhanced output; null if still pending |
| `original_width` | integer | Original image width in pixels |
| `original_height` | integer | Original image height in pixels |
| `enhanced_width` | integer \| null | Enhanced image width (4×); null until done |
| `enhanced_height` | integer \| null | Enhanced image height (4×); null until done |
| `file_size_kb` | integer | Original file size in KB |
| `status` | string | `pending`, `done`, or `failed` |
| `version` | integer | Enhancement version (currently always 1) |
| `created_at` | string (ISO 8601) | When the record was created |
| `processed_at` | string (ISO 8601) \| null | When processing completed or failed |
| `tags` | object | JSONB metadata; contains `{"error": "..."}` on failure |

---

## GET /health

Checks connectivity to Redis and Postgres.

### Request

```
GET http://localhost:8000/health
```

### Response — All healthy

```json
{
  "status": "ok",
  "redis": "ok",
  "db": "ok"
}
```

### Response — Degraded

```json
{
  "status": "degraded",
  "redis": "fail",
  "db": "ok"
}
```

| Field | Values | Description |
|---|---|---|
| `status` | `ok`, `degraded` | Overall status — `ok` only if both redis and db are `ok` |
| `redis` | `ok`, `fail` | Result of `redis.ping()` |
| `db` | `ok`, `fail` | Result of `SELECT 1` via asyncpg |

### How health is checked
- **Redis:** synchronous `redis.from_url().ping()` with a 2-second socket timeout
- **DB:** async `SELECT 1` through the asyncpg connection pool
