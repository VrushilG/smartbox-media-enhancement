# Data Flow

Complete step-by-step journey from the n8n trigger to an enhanced image on disk with metadata in the database.

## Flow Diagram

```
n8n Manual Trigger
       │
       ▼
HTTP POST /scan
       │
       ▼
scan_directory()
  └─ Pillow reads each image
  └─ width < 1000 OR height < 1000?
         │ YES                  │ NO
         ▼                      ▼
  insert_asset()           log: skipped
  (status=pending)
         │
         ▼
  upscale_image.delay()
  (task pushed to Redis)
         │
         ▼
  /scan returns immediately
  { scanned: N, queued: N, skipped: N }
         │
         │  (meanwhile, in the Celery worker...)
         ▼
  upscale_image task picked up from Redis
         │
         ▼
  naming.py builds output path
  PROD-{product_id}_v1_{YYYYMMDD}.jpg
         │
         ▼
  upscaler.py: model.predict(image)
  (Real-ESRGAN 4x, CPU, patch-based)
         │
         ▼
  Save JPEG to images/output/
         │
         ▼
  update_asset_enhanced()
  (status=done, enhanced_width, enhanced_height, processed_at)
         │
         ▼
  Task result stored in Redis backend

GET /results
  └─ fetch_all_assets() from Postgres
  └─ Returns all rows ordered by created_at DESC
```

## Detailed Steps

### Step 1 — n8n Manual Trigger
The workflow in n8n starts with a Manual Trigger node. Clicking "Execute Workflow" in the n8n UI fires the chain.

### Step 2 — n8n HTTP Request Node
An HTTP Request node is configured with:
- Method: `POST`
- URL: `http://localhost:8000/scan`
- No body required

n8n sends the request and waits for the JSON response.

### Step 3 — FastAPI receives /scan
`main.py:scan()` reads `INPUT_DIR` and `QUALITY_THRESHOLD` from environment variables. Calls `scan_directory()` in `scanner.py`.

### Step 4 — Directory scan
`scanner.py` iterates over all files in `INPUT_DIR`. For each supported image type (.jpg, .jpeg, .png, .webp, .tiff, .bmp):
1. Opens the file with Pillow (`Image.open()`)
2. Reads `.size` — width and height in pixels (no full decode needed)
3. Compares: `width < 1000 OR height < 1000`
4. Returns action: `queue` or `skip`

### Step 5 — Database insert
For each image with action `queue`, `main.py` calls `db.insert_asset()`:
- Derives `product_id` from the filename stem (e.g. `product_001.jpg` → `product_001`)
- Reads file size in KB
- INSERTs a row into `image_assets` with `status = 'pending'`
- Returns the new `id` (auto-incremented serial)

### Step 6 — Task queued
`upscale_image.delay(asset_id, input_path, product_id, version=1)` serialises the task as JSON and pushes it onto the Redis queue. Control returns immediately — the scan endpoint does not wait for enhancement to complete.

### Step 7 — /scan response
FastAPI returns `{ "scanned": N, "queued": N, "skipped": N }` to n8n. n8n receives this as the workflow output.

### Step 8 — Celery worker picks up the task
The Celery worker (running in T3) is polling Redis. It deserialises the task JSON and calls `upscale_image()`.

### Step 9 — Output path built
`naming.py:build_output_filename()` constructs:
```
{OUTPUT_DIR}/PROD-{product_id}_v{version}_{YYYYMMDD}.jpg
```
Example: `images/output/PROD-product_001_v1_20260323.jpg`

### Step 10 — Real-ESRGAN inference
`upscaler.py` lazy-loads the RealESRGAN model on first call (singleton — loaded once per worker lifetime). Then:
1. Opens the input image with Pillow, converts to RGB
2. Passes the PIL Image to `model.predict()`
3. Inside predict: image is padded, split into 192px overlapping patches, passed through the neural network in batches of 4, stitched back together, unpadded
4. Returns an enhanced PIL Image at 4x the original resolution

### Step 11 — Output saved
`enhanced.save(output_path, format="JPEG", quality=95)` writes the upscaled image to `images/output/`.

### Step 12 — Database updated
`asyncio.run(_save_success(...))` calls `db.update_asset_enhanced()`:
- Sets `status = 'done'`
- Records `enhanced_path`, `enhanced_width`, `enhanced_height`
- Sets `processed_at = NOW()`

The connection pool is closed after each task update to prevent event loop conflicts.

### Step 13 — Results queryable
At any point, `GET /results` returns all rows from `image_assets` ordered newest first. This includes pending, done, and failed records with all metadata columns.

## Timing (approximate, current CPU setup)

| Step | Duration |
|---|---|
| /scan response (directory scan + DB insert + task queue) | < 1 second |
| Model load (first task only) | ~15 seconds |
| Real-ESRGAN inference per image (CPU, 500×375px input) | ~90–120 seconds |
| Real-ESRGAN inference per image (CPU, 300×300px input) | ~20–30 seconds |
| DB update after task | < 1 second |
