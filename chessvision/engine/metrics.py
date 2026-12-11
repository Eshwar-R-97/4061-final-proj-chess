"""Small statistics helpers for the evaluation."""
from __future__ import annotations

import math

from scipy.stats import binomtest

from chessvision.contract import EMPTY


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for k successes out of n, as proportions."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(b: int, c: int) -> float:
    """Exact (binomial) two-sided McNemar p-value from the discordant counts b and c."""
    if b + c == 0:
        return 1.0
    return float(binomtest(b, b + c, 0.5).pvalue)


def compare_squares(ref: list[int], pred: list[int]) -> dict:
    """Per-board square counts. Occupied/empty are defined by the reference board."""
    occ = [i for i in range(64) if ref[i] != EMPTY]
    emp = [i for i in range(64) if ref[i] == EMPTY]
    wrong = [i for i in range(64) if ref[i] != pred[i]]
    return {
        "n_wrong_squares": len(wrong),
        "wrong": wrong,
        "occupied_correct": sum(ref[i] == pred[i] for i in occ),
        "occupied_total": len(occ),
        "empty_correct": sum(pred[i] == EMPTY for i in emp),
        "empty_total": len(emp),
    }
