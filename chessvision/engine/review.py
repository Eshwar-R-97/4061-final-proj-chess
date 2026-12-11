"""Review aid: which squares was the recognizer least sure about?"""
from __future__ import annotations

from chessvision.contract import CLASS_NAMES, RecognitionResult, square_name


def least_confident(rec: RecognitionResult, k: int = 5) -> list[dict]:
    """The k squares whose top probability is lowest, with the top-2 alternatives."""
    rows = []
    for i, p in enumerate(rec.probs):
        order = sorted(range(len(p)), key=lambda c: -p[c])
        rows.append({"square": square_name(i), "confidence": p[order[0]],
                     "top": CLASS_NAMES[order[0]], "second": CLASS_NAMES[order[1]],
                     "second_prob": p[order[1]]})
    rows.sort(key=lambda r: r["confidence"])
    return rows[:k]


def describe(rows: list[dict]) -> list[str]:
    return [f"{r['square']}: {r['top']} {r['confidence']:.0%} (or {r['second']} {r['second_prob']:.0%})"
            for r in rows]
