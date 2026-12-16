"""Frame source: a video file (OpenCV/FFmpeg; iPhone rotation metadata applied) sampled at a
target rate, or a folder of still images in name order."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np


@dataclass
class Frame:
    index: int          # frame number in the source
    t: float            # seconds from the start
    image: np.ndarray   # BGR


def video_info(path: str) -> dict:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video {path}")
    info = {"fps": cap.get(cv2.CAP_PROP_FPS) or 30.0, "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}
    cap.release()
    return info


def read_frame(path: str, index: int = 0) -> np.ndarray:
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise ValueError(f"cannot read frame {index} of {path}")
    return img


def frames(path: str, sample_fps: float = 8.0, max_side: int = 1280, start_sec: float = 0.0) -> Iterator[Frame]:
    """Yield frames at about `sample_fps`, downscaled so the longer side is <= max_side,
    starting `start_sec` seconds into the video (times stay relative to the video start)."""
    p = Path(path)
    if p.is_dir():
        for i, f in enumerate(sorted(x for x in p.iterdir() if x.suffix.lower() in (".jpg", ".png"))):
            if i / sample_fps < start_sec:
                continue
            yield Frame(i, i / sample_fps, _shrink(cv2.imread(str(f)), max_side))
        return
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(fps / sample_fps))
    i = 0
    if start_sec > 0:
        i = int(round(start_sec * fps / step)) * step
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    while True:
        if i % step == 0:
            ok, img = cap.read()
            if not ok:
                break
            yield Frame(i, i / fps, _shrink(img, max_side))
        elif not cap.grab():
            break
        i += 1
    cap.release()


def _shrink(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    s = max_side / max(h, w)
    return cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img


def scale_for(path: str, max_side: int = 1280) -> float:
    """Factor from full-resolution pixels (where corners are clicked) to the frames yielded."""
    p = Path(path)
    if p.is_dir():
        first = sorted(x for x in p.iterdir() if x.suffix.lower() in (".jpg", ".png"))[0]
        h, w = cv2.imread(str(first)).shape[:2]
    else:
        img = read_frame(path, 0)
        h, w = img.shape[:2]
    return min(1.0, max_side / max(h, w))
