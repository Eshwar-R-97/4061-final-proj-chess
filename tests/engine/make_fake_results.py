"""Write synthetic RecognitionResult files so evaluation and figures can be built before real
recognition output exists.

Each reference placement gets k squares corrupted (k drawn per angle; low angles are worse)
with plausible confusions: same-colour piece swaps (bishop/pawn, queen/king, knight/bishop),
colour flips, pieces read as empty, and empty squares read as pawns. Errors are biased toward
the far ranks for tilted views. The output directory gets a SIMULATED marker, which
scripts.evaluate carries into results/eval/ and scripts.make_figures stamps onto every figure.

Usage: python -m tests.engine.make_fake_results [--out results/fake/recognition] [--seed 0]
then:  python -m scripts.evaluate --recognition-dir results/fake/recognition --out results/fake/eval
       python -m scripts.make_figures --eval-dir results/fake/eval --recognition-dir results/fake/recognition \
                                      --out results/fake/figures
"""
import argparse
import csv
import random
from pathlib import Path

from chessvision.contract import EMPTY, NUM_CLASSES, RecognitionResult, classes_to_placement, placement_to_classes

ANGLES = ["overhead", "tilt", "low"]
# P(k wrong squares) for k = 0, 1, 2, 3, 4
K_DIST = {"overhead": [0.55, 0.25, 0.12, 0.05, 0.03],
          "tilt": [0.35, 0.30, 0.18, 0.10, 0.07],
          "low": [0.12, 0.25, 0.25, 0.20, 0.18]}
SWAPS = {0: [3, 6], 3: [0, 2], 2: [3], 4: [5, 3], 5: [4], 1: [4, 7],
         6: [9, 0], 9: [6, 8], 8: [9], 10: [11, 9], 11: [10], 7: [10, 1]}


def corrupt(c: int, rng: random.Random) -> int:
    if c == EMPTY:
        return rng.choice([0, 6])
    r = rng.random()
    if r < 0.6:
        return rng.choice(SWAPS[c])
    if r < 0.8:
        return EMPTY
    return c + 6 if c < 6 else c - 6        # colour flip


def make(placement: str, angle: str, rng: random.Random) -> tuple[str, list[list[float]]]:
    ref = placement_to_classes(placement)
    k = rng.choices(range(5), weights=K_DIST[angle])[0]
    # far ranks (small index) are likelier to be wrong when the camera is tilted
    bias = {"overhead": 0.0, "tilt": 1.0, "low": 2.5}[angle]
    weights = [1 + bias * (7 - i // 8) / 7 + (2 if ref[i] != EMPTY else 0) for i in range(64)]
    wrong: set[int] = set()
    while len(wrong) < k:
        wrong.add(rng.choices(range(64), weights=weights)[0])
    pred = ref[:]
    probs = []
    for i in range(64):
        if i in wrong:
            pred[i] = corrupt(ref[i], rng)
        top = rng.uniform(0.4, 0.75) if i in wrong else rng.uniform(0.85, 0.999)
        row = [(1 - top) / (NUM_CLASSES - 1)] * NUM_CLASSES
        row[pred[i]] = top
        if i in wrong:                     # the true class is usually the runner-up
            row[ref[i]] += (1 - top) * 0.5
            row = [p / sum(row) for p in row]
        probs.append(row)
    return classes_to_placement(pred), probs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--positions", default="data/positions.csv")
    ap.add_argument("--out", type=Path, default=Path("results/fake/recognition"))
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = list(csv.DictReader(open(args.positions)))
    for angle in ANGLES:
        (args.out / angle).mkdir(parents=True, exist_ok=True)
        for r in rows:
            placement, probs = make(r["placement"], angle, rng)
            rec = RecognitionResult(image=f"data/photos/{angle}/{r['position_id']}.jpg", placement=placement,
                                    probs=probs, crop_box=None, input_mode="wrap", checkpoint="SIMULATED")
            (args.out / angle / f"{r['position_id']}.json").write_text(rec.to_json())
    (args.out / "SIMULATED").write_text("synthetic recognition results from tests/engine/make_fake_results.py\n")
    print(f"wrote {len(rows) * len(ANGLES)} simulated results to {args.out}/")


if __name__ == "__main__":
    main()
