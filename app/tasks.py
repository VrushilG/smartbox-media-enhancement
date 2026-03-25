"""Celery tasks: async image upscaling job."""

import asyncio
import logging
import os

from dotenv import load_dotenv

from app.celery_app import celery_app

load_dotenv()

logger = logging.getLogger(__name__)


async def _save_success(asset_id: int, output_path: str, w: int, h: int) -> None:
    """Update DB with success result then close the pool so the loop can end cleanly."""
    from app.db import close_pool, update_asset_enhanced
    try:
        await update_asset_enhanced(asset_id, output_path, w, h)
    finally:
        await close_pool()


async def _save_failure(asset_id: int, reason: str) -> None:
    """Update DB with failure reason then close the pool so the loop can end cleanly."""
    from app.db import close_pool, update_asset_failed
    try:
        await update_asset_failed(asset_id, reason)
    finally:
        await close_pool()


@celery_app.task(bind=True, name="app.tasks.upscale_image")
def upscale_image(self, asset_id: int, input_path: str, product_id: str, version: int) -> dict:
    """Celery task: upscale a single image and record the result in Postgres.

    Args:
        asset_id: Primary key of the image_assets row to update.
        input_path: Absolute path to the source image.
        product_id: Product identifier used to build the output filename.
        version: Version number for the output filename.

    Returns:
        Dict with keys: asset_id, output_path, enhanced_width, enhanced_height.
    """
    from app.naming import build_output_filename
    from app.upscaler import upscale

    output_dir = os.getenv("OUTPUT_DIR", "images/output")
    output_path = build_output_filename(product_id, version, output_dir)

    try:
        logger.info("Task started: asset_id=%d, input=%s", asset_id, input_path)
        enhanced_width, enhanced_height = upscale(input_path, output_path)

        asyncio.run(_save_success(asset_id, output_path, enhanced_width, enhanced_height))
        logger.info("Task completed: asset_id=%d → %s", asset_id, output_path)

        return {
            "asset_id": asset_id,
            "output_path": output_path,
            "enhanced_width": enhanced_width,
            "enhanced_height": enhanced_height,
        }

    except Exception as exc:
        logger.error("Task failed: asset_id=%d, error=%s", asset_id, exc)
        asyncio.run(_save_failure(asset_id, str(exc)))
        raise self.retry(exc=exc, max_retries=0)
