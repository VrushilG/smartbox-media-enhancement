"""FastAPI application: /scan, /results, /health endpoints."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import redis as redis_sync
from dotenv import load_dotenv
from fastapi import FastAPI

from app.db import check_db_health, close_pool, ensure_schema, fetch_all_assets, insert_asset
from app.scanner import scan_directory
from app.tasks import upscale_image

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create schema on startup; close DB pool on shutdown."""
    await ensure_schema()
    yield
    await close_pool()


app = FastAPI(title="Smartbox Media Enhancement", lifespan=lifespan)


@app.post("/scan")
async def scan(
) -> dict[str, int]:
    """Scan INPUT_DIR, queue low-quality images for upscaling.

    Returns:
        JSON with keys: scanned, queued, skipped.
    """
    input_dir = os.getenv("INPUT_DIR", "images/input")
    threshold = int(os.getenv("QUALITY_THRESHOLD", "1000"))

    images = scan_directory(input_dir, threshold)

    queued = 0
    skipped = 0

    for img in images:
        if img["action"] == "skip":
            logger.info("Skipping (above threshold): %s", img["path"])
            skipped += 1
            continue

        # Derive product_id from filename stem (strip extension)
        product_id = Path(img["path"]).stem
        file_size_kb = int(Path(img["path"]).stat().st_size / 1024)

        asset_id = await insert_asset(
            product_id=product_id,
            original_path=img["path"],
            original_width=img["width"],
            original_height=img["height"],
            file_size_kb=file_size_kb,
        )

        upscale_image.delay(
            asset_id=asset_id,
            input_path=img["path"],
            product_id=product_id,
            version=1,
        )
        logger.info("Queued asset_id=%d for %s", asset_id, img["path"])
        queued += 1

    return {"scanned": len(images), "queued": queued, "skipped": skipped}


@app.get("/results")
async def results() -> list[dict[str, Any]]:
    """Return all image_assets rows ordered by created_at DESC.

    Returns:
        List of all asset records including all columns.
    """
    rows = await fetch_all_assets()
    # Serialize non-JSON-native types (datetime → str)
    serialised = []
    for row in rows:
        clean = {}
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                clean[k] = v.isoformat()
            else:
                clean[k] = v
        serialised.append(clean)
    return serialised


@app.get("/health")
async def health() -> dict[str, str]:
    """Check Redis and Postgres connectivity.

    Returns:
        JSON with keys: status, redis, db — each 'ok' or 'fail'.
    """
    # Redis check
    redis_status = "ok"
    try:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        r = redis_sync.from_url(redis_url, socket_connect_timeout=2)
        r.ping()
    except Exception as exc:
        logger.error("Redis health check failed: %s", exc)
        redis_status = "fail"

    db_status = "ok" if await check_db_health() else "fail"

    overall = "ok" if redis_status == "ok" and db_status == "ok" else "degraded"
    return {"status": overall, "redis": redis_status, "db": db_status}
