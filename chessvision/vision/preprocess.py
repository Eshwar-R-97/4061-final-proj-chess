"""Photo -> normalized 1×3×1024×1024 tensor, exactly as README 4.3 specifies.

Two input modes reproduce the two ways the authors' transform can behave. Their pipeline feeds a
float tensor in 0–255 to `ToPILImage()`, which multiplies by 255 again and casts to uint8:
  - "wrap":  the cast wraps modulo 256 (x86 behaviour), so each pixel x becomes (255·x) mod 256.
  - "plain": the cast is skipped, i.e. ordinary images, as if the bug were not there.
Which one matches the checkpoint is decided empirically on ChessReD images (docs/vision.md).
"""
from __future__ import annotations

import numpy as np
import torch
from PIL import Image, ImageOps

SIZE = 1024
MEAN = np.array([0.47225544, 0.51124555, 0.55296206], dtype=np.float32)
STD = np.array([0.27787283, 0.27054584, 0.27802786], dtype=np.float32)
MODES = ("wrap", "plain")


def load_upright(path: str) -> Image.Image:
    """Open, apply the phone's EXIF orientation, convert to RGB."""
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def centre_square(width: int, height: int) -> list[int]:
    side = min(width, height)
    left, top = (width - side) // 2, (height - side) // 2
    return [left, top, left + side, top + side]


def check_box(box, width: int, height: int) -> list[int]:
    left, top, right, bottom = (int(v) for v in box)
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f"crop box {box} outside the {width}×{height} image")
    return [left, top, right, bottom]


def to_uint8(image: Image.Image, crop_box=None) -> tuple[np.ndarray, list[int]]:
    """Steps 1–4: crop to a square, resize to 1024 bilinear, uint8 HxWx3. Returns the box used."""
    box = check_box(crop_box, *image.size) if crop_box is not None else centre_square(*image.size)
    small = image.crop(tuple(box)).resize((SIZE, SIZE), Image.BILINEAR)
    return np.asarray(small, dtype=np.uint8), box


def to_tensor(pixels: np.ndarray, mode: str) -> torch.Tensor:
    """Steps 5–6: optional wrap, scale to 0–1, normalize; -> 1×3×H×W float32."""
    if mode not in MODES:
        raise ValueError(f"input_mode must be one of {MODES}, not {mode!r}")
    x = pixels.astype(np.int64)
    if mode == "wrap":
        x = (255 * x) % 256
    x = (x.astype(np.float32) / 255.0 - MEAN) / STD
    return torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1)))[None]
