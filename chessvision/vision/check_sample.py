"""Accuracy of the model on the ChessReD sample (data/sample/), per input mode (README 4.5 step 2).

  python -m chessvision.vision.check_sample [--modes wrap plain]

Prints per-image correct squares and, per mode: square accuracy, fully correct boards and mean
wrong squares. The right mode should come close to the paper (about 15% of boards fully correct,
about 3.4 wrong squares per board on the ChessReD test split).
"""
from __future__ import annotations

import argparse
import csv
import time

from chessvision.contract import placement_to_classes

from .preprocess import MODES, load_upright, to_uint8
from .recognize import predict_probs


def run(labels: str = "data/sample/labels.csv", modes=MODES) -> dict:
    rows = list(csv.DictReader(open(labels)))
    stats = {m: {"squares": 0, "full": 0, "seconds": 0.0} for m in modes}
    for row in rows:
        pixels, _ = to_uint8(load_upright(row["image"]))
        truth = placement_to_classes(row["placement"])
        line = [row["image"].split("/")[-1]]
        for m in modes:
            t0 = time.perf_counter()
            pred = predict_probs(pixels, m).argmax(dim=1).tolist()
            stats[m]["seconds"] += time.perf_counter() - t0
            ok = sum(a == b for a, b in zip(pred, truth))
            stats[m]["squares"] += ok
            stats[m]["full"] += ok == 64
            line.append(f"{m} {ok}/64")
        print("  ".join(line), flush=True)
    n = len(rows)
    for m, s in stats.items():
        s.update(n=n, square_acc=s["squares"] / (64 * n), mean_wrong=64 - s["squares"] / n,
                 sec_per_image=s["seconds"] / n)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", default="data/sample/labels.csv")
    ap.add_argument("--modes", nargs="+", default=list(MODES), choices=MODES)
    args = ap.parse_args()
    stats = run(args.labels, args.modes)
    print(f"\n{'mode':6} {'square acc':>10} {'fully correct':>14} {'mean wrong':>11} {'s/image':>8}")
    for m, s in stats.items():
        print(f"{m:6} {s['square_acc']:>10.1%} {s['full']:>8}/{s['n']:<5} {s['mean_wrong']:>11.2f} "
              f"{s['sec_per_image']:>8.2f}")


if __name__ == "__main__":
    main()
