"""Score recognition results against data/positions.csv (README 5.7).

Reads only data/positions.csv and results/recognition/{angle}/{position_id}.json, so it runs
on Agent 1's output files (or on fake ones from tests/engine/make_fake_results.py).

Writes results/eval/: per_photo.csv, summary.csv, mcnemar.csv, confusion.csv,
confusion_{angle}.csv, square_errors.csv, ref_moves.csv (cache of reference moves).

Missing or unreadable recognition files count as failures: every square wrong, invalid,
no move agreement. They are listed as warnings.

Usage: python -m scripts.evaluate [--recognition-dir results/recognition] [--split test]
                                  [--depth 18] [--out results/eval]
"""
from __future__ import annotations

import argparse
import csv
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

from chessvision.contract import (NUM_CLASSES, GameState, RecognitionResult, placement_to_classes,
                                  square_name)
from chessvision.engine import DEFAULT_DEPTH, analyze, get_engine
from chessvision.engine.metrics import compare_squares, mcnemar_exact, wilson

ANGLES = ["overhead", "tilt", "low"]
PER_PHOTO_FIELDS = ["angle", "position_id", "n_wrong_squares", "occupied_correct", "occupied_total",
                    "empty_correct", "empty_total", "all_64_correct", "pred_valid", "pred_problems",
                    "pred_move", "ref_move", "move_agrees"]


def load_positions(path: str, split: str | None) -> list[dict]:
    rows = list(csv.DictReader(open(path)))
    return [r for r in rows if split in (None, "all") or r["split"] == split]


class RefMoves:
    """Reference best moves, cached on disk keyed by (position_id, fen, depth, engine)."""

    def __init__(self, path: Path, depth: int):
        self.path, self.depth = path, depth
        self.engine_name = get_engine().name
        self.rows: dict[str, dict] = {}
        if path.exists():
            for r in csv.DictReader(open(path)):
                self.rows[r["position_id"]] = r

    def get(self, pos: dict) -> tuple[str, str]:
        state = GameState(pos["turn"], pos["castling"], pos["ep"])
        fen = f"{pos['placement']} {state.turn} {state.castling} {state.ep} 0 1"
        r = self.rows.get(pos["position_id"])
        if r and r["fen"] == fen and int(r["depth"]) == self.depth and r["engine"] == self.engine_name:
            return r["best_move_uci"], r["problems"]
        res = analyze(pos["placement"], state, depth=self.depth)
        self.rows[pos["position_id"]] = {
            "position_id": pos["position_id"], "fen": fen, "depth": self.depth, "engine": self.engine_name,
            "best_move_uci": res.best_move_uci or "", "problems": "; ".join(res.problems)}
        return res.best_move_uci or "", "; ".join(res.problems)

    def save(self) -> None:
        with open(self.path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["position_id", "fen", "depth", "engine", "best_move_uci", "problems"])
            w.writeheader()
            w.writerows(sorted(self.rows.values(), key=lambda r: r["position_id"]))


def evaluate(positions: list[dict], rec_dir: Path, out: Path, depth: int,
             angles: list[str] = ANGLES) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "SIMULATED"
    if (rec_dir / "SIMULATED").exists():
        marker.write_text((rec_dir / "SIMULATED").read_text())
    elif marker.exists():
        marker.unlink()
    refs = RefMoves(out / "ref_moves.csv", depth)
    per_photo: list[dict] = []
    confusion = {a: np.zeros((NUM_CLASSES, NUM_CLASSES), dtype=int) for a in angles}
    square_wrong = {a: np.zeros(64, dtype=int) for a in angles}
    warnings: list[str] = []

    for pos in positions:
        ref_cls = placement_to_classes(pos["placement"])
        ref_move, ref_problems = refs.get(pos)
        if ref_problems:
            warnings.append(f"reference {pos['position_id']} is itself invalid: {ref_problems}")
        state = GameState(pos["turn"], pos["castling"], pos["ep"])
        for angle in angles:
            path = rec_dir / angle / f"{pos['position_id']}.json"
            try:
                rec = RecognitionResult.from_json(path.read_text())
            except (OSError, ValueError, TypeError) as e:
                warnings.append(f"{angle}/{pos['position_id']}: {type(e).__name__}: {e}")
                cmp = compare_squares(ref_cls, [-1] * 64)
                cmp["empty_correct"] = 0
                square_wrong[angle] += 1
                per_photo.append({
                    "angle": angle, "position_id": pos["position_id"], **{k: cmp[k] for k in PER_PHOTO_FIELDS[2:7]},
                    "all_64_correct": False, "pred_valid": False,
                    "pred_problems": "missing recognition result", "pred_move": "",
                    "ref_move": ref_move, "move_agrees": False})
                continue

            pred_cls = placement_to_classes(rec.placement)
            cmp = compare_squares(ref_cls, pred_cls)
            for t, p in zip(ref_cls, pred_cls):
                confusion[angle][t, p] += 1
            square_wrong[angle][cmp["wrong"]] += 1
            res = analyze(rec.placement, state, depth=depth)
            pred_move = res.best_move_uci or ""
            per_photo.append({
                "angle": angle, "position_id": pos["position_id"], **{k: cmp[k] for k in PER_PHOTO_FIELDS[2:7]},
                "all_64_correct": cmp["n_wrong_squares"] == 0, "pred_valid": res.valid,
                "pred_problems": "; ".join(res.problems), "pred_move": pred_move, "ref_move": ref_move,
                "move_agrees": bool(res.valid and pred_move and pred_move == ref_move)})
    refs.save()

    # ---- per_photo.csv
    with open(out / "per_photo.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PER_PHOTO_FIELDS)
        w.writeheader()
        w.writerows(per_photo)

    # ---- summary.csv
    summary = []
    for angle in angles:
        rows = [r for r in per_photo if r["angle"] == angle]
        n = len(rows)
        k_all = sum(r["all_64_correct"] for r in rows)
        k_mv = sum(r["move_agrees"] for r in rows)
        occ_t = sum(r["occupied_total"] for r in rows)
        emp_t = sum(r["empty_total"] for r in rows)
        lo, hi = wilson(k_all, n)
        mlo, mhi = wilson(k_mv, n)
        summary.append({
            "angle": angle, "n_positions": n, "all_correct": k_all,
            "all_correct_ci_low": round(lo * n, 2), "all_correct_ci_high": round(hi * n, 2),
            "occupied_acc": round(sum(r["occupied_correct"] for r in rows) / occ_t, 4) if occ_t else 0,
            "empty_acc": round(sum(r["empty_correct"] for r in rows) / emp_t, 4) if emp_t else 0,
            "n_invalid": sum(not r["pred_valid"] for r in rows), "move_agree": k_mv,
            "move_agree_ci_low": round(mlo * n, 2), "move_agree_ci_high": round(mhi * n, 2)})
    with open(out / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)

    # ---- mcnemar.csv (paired over positions)
    by = {(r["angle"], r["position_id"]): r for r in per_photo}
    ids = [p["position_id"] for p in positions]
    mc = []
    for a, b in combinations(angles, 2):
        for metric in ("all_64_correct", "move_agrees"):
            n_b = sum(by[(a, i)][metric] and not by[(b, i)][metric] for i in ids)
            n_c = sum(by[(b, i)][metric] and not by[(a, i)][metric] for i in ids)
            mc.append({"angle_a": a, "angle_b": b, "metric": metric, "b": n_b, "c": n_c,
                       "p_value": round(mcnemar_exact(n_b, n_c), 4)})
    with open(out / "mcnemar.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["angle_a", "angle_b", "metric", "b", "c", "p_value"])
        w.writeheader()
        w.writerows(mc)

    # ---- confusion matrices and square errors
    def write_matrix(path: Path, m: np.ndarray) -> None:
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["true\\pred"] + list(range(NUM_CLASSES)))
            for i in range(NUM_CLASSES):
                w.writerow([i] + m[i].tolist())

    write_matrix(out / "confusion.csv", sum(confusion.values()))
    for a in angles:
        write_matrix(out / f"confusion_{a}.csv", confusion[a])
    with open(out / "square_errors.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["angle", "square_index", "square_name", "n_wrong", "n_photos"])
        for a in angles:
            n_photos = sum(r["angle"] == a for r in per_photo)
            for i in range(64):
                w.writerow([a, i, square_name(i), int(square_wrong[a][i]), n_photos])

    return {"per_photo": per_photo, "summary": summary, "mcnemar": mc, "warnings": warnings}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--positions", default="data/positions.csv")
    ap.add_argument("--recognition-dir", type=Path, default=Path("results/recognition"))
    ap.add_argument("--split", default="test", help="test, dev or all")
    ap.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    ap.add_argument("--out", type=Path, default=Path("results/eval"))
    args = ap.parse_args()

    positions = load_positions(args.positions, args.split)
    if not positions:
        raise SystemExit(f"no positions with split={args.split!r} in {args.positions}")
    res = evaluate(positions, args.recognition_dir, args.out, args.depth)
    for w in res["warnings"]:
        print("warning:", w, file=sys.stderr)
    print(f"{'angle':9} {'all 64':>8} {'occupied':>9} {'empty':>7} {'invalid':>8} {'move':>6}")
    for s in res["summary"]:
        n = s["n_positions"]
        print(f"{s['angle']:9} {s['all_correct']:>4}/{n:<3} {s['occupied_acc']:>9.1%} {s['empty_acc']:>7.1%} "
              f"{s['n_invalid']:>8} {s['move_agree']:>3}/{n}")
    print(f"wrote {args.out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
