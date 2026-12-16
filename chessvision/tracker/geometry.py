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


def grid_score(gray: np.ndarray, corners: np.ndarray) -> float:
    """How well the 8×8 grid predicted by `corners` lies on the square edges of `gray`: the mean
    edge strength across the predicted grid lines, measured where the board is empty in a game's
    early moves (ranks 3–6, plus the rank lines bordering them)."""
    top = warp(gray, homography(corners), WARP).astype(np.float32)
    gx = np.abs(cv2.Sobel(top, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(top, cv2.CV_32F, 0, 1, ksize=3))
    s = WARP // 8
    v = [gx[2 * s:6 * s, k * s - 1:k * s + 2].mean() for k in range(1, 8)]
    h = [gy[k * s - 1:k * s + 2, 4:WARP - 4].mean() for k in range(2, 7)]
    return float(np.mean(v) + np.mean(h))


def refine_corners(image: np.ndarray, corners, radius: int = 16, steps=(8, 4, 2, 1)) -> np.ndarray:
    """Nudge roughly clicked corners onto the board's grid: coordinate ascent on `grid_score`,
    moving one corner coordinate at a time by shrinking steps, never more than `radius` px."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    start = np.array(corners, dtype=np.float32)
    best, best_s = start.copy(), grid_score(gray, start)
    for step in steps:
        improved = True
        while improved:
            improved = False
            for i in range(4):
                for j in range(2):
                    for d in (-step, step):
                        c = best.copy()
                        c[i, j] += d
                        if abs(c[i, j] - start[i, j]) > radius:
                            continue
                        sc = grid_score(gray, c)
                        if sc > best_s + 1e-6:
                            best, best_s, improved = c, sc, True
    return best
