"""Postgres connection pool and all SQL operations (asyncpg)."""

import logging
import os
from typing import Any

import asyncpg
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    """Return the shared connection pool, creating it on first call.

    Returns:
        Initialised asyncpg connection pool.
    """
    global _pool
    if _pool is None:
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL is not set in environment")
        _pool = await asyncpg.create_pool(database_url)
        logger.info("Database connection pool created")
    return _pool


async def close_pool() -> None:
    """Close the shared connection pool gracefully."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Database connection pool closed")


async def ensure_schema() -> None:
    """Create the image_assets table if it does not already exist."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""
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
            )
        """)
    logger.info("Schema verified / created")


async def insert_asset(
    product_id: str,
    original_path: str,
    original_width: int,
    original_height: int,
    file_size_kb: int,
) -> int:
    """Insert a new image asset record with status=pending and return its id.

    Args:
        product_id: Product identifier derived from the filename.
        original_path: Absolute path to the source image.
        original_width: Width of the original image in pixels.
        original_height: Height of the original image in pixels.
        file_size_kb: File size in kilobytes.

    Returns:
        The auto-generated primary key id of the new row.
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO image_assets
                (product_id, original_path, original_width, original_height, file_size_kb, status)
            VALUES ($1, $2, $3, $4, $5, 'pending')
            RETURNING id
            """,
            product_id,
            original_path,
            original_width,
            original_height,
            file_size_kb,
        )
    return row["id"]


async def update_asset_enhanced(
    asset_id: int,
    enhanced_path: str,
    enhanced_width: int,
    enhanced_height: int,
) -> None:
    """Mark an asset as processed with its enhanced image details.

    Args:
        asset_id: Primary key of the row to update.
        enhanced_path: Absolute path to the upscaled output file.
        enhanced_width: Width of the enhanced image in pixels.
        enhanced_height: Height of the enhanced image in pixels.
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE image_assets
            SET enhanced_path  = $1,
                enhanced_width  = $2,
                enhanced_height = $3,
                status          = 'done',
                processed_at    = NOW()
            WHERE id = $4
            """,
            enhanced_path,
            enhanced_width,
            enhanced_height,
            asset_id,
        )
    logger.debug("Asset %d updated as done", asset_id)


async def update_asset_failed(asset_id: int, reason: str) -> None:
    """Mark an asset as failed.

    Args:
        asset_id: Primary key of the row to update.
        reason: Short description of why processing failed (stored in tags).
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE image_assets
            SET status       = 'failed',
                processed_at = NOW(),
                tags         = tags || jsonb_build_object('error', $1::text)
            WHERE id = $2
            """,
            reason,
            asset_id,
        )
    logger.debug("Asset %d marked as failed: %s", asset_id, reason)


async def fetch_all_assets() -> list[dict[str, Any]]:
    """Return all image_assets rows ordered by created_at descending.

    Returns:
        List of dicts representing each row including all columns.
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM image_assets ORDER BY created_at DESC"
        )
    return [dict(row) for row in rows]


async def check_db_health() -> bool:
    """Verify the database connection is alive.

    Returns:
        True if a simple query succeeds, False otherwise.
    """
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return True
    except Exception as exc:
        logger.error("DB health check failed: %s", exc)
        return False
