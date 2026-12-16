"""Per-square evidence from a warped board image: occupancy state and change.

Two questions per square, no piece recognition:
  * state: empty, white piece or black piece (3 classes), from a nearest-prototype classifier
    whose prototypes are learned from the *starting position* (where every square's state is
    known) and refreshed after every accepted move with the tracked state as labels;
  * change: how different the square looks from the last accepted board (reference).
"""
from __future__ import annotations

import cv2
import numpy as np

from .geometry import WARP, is_light, square_rois

EMPTY, WHITE, BLACK = 0, 1, 2
STATE_NAMES = ["empty", "white", "black"]
LIGHT = np.array([is_light(i) for i in range(64)])


def states_of(board) -> np.ndarray:
    """python-chess board -> 64 states in contract order (a8 first)."""
    import chess
    out = np.zeros(64, dtype=np.int64)
    for i in range(64):
        p = board.piece_at(chess.square(i % 8, 7 - i // 8))
        out[i] = EMPTY if p is None else (WHITE if p.color else BLACK)
    return out


ENHANCEMENTS = ("none", "clahe", "clahe_strong")


def enhance(warped_bgr: np.ndarray, kind: str) -> np.ndarray:
    """Contrast filter for the state features. CLAHE (contrast-limited adaptive histogram
    equalisation) on the lightness channel, one tile per square: stretches the small lightness
    differences between a light piece, its shading rim and a light square."""
    if kind == "none":
        return warped_bgr
    clip = {"clahe": 2.0, "clahe_strong": 4.0}[kind]
    lab = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


class SquareFeatures:
    """Descriptor per square: Lab mean (3), L std, mean gradient magnitude, dark-pixel fraction,
    bright-pixel fraction -> 7 numbers, computed after the `enhance` contrast filter. Plus the raw
    (unfiltered) Lab ROI for change detection: an adaptive filter would make a square's
    appearance depend on its neighbours, so changes are always measured on the raw image."""

    def __init__(self, inner: float = 0.6, shift: float = 0.0, enhance: str = "none"):
        self.rois = square_rois(WARP, inner, shift)
        self.enhance = enhance

    def __call__(self, warped_bgr: np.ndarray) -> tuple[np.ndarray, list[np.ndarray]]:
        raw = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        lab = raw if self.enhance == "none" else \
            cv2.cvtColor(enhance(warped_bgr, self.enhance), cv2.COLOR_BGR2LAB).astype(np.float32)
        L = lab[..., 0]
        gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
        grad = np.sqrt(gx * gx + gy * gy)
        feats, patches = [], []
        for (y0, y1, x0, x1) in self.rois:
            y0, x0 = max(y0, 0), max(x0, 0)
            p = lab[y0:y1, x0:x1]
            l = p[..., 0]
            feats.append([p[..., 0].mean(), p[..., 1].mean(), p[..., 2].mean(), l.std(),
                          grad[y0:y1, x0:x1].mean(), (l < 60).mean() * 100, (l > 200).mean() * 100])
            patches.append(raw[y0:y1, x0:x1])
        return np.array(feats, dtype=np.float32), patches


class StateModel:
    """Gaussian (diagonal) prototype per (state, square colour); 6 prototypes."""

    def __init__(self, var_floor: float = 4.0, momentum: float = 0.2):
        self.mu = np.zeros((3, 2, 7), dtype=np.float32)
        self.var = np.ones((3, 2, 7), dtype=np.float32)
        self.var_floor = var_floor
        self.momentum = momentum
        self.fitted = False
        self.seen = np.zeros((3, 2), dtype=bool)

    def fit(self, feats: np.ndarray, states: np.ndarray, blend: float = 1.0) -> None:
        for s in range(3):
            for c, light in enumerate((False, True)):
                m = (states == s) & (LIGHT == light)
                if m.sum() < 2:
                    continue
                self.seen[s, c] = True
                mu, var = feats[m].mean(0), feats[m].var(0) + self.var_floor
                if not self.fitted or blend >= 1.0:
                    self.mu[s, c], self.var[s, c] = mu, var
                else:
                    self.mu[s, c] = (1 - blend) * self.mu[s, c] + blend * mu
                    self.var[s, c] = (1 - blend) * self.var[s, c] + blend * var
        # A mid-game start can have < 2 examples of e.g. white pieces on dark squares: borrow
        # that prototype from the same state on the other square colour until one is seen.
        for s in range(3):
            for c in range(2):
                if not self.seen[s, c] and self.seen[s, 1 - c]:
                    self.mu[s, c], self.var[s, c] = self.mu[s, 1 - c], self.var[s, 1 - c] * 2
        self.fitted = True

    def update(self, feats: np.ndarray, states: np.ndarray) -> None:
        self.fit(feats, states, blend=self.momentum)

    def log_probs(self, feats: np.ndarray, temperature: float = 4.0) -> np.ndarray:
        """(64, 3) log P(state | features), softened by `temperature` (the 7 features are
        correlated, so raw Gaussian likelihoods are far too confident)."""
        c = LIGHT.astype(int)
        mu, var = self.mu[:, c], self.var[:, c]                          # (3, 64, 7)
        ll = -0.5 * (((feats[None] - mu) ** 2) / var + np.log(var)).sum(-1).T   # (64, 3)
        ll = ll / temperature
        ll -= ll.max(1, keepdims=True)
        return ll - np.log(np.exp(ll).sum(1, keepdims=True))


def change_scores(patches: list[np.ndarray], reference: list[np.ndarray], tau: float = 12.0) -> np.ndarray:
    """Per square, the percentage of pixels that changed noticeably since the reference board:
    per-pixel |ΔL| + |Δa| + |Δb|, minus the board-wide median change (exposure flicker moves
    every pixel a little), above `tau`. A fraction of pixels, not a mean difference, so a pale
    piece moving between light squares counts as much as a dark one: it is not how *different*
    the piece is from the square that matters, but how much of the square changed."""
    diffs = [np.abs(p - r).sum(-1) for p, r in zip(patches, reference)]
    base = float(np.median(np.concatenate([d.ravel() for d in diffs])))
    return np.array([((d - base) > tau).mean() * 100 for d in diffs], dtype=np.float32)


def change_probs(d: np.ndarray, floor: float = 20.0) -> np.ndarray:
    """Turn change percentages into P(changed) with a robust, per-frame threshold: most squares
    never change, so the median and MAD describe noise (lighting flicker, compression); a
    changed square must also differ by at least `floor` percentage points."""
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med))) + 1e-3
    thresh = max(med + 8 * mad, med + floor)
    width = max(2 * mad, floor / 4)
    return 1 / (1 + np.exp(-(d - thresh) / width))


def separability(feats: np.ndarray, states: np.ndarray, worst: int = 6) -> float:
    """How well the three states separate on a board whose states are known (the start
    position): leave-one-out, each square is classified by prototypes fitted on the other 63;
    margin = log P(true state) - log P(best other state). Returns the mean of the `worst`
    smallest margins (the squares closest to being confused, typically light pieces on light
    squares). Higher is better."""
    margins = []
    for i in range(64):
        held_out = states.copy()
        held_out[i] = -1                                        # matches no state: left out of the fit
        m = StateModel()
        m.fit(feats, held_out)
        lp = m.log_probs(feats[i:i + 1].repeat(64, 0))[i]      # log_probs expects 64 rows
        others = np.delete(lp, states[i])
        margins.append(lp[states[i]] - others.max())
    return float(np.mean(np.sort(margins)[:worst]))
