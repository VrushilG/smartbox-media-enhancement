"""Real-ESRGAN upscaler wrapper.

Swappable interface: replace the body of upscale() with a Claid.ai API call
for production without changing any other file.
"""

import logging
import os

import torch
from PIL import Image
from py_real_esrgan.model import RealESRGAN

logger = logging.getLogger(__name__)

_model: RealESRGAN | None = None

WEIGHTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "weights"
)


def _get_model() -> RealESRGAN:
    """Lazy-load the Real-ESRGAN model (singleton per worker process).

    Returns:
        Initialised RealESRGAN model on the best available device.
    """
    global _model
    if _model is None:
        device = torch.device("cpu")
        logger.info("Loading Real-ESRGAN model on device: %s", device)
        _model = RealESRGAN(device, scale=4)
        _model.load_weights(os.path.join(WEIGHTS_DIR, "RealESRGAN_x4.pth"), download=True)
    return _model


def upscale(input_path: str, output_path: str) -> tuple[int, int]:
    """Upscale an image 4x and save the result as JPEG.

    This function is the single swap point for production: replace the
    model.predict() call with a Claid.ai API request and nothing else changes.

    Args:
        input_path: Absolute path to the source image.
        output_path: Absolute path where the enhanced image will be saved.

    Returns:
        Tuple of (width, height) of the enhanced output image.
    """
    model = _get_model()

    with Image.open(input_path).convert("RGB") as src:
        logger.info("Upscaling %s", input_path)
        enhanced: Image.Image = model.predict(src)

    enhanced.save(output_path, format="JPEG", quality=95)
    logger.info("Saved enhanced image to %s (%dx%d)", output_path, *enhanced.size)
    return enhanced.size  # (width, height)
