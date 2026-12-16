"""Hand detection with MediaPipe's pretrained hand landmarker (Zhang et al., 2020).

Used only to decide whether a hand is over the board, so that a still frame with a hand resting
on a piece is not mistaken for a finished move. Model: weights/hand_landmarker.task
(downloaded by scripts.download_weights --hands, or on first use).
"""
from __future__ import annotations

import os
import urllib.request

os.environ.setdefault("GLOG_minloglevel", "2")       # MediaPipe/LiteRT start-up chatter
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
from pathlib import Path

import cv2
import numpy as np

MODEL = Path("weights/hand_landmarker.task")
URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/"
       "latest/hand_landmarker.task")


def ensure_model() -> Path:
    if not MODEL.exists():
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, MODEL)
    return MODEL


class HandDetector:
    def __init__(self, min_confidence: float = 0.3, max_side: int = 640):
        from mediapipe.tasks.python import BaseOptions, vision
        import mediapipe as mp

        self._mp = mp
        opts = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(ensure_model())),
            num_hands=2, min_hand_detection_confidence=min_confidence,
            min_hand_presence_confidence=min_confidence, running_mode=vision.RunningMode.IMAGE)
        self._det = vision.HandLandmarker.create_from_options(opts)
        self.max_side = max_side

    def landmarks(self, bgr: np.ndarray) -> list[np.ndarray]:
        """Hand landmarks in the given image's pixel coordinates, one (21, 2) array per hand."""
        h, w = bgr.shape[:2]
        s = min(1.0, self.max_side / max(h, w))
        small = cv2.resize(bgr, (round(w * s), round(h * s))) if s < 1 else bgr
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        res = self._det.detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
        return [np.array([[p.x * w, p.y * h] for p in hand], dtype=np.float32) for hand in res.hand_landmarks]

    def over_board(self, bgr: np.ndarray, polygon: np.ndarray) -> bool:
        return self.check(bgr, polygon)[1]

    def check(self, bgr: np.ndarray, polygon: np.ndarray) -> tuple[int, bool]:
        """(number of hands in view, whether any of them is over the board polygon)."""
        poly = polygon.reshape(-1, 1, 2).astype(np.float32)
        found = self.landmarks(bgr)
        over = any(cv2.pointPolygonTest(poly, (float(x), float(y)), False) >= 0
                   for hand in found for x, y in hand)
        return len(found), over
