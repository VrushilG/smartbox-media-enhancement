"""File naming convention: PROD-{product_id}_v{version}_{YYYYMMDD}.jpg"""

from datetime import date


def build_output_filename(product_id: str, version: int, output_dir: str) -> str:
    """Return the full output file path for an enhanced image.

    Args:
        product_id: Unique product identifier (e.g. '001').
        version: Enhancement version number (e.g. 1).
        output_dir: Absolute path to the output directory.

    Returns:
        Full absolute path for the output file.
    """
    datestamp = date.today().strftime("%Y%m%d")
    filename = f"PROD-{product_id}_v{version}_{datestamp}.jpg"
    return f"{output_dir.rstrip('/')}/{filename}"
