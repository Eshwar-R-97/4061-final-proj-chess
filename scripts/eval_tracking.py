"""Evaluate tracking on a recorded game against the true moves (data/game/moves.csv).

  python -m scripts.eval_tracking data/game/videos/overhead.mov [--with-model] [--tilt]
        [--out results/tracking/<video>] [--start-ply N] [--plies N] [--start SEC] [--end SEC]

A game recorded in two videos (restarted after ply 20): evaluate the first with --plies 20 and the
second with --start-ply 20, each with its own --out.

Variants, each run twice: *oracle* (after every accepted move the state is reset to the truth,
so each move is scored on its own) and *free* (the tracker's own state, as a user would see it):
  ours+hands   square evidence, quiet moments need no motion and no hand (MediaPipe)
  ours         square evidence, motion only
  ours, no filter   as ours+hands but without the automatic contrast filter (ablation)
  model        the authors' end-to-end model (Masouris & van Gemert 2024) as per-square evidence
               inside the same tracker  [--with-model; ~3 s per quiet moment]
and the authors' model alone, frame by frame, on the quiet frames [--with-model]; squares holding
a stand-in for one of our set's missing pieces are left out of its score.

Writes <out>/eval_moves.csv (one row per true ply and variant), <out>/eval_summary.csv and
<out>/eval_summary.md, and the per-variant track JSON files.
"""
import argparse
import csv
import sys
from pathlib import Path

import chess
import numpy as np

from chessvision.contract import placement_to_classes, square_index
from chessvision.engine.metrics import mcnemar_exact, wilson
from chessvision.tracker import Settings, track
from chessvision.tracker.testgame import add_start_args, stand_ins_after, start_from_args
from chessvision.tracker.geometry import load_corners
from chessvision.tracker.video import frames, scale_for

TRUTH = "data/game/moves.csv"


def truth_rows() -> list[dict]:
    return list(csv.DictReader(open(TRUTH)))


def move_type(flags: str) -> str:
    for t in ("promotion", "en passant", "castle", "capture"):
        if t in flags:
            return t
    return "quiet move"


def score_free(moves: list[str], truth: list[str]) -> dict:
    first = next((i for i, (a, b) in enumerate(zip(moves, truth)) if a != b), None)
    if first is None and len(moves) < len(truth):
        first = len(moves)
    return {"free_plies_before_first_error": len(truth) if first is None else first,
            "free_game_exact": moves == truth, "free_n_moves": len(moves)}


def run_variant(name: str, video: str, st: Settings, truth: list[str], out: Path, hands=None,
                start_fen: str = chess.STARTING_FEN) -> dict:
    o = track(video, st, truth=truth, hand_detector=hands, start_fen=start_fen)
    f = track(video, st, hand_detector=hands, start_fen=start_fen)
    (out / f"track_{name}_oracle.json").write_text(o.to_json())
    (out / f"track_{name}_free.json").write_text(f.to_json())
    by_ply = {}
    for m in o.moves:
        by_ply.setdefault(m.ply, m)
    return {"oracle": o, "free": f, "by_ply": by_ply, **score_free([m.uci for m in f.moves], truth)}


def model_alone(video: str, oracle_run, truth: list[str], st: Settings, start_ply: int = 0,
                start_fen: str = chess.STARTING_FEN) -> list[dict]:
    """Run the authors' model on each quiet frame where the tracker accepted a move, and
    compare its board with the true board at that moment."""
    from chessvision.tracker.track import ModelEvidence
    corners = load_corners(video) * scale_for(video, st.max_side)
    mev = ModelEvidence(corners)
    want = {m.frame: m.ply for m in oracle_run.moves}
    rows = []
    for fr in frames(video, st.sample_fps, st.max_side, st.start_sec):
        if st.end_sec and fr.t > st.end_sec:
            break
        if fr.index not in want:
            continue
        ply = max(p for f, p in want.items() if f == fr.index)
        b = chess.Board(start_fen)
        for u in truth[:ply - start_ply]:
            b.push_uci(u)
        pred = mev.probs(fr.image).argmax(1)
        true = np.array(placement_to_classes(b.board_fen()))
        # Squares holding a stand-in (our set's missing pieces) are not scored: no model could
        # recognise a bottle cap as a rook.
        real = np.ones(64, dtype=bool)
        for sq in stand_ins_after(ply):
            real[square_index(sq)] = False
        ok = (pred == true) & real
        rows.append({"ply": ply, "squares_scored": int(real.sum()), "squares_correct": int(ok.sum()),
                     "occupied_correct": int((ok & (true != 12)).sum()),
                     "occupied": int(((true != 12) & real).sum()),
                     "board_exact": bool(((pred == true) | ~real).all())})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--with-model", action="store_true")
    ap.add_argument("--tilt", action="store_true")
    ap.add_argument("--plies", type=int, default=0,
                    help="score only N plies from the start (the recording covers part of the game)")
    ap.add_argument("--out")
    add_start_args(ap, fen=False)
    args = ap.parse_args()
    out = Path(args.out or f"results/tracking/{Path(args.video).stem}")
    out.mkdir(parents=True, exist_ok=True)
    rows = truth_rows()[args.start_ply:]
    if args.plies:
        rows = rows[:args.plies]
    truth = [r["uci"] for r in rows]

    def base() -> Settings:
        st = Settings()
        if args.tilt:
            st.roi_shift, st.roi_inner = 0.15, 0.55
        start_from_args(args, st)
        return st

    start_fen = start_from_args(args, Settings())

    from chessvision.tracker.hands import HandDetector
    variants = {}
    st = base()
    variants["ours+hands"] = run_variant("ours+hands", args.video, st, truth, out, HandDetector(), start_fen)
    st = base(); st.use_hands = False
    variants["ours"] = run_variant("ours", args.video, st, truth, out, start_fen=start_fen)
    st = base(); st.enhance = "none"
    variants["ours, no filter"] = run_variant("ours-nofilter", args.video, st, truth, out, HandDetector(), start_fen)
    if args.with_model:
        st = base(); st.use_hands = True; st.evidence = "model"
        variants["model"] = run_variant("model", args.video, st, truth, out, HandDetector(), start_fen)

    with open(out / "eval_moves.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ply", "san", "type", "variant", "detected_uci", "correct", "t"])
        for r in rows:
            ply = int(r["ply"])
            for name, v in variants.items():
                m = v["by_ply"].get(ply)
                w.writerow([ply, r["san"], move_type(r["flags"]), name, m.uci if m else "",
                            bool(m and m.correct), m.t if m else ""])

    summary = []
    for name, v in variants.items():
        scored = {int(r["ply"]) for r in rows}
        correct = sum(1 for p, m in v["by_ply"].items() if m.correct and p in scored)
        by_type = {}
        for r in rows:
            t = move_type(r["flags"])
            m = v["by_ply"].get(int(r["ply"]))
            k, n = by_type.get(t, (0, 0))
            by_type[t] = (k + bool(m and m.correct), n + 1)
        lo, hi = wilson(correct, len(truth))
        summary.append({"variant": name, "plies": len(truth), "oracle_correct": correct,
                        "oracle_acc_95ci": f"{correct / len(truth):.1%} [{lo:.1%}, {hi:.1%}]",
                        "oracle_missed": sum(int(r["ply"]) not in v["by_ply"] for r in rows),
                        "free_plies_before_first_error": v["free_plies_before_first_error"],
                        "free_game_exact": v["free_game_exact"],
                        **{f"type_{t}": f"{k}/{n}" for t, (k, n) in sorted(by_type.items())}})
    if args.with_model:
        mrows = model_alone(args.video, variants["ours+hands"]["oracle"], truth, base(), args.start_ply, start_fen)
        n = len(mrows)
        summary.append({"variant": "model alone (per frame)", "plies": n,
                        "oracle_correct": sum(r["board_exact"] for r in mrows),
                        "square_acc": f"{sum(r['squares_correct'] for r in mrows) / sum(r['squares_scored'] for r in mrows):.1%}" if n else "",
                        "occupied_acc": f"{sum(r['occupied_correct'] for r in mrows) / max(1, sum(r['occupied'] for r in mrows)):.1%}" if n else ""})
    names = list(variants)
    tests = []
    for i, a in enumerate(names):
        for b_ in names[i + 1:]:
            ca = [bool((m := variants[a]["by_ply"].get(int(r["ply"]))) and m.correct) for r in rows]
            cb = [bool((m := variants[b_]["by_ply"].get(int(r["ply"]))) and m.correct) for r in rows]
            only_a = sum(x and not y for x, y in zip(ca, cb))
            only_b = sum(y and not x for x, y in zip(ca, cb))
            tests.append(f"- {a} vs {b_}: right only in {a} {only_a}, only in {b_} {only_b}, "
                         f"exact McNemar p = {mcnemar_exact(only_a, only_b):.3g}")
    keys = list(dict.fromkeys(k for s in summary for k in s))
    with open(out / "eval_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(summary)
    md = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    md += ["| " + " | ".join(str(s.get(k, "")) for k in keys) + " |" for s in summary]
    md += ["", "Paired comparisons on the same plies (oracle mode):", *tests]
    (out / "eval_summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    last = max((m.ply for m in variants["ours+hands"]["oracle"].moves), default=args.start_ply)
    if last < int(rows[-1]["ply"]):
        print(f"\nNOTE: the tracker read no moves after ply {last}, but the score runs to ply "
              f"{rows[-1]['ply']}. If the recording stops there, rerun with --plies {last - args.start_ply}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
