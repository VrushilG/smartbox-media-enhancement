# Image Enhancement

## What Real-ESRGAN Does

Real-ESRGAN (Enhanced Super-Resolution Generative Adversarial Network) is a deep learning model for **blind image super-resolution**. Unlike bicubic upscaling (which simply stretches pixels), Real-ESRGAN uses a trained neural network to synthesise realistic high-frequency detail that was not present in the original image.

The result is a sharper, more detailed image — textures, edges, and fine patterns are reconstructed, not blurred.

## The Model

| Property | Value |
|---|---|
| Architecture | RRDBNet (Residual-in-Residual Dense Block Network) |
| Variant | RealESRGAN_x4plus |
| Weights file | `RealESRGAN_x4.pth` |
| Source | sberbank-ai / HuggingFace |
| Scale factor | 4x (output is 4× wider and 4× taller than input) |
| Input channels | 3 (RGB) |
| Output channels | 3 (RGB) |
| Feature channels | 64 |
| RRDB blocks | 23 |
| Parameters | ~16 million |

### What is RRDB?

The Residual-in-Residual Dense Block (RRDB) is the core building block. It combines:
- **Dense connections:** each layer receives features from all preceding layers in the block
- **Residual connections:** skip connections that allow gradients to flow without degradation
- **23 stacked blocks:** deep enough to learn complex texture patterns

This architecture was trained on a wide variety of degraded images (blur, noise, JPEG artefacts, downsampling) making it robust to real-world image quality issues — exactly what DAM product images exhibit.

## Quality Gate Logic

Before any enhancement happens, `scanner.py` applies a pixel dimension check:

```
Queue for upscaling if:  width < QUALITY_THRESHOLD  OR  height < QUALITY_THRESHOLD
Skip if:                 width >= QUALITY_THRESHOLD AND height >= QUALITY_THRESHOLD
```

`QUALITY_THRESHOLD` defaults to `1000` (configured in `.env`).

**This means:**
- A 800×1200 image is queued (width is below threshold)
- A 1200×800 image is queued (height is below threshold)
- A 500×500 image is queued (both below)
- A 1000×1000 image is skipped (both exactly at threshold — passes)
- A 1500×2000 image is skipped

The check uses actual pixel dimensions, not DPI or file size.

## Patch-Based Inference

Running the full image through the network at once would require enormous GPU/CPU memory. Instead, the model tiles the image into overlapping patches:

| Parameter | Value | Purpose |
|---|---|---|
| `patches_size` | 192px | Each patch fed to the network is 192×192 pixels |
| `padding` | 24px | Overlap between adjacent patches |
| `pad_size` | 15px | Padding added to the full image edges before tiling |

### Why overlapping patches?

Without overlap, the model would produce visible seam artefacts at patch boundaries (the network only sees local context, so edges can be inconsistent). The 24px padding ensures each patch has enough surrounding context, and the stitching step discards the overlap region to produce a seamless output.

### Inference pipeline

```
Input PIL Image (RGB)
       │
       ▼
np.array(image)                        ← convert to numpy uint8
       │
       ▼
pad_reflect(image, 15px)               ← reflect-pad the border
       │
       ▼
split_image_into_overlapping_patches() ← tile into 192px patches with 24px overlap
       │
       ▼
patches / 255 → FloatTensor            ← normalise to [0, 1], move to device
       │
       ▼
RRDBNet forward pass (batches of 4)    ← deep network inference
       │
       ▼
res.permute().clamp_(0,1).cpu()        ← move back to CPU, clamp to valid range
       │
       ▼
stich_together()                       ← reassemble patches, discard overlap
       │
       ▼
np.clip(0, 1) → * 255 → uint8         ← denormalise to pixel values
       │
       ▼
unpad_image()                          ← remove the original reflect-padding (scaled)
       │
       ▼
Image.fromarray()                      ← back to PIL Image
       │
       ▼
image.save(output_path, JPEG, q=95)    ← write to disk
```

## CPU vs GPU (Current Setup)

The model currently runs on **CPU only**. The system has an NVIDIA GeForce GTX 1650 (4GB VRAM), but GPU inference is intentionally disabled.

**Why:**
The GTX 1650 uses the Turing architecture running under Windows WDDM (display driver mode). When PyTorch runs the 23-block RRDBNet with `torch.cuda.amp.autocast()` (float16), WDDM's kernel timeout detection can silently corrupt tensor values mid-computation rather than raising an error. The corrupted float16 values produce NaN after the final operations, which then become 0 → entirely black image. CPU inference runs in float32 and produces correct output.

**Trade-off:** CPU inference is slower (~90 seconds per image) but correct. For the POC this is acceptable. Production deployment uses Claid.ai API (no local GPU needed).

## Output Format

- Format: JPEG
- Quality: 95 (high quality, minimal compression artefacts)
- Colour space: RGB
- Resolution: exactly 4× the input dimensions (e.g. 500×375 → 2000×1500)
