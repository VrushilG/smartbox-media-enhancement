"""Pillow-based image quality check: flags images below the pixel threshold."""

import logging
import os
from pathlib import Path

from PIL import Image

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".bmp"}


def get_image_dimensions(path: str) -> tuple[int, int]:
    """Return (width, height) of an image file without fully decoding it.

    Args:
        path: Absolute path to the image file.

    Returns:
        Tuple of (width, height) in pixels.
    """
    with Image.open(path) as img:
        return img.size  # (width, height)


def is_below_threshold(width: int, height: int, threshold: int) -> bool:
    """Return True if the image should be queued for upscaling.

    Args:
        width: Image width in pixels.
        height: Image height in pixels.
        threshold: Minimum acceptable dimension in pixels.

    Returns:
        True if width OR height is below the threshold.
    """
    return width < threshold or height < threshold


def scan_directory(input_dir: str, threshold: int) -> list[dict]:
    """Scan a directory and classify each image as 'queue' or 'skip'.

    Args:
        input_dir: Absolute path to the directory containing input images.
        threshold: Minimum pixel dimension; images below this are queued.

    Returns:
        List of dicts with keys: path, width, height, action ('queue'|'skip').
    """
    results: list[dict] = []
    input_path = Path(input_dir)

    if not input_path.exists():
        logger.warning("Input directory does not exist: %s", input_dir)
        return results

    for entry in input_path.iterdir():
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in SUPPORTED_EXTENSIONS:
            logger.debug("Skipping non-image file: %s", entry.name)
            continue

        try:
            width, height = get_image_dimensions(str(entry))
        except Exception as exc:
            logger.error("Could not read image %s: %s", entry.name, exc)
            continue

        action = "queue" if is_below_threshold(width, height, threshold) else "skip"
        logger.debug("Scanned %s (%dx%d) → %s", entry.name, width, height, action)
        results.append({"path": str(entry), "width": width, "height": height, "action": action})

    return results
