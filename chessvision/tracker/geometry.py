"""Board geometry: the four clicked corners -> homography -> top-down 8×8 grid.

Corners are the outer corners of the 64 playing squares (not the wooden frame), clicked in the
order a1, h1, h8, a8. In the warped image a8 is top-left, so square index i (contract order,
0 = a8 … 63 = h1) is row i // 8, column i % 8.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

CORNER_ORDER = ["a1", "h1", "h8", "a8"]
WARP = 512                  # warped board side in pixels (64 px per square)
SQ = WARP // 8


def corners_path(video: str) -> Path:
    return Path(video).with_suffix(".corners.json")


def save_corners(video: str, corners, frame_index: int) -> Path:
    p = corners_path(video)
    p.write_text(json.dumps({"order": CORNER_ORDER, "corners": [[float(x), float(y)] for x, y in corners],
                             "frame_index": frame_index}, indent=1))
    return p


def load_corners(video: str) -> np.ndarray:
    p = corners_path(video)
    if not p.exists():
        raise FileNotFoundError(f"{p} not found: run python -m scripts.calibrate_video {video}")
    return np.array(json.loads(p.read_text())["corners"], dtype=np.float32)


def homography(corners: np.ndarray, size: int = WARP) -> np.ndarray:
    dst = np.array([[0, size], [size, size], [size, 0], [0, 0]], dtype=np.float32)
    return cv2.getPerspectiveTransform(np.asarray(corners, dtype=np.float32), dst)


def warp(frame: np.ndarray, H: np.ndarray, size: int = WARP) -> np.ndarray:
    return cv2.warpPerspective(frame, H, (size, size), flags=cv2.INTER_AREA)


def square_rois(size: int = WARP, inner: float = 0.6, shift: float = 0.0) -> list[tuple[int, int, int, int]]:
    """(y0, y1, x0, x1) of the central `inner` part of each square, in contract order.

    `shift` moves the box up (towards rank 8) by that fraction of a square, for tilted views
    where a piece's body leans into the square behind it."""
    sq = size / 8
    m = (1 - inner) / 2
    out = []
    for i in range(64):
        r, c = divmod(i, 8)
        y0 = (r + m - shift) * sq
        x0 = (c + m) * sq
        out.append((int(round(y0)), int(round(y0 + inner * sq)), int(round(x0)), int(round(x0 + inner * sq))))
    return out


def board_polygon(corners: np.ndarray, grow: float = 0.0) -> np.ndarray:
    """Board outline in frame pixels, optionally grown about its centre (for 'hand over board')."""
    c = np.asarray(corners, dtype=np.float32)
    centre = c.mean(axis=0)
    return centre + (c - centre) * (1 + grow)


def is_light(i: int) -> bool:
    r, c = divmod(i, 8)
    return (r + c) % 2 == 0          # a8 (r=0, c=0) is a light square
