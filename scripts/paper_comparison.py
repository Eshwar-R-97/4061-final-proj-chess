"""Our results in the metrics of Masouris & van Gemert (VISAPP 2024), Table 3, plus finer breakdowns.

  python -m scripts.paper_comparison [--video data/capture/videos/successful.mp4] [--plies 70]
        [--skip-chessred] [--skip-model] [--skip-speed] [--out results/paper_comparison]

The paper's four board metrics (same definitions as Wölflein & Arandjelović 2021):
  mean incorrect squares per board; boards with no mistakes (%); boards with <= 1 mistake (%);
  per-square error rate (%).
Computed here for:
  A. the authors' model on 20 ChessReD test images (our reproduction)          -> chessred_images.csv
  B. the authors' model on our 25 held-out photo positions × 3 viewpoints      (from results/eval/per_photo.csv)
  C. the authors' model on the still frames of our game video, where the tracker accepted a move
  D. our tracker (free run, as a user sees it) on exactly the same frames      -> video_frames.csv
Squares holding a stand-in (our set's missing pieces) are not scored for the model (C): they are
left out of both the error count and the denominator; the tracker (D) is scored on all 64.
Finer results: model accuracy per piece type on video; by game phase (plies 1–29 / 30–N, after the
paper's early/mid split) and by number of pieces (photos); time from the end of a move to its
reading; processing speed; how often a hand was over the board while motion said "still".
Writes <out>/summary.md and the CSVs.
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

import chess
import cv2
import numpy as np

from chessvision.contract import CLASS_NAMES, EMPTY, placement_to_classes, square_index

PAPER = [  # Table 3 of the paper, verbatim (ChessReD test set, 2,129 images; ChessReD* = Chesscog detected the board)
    ("Paper: ResNeXt [1] on ChessReD (its own set)", 3.40, 15.26, 25.92, 5.31),
    ("Paper: Chesscog on ChessReD", 42.87, 2.30, 7.79, 73.64),
    ("Paper: Chesscog on ChessReD* (board found)", 12.96, 6.69, 22.67, 39.57),
    ("Paper: ResNeXt [1] on ChessReD*", 3.35, 15.30, 27.04, 5.24),
]
TRUTH = "data/game/moves.csv"


def metrics(wrong: list[int], scored: list[int]) -> dict:
    w, s = np.array(wrong, float), np.array(scored, float)
    return {"n": len(w), "mean_incorrect": w.mean(), "no_mistakes": 100 * (w == 0).mean(),
            "le1_mistake": 100 * (w <= 1).mean(), "per_square_error": 100 * w.sum() / s.sum()}


def wilson_pct(k: int, n: int) -> str:
    from chessvision.engine.metrics import wilson
    lo, hi = wilson(k, n)
    return f"{100 * lo:.0f}–{100 * hi:.0f}%"


def row(name: str, m: dict, ci: bool = True) -> str:
    k = round(m["no_mistakes"] * m["n"] / 100)
    c = f" ({wilson_pct(k, m['n'])})" if ci else ""
    return (f"| {name} | {m['n']} | {m['mean_incorrect']:.2f} | {m['no_mistakes']:.1f}%{c} | "
            f"{m['le1_mistake']:.1f}% | {m['per_square_error']:.2f}% |")


# ------------------------------------------------------------------ A. ChessReD sample
def chessred(out: Path) -> dict:
    from chessvision.vision.preprocess import load_upright, to_uint8
    from chessvision.vision.recognize import predict_probs
    rows = list(csv.DictReader(open("data/sample/labels.csv")))
    wrong, per = [], []
    for r in rows:
        px, _ = to_uint8(load_upright(r["image"]))
        pred = predict_probs(px, "wrap").argmax(1).tolist()
        truth = placement_to_classes(r["placement"])
        n = sum(a != b for a, b in zip(pred, truth))
        wrong.append(n)
        per.append({"image": Path(r["image"]).name, "incorrect_squares": n})
    with open(out / "chessred_images.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=per[0].keys()); w.writeheader(); w.writerows(per)
    return metrics(wrong, [64] * len(wrong))


# ------------------------------------------------------------------ B. our photos
def photos() -> tuple[dict, dict, list]:
    rows = list(csv.DictReader(open("results/eval/per_photo.csv")))
    by_angle = {}
    for a in ("overhead", "tilt", "low"):
        rs = [r for r in rows if r["angle"] == a]
        by_angle[a] = metrics([int(r["n_wrong_squares"]) for r in rs], [64] * len(rs))
    allm = metrics([int(r["n_wrong_squares"]) for r in rows], [64] * len(rows))
    # by number of pieces (a stand-in for game phase): thirds of the positions
    pieces = sorted({(r["position_id"], int(r["occupied_total"])) for r in rows}, key=lambda x: x[1])
    third = len(pieces) // 3
    groups = {"most pieces (opening-like)": pieces[2 * third:], "middle": pieces[third:2 * third],
              "fewest pieces (endgame-like)": pieces[:third]}
    phase = []
    for g, ids in groups.items():
        idset = {i for i, _ in ids}
        rs = [r for r in rows if r["position_id"] in idset]
        oc = sum(int(r["occupied_correct"]) for r in rs) / sum(int(r["occupied_total"]) for r in rs)
        phase.append((g, f"{min(p for _, p in ids)}–{max(p for _, p in ids)}", len(rs),
                      np.mean([int(r["n_wrong_squares"]) for r in rs]), 100 * oc))
    return by_angle, allm, phase


# ------------------------------------------------------------------ C + D. the video
def truth_board(ply: int) -> chess.Board:
    b = chess.Board()
    for r in list(csv.DictReader(open(TRUTH)))[:ply]:
        b.push_uci(r["uci"])
    return b


def video(path: str, max_ply: int, out: Path, use_model: bool) -> dict:
    from chessvision.tracker.testgame import stand_ins_after
    stem = Path(path).stem
    oracle = json.load(open(f"results/tracking/{stem}/track_ours+hands_oracle.json"))
    free = json.load(open(f"results/tracking/{stem}/track_ours+hands_free.json"))
    # one still frame per accepted event (moves read together share the frame); truth = after the event
    events = {}
    for m in oracle["moves"]:
        if m["ply"] <= max_ply:
            events[m["frame"]] = (m["t"], max(m["ply"], events.get(m["frame"], (0, 0))[1]))
    mev = None
    if use_model:
        from chessvision.tracker.geometry import load_corners
        from chessvision.tracker.track import ModelEvidence
        mev = ModelEvidence(load_corners(path))
    cap = cv2.VideoCapture(path)
    recs, secs = [], []
    for frame, (t, ply) in sorted(events.items()):
        truth = truth_board(ply)
        true_cls = np.array(placement_to_classes(truth.board_fen()))
        tb = chess.Board(free["start_fen"])
        for m in free["moves"]:
            if m["t"] <= t + 1e-6:
                tb.push_uci(m["uci"])
        trk = np.array(placement_to_classes(tb.board_fen()))
        rec = {"ply": ply, "t": round(t, 2), "tracker_incorrect": int((trk != true_cls).sum())}
        if mev is not None:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, img = cap.read()
            t0 = time.perf_counter()
            pred = mev.probs(img).argmax(1)
            secs.append(time.perf_counter() - t0)
            real = np.ones(64, bool)
            for sq in stand_ins_after(ply):
                real[square_index(sq)] = False
            rec.update(model_incorrect=int(((pred != true_cls) & real).sum()), model_scored=int(real.sum()),
                       model_pred="".join(f"{c:x}" if c < 12 else "." for c in pred),
                       truth="".join(f"{c:x}" if c < 12 else "." for c in true_cls),
                       scored="".join("1" if x else "0" for x in real))
        recs.append(rec)
    cap.release()
    with open(out / "video_frames.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=recs[0].keys()); w.writeheader(); w.writerows(recs)
    res = {"tracker": metrics([r["tracker_incorrect"] for r in recs], [64] * len(recs)), "frames": len(recs)}
    if mev is not None:
        res["model"] = metrics([r["model_incorrect"] for r in recs], [r["model_scored"] for r in recs])
        res["model_sec"] = float(np.mean(secs))
        res["model_by_phase"] = {
            name: metrics([r["model_incorrect"] for r in recs if lo <= r["ply"] <= hi],
                          [r["model_scored"] for r in recs if lo <= r["ply"] <= hi])
            for name, lo, hi in (("plies 1–29 (early)", 1, 29), (f"plies 30–{max_ply} (middle/late)", 30, max_ply))}
        # per piece type: recall (true class predicted) and the most common confusion
        per = {}
        for r in recs:
            for p, tr_, s in zip(r["model_pred"], r["truth"], r["scored"]):
                if s == "0":
                    continue
                tc = EMPTY if tr_ == "." else int(tr_, 16)
                pc = EMPTY if p == "." else int(p, 16)
                per.setdefault(tc, []).append(pc)
        res["model_per_class"] = []
        for c in sorted(per):
            v = np.array(per[c])
            colour_ok = (v == EMPTY) if c == EMPTY else ((v < 6) if c < 6 else ((v >= 6) & (v < 12)))
            other = v[v != c]
            top = CLASS_NAMES[np.bincount(other, minlength=13).argmax()] if len(other) else "-"
            res["model_per_class"].append((CLASS_NAMES[c], len(v), 100 * (v == c).mean(), 100 * colour_ok.mean(), top))
    return res


# ------------------------------------------------------------------ timing, hands
def latency_and_hands(stem: str, max_ply: int) -> dict:
    d = json.load(open(f"results/tracking/{stem}/viewer_track.json"))["track"]
    tl = np.array([[r[0], r[1], r[2], 1.0 if r[3] else 0.0, 1.0 if r[4] else 0.0] for r in d["timeline"]])
    thresh = d["settings"]["motion_thresh"]
    t, motion, hands, over = tl[:, 0], tl[:, 1], tl[:, 2], tl[:, 3]
    lat = []
    for te in sorted({m["t"] for m in d["moves"] if m["ply"] <= max_ply}):   # one per still moment
        busy = t[(t < te) & ((motion > thresh) | (over > 0))]
        if len(busy):
            lat.append(te - busy.max())
    lat = np.array(lat)
    checked = hands >= 0
    still_but_hand = (motion <= thresh) & (over > 0) & checked
    # runs of >= 0.5 s that motion alone would have called still while a hand was over the board
    runs, run = [], 0.0
    dt = np.median(np.diff(t))
    for x in still_but_hand:
        run = run + dt if x else (runs.append(run) if run else None) or 0.0
    long_runs = [r for r in runs if r >= d["settings"]["quiet_sec"]]
    return {"latency_median": float(np.median(lat)), "latency_p90": float(np.percentile(lat, 90)),
            "latency_max": float(lat.max()), "n_lat": len(lat),
            "hand_over_board_pct": 100 * over[checked].mean(), "hand_in_view_pct": 100 * (hands[checked] > 0).mean(),
            "still_but_hand_pct": 100 * still_but_hand[checked].mean(), "still_but_hand_runs": len(long_runs),
            "duration": float(t.max())}


def speed(path: str, seconds: float = 120.0) -> dict:
    from chessvision.tracker import Settings, track
    out = {}
    for name, st in (("tracker, motion only", Settings(use_hands=False, end_sec=seconds)),
                     ("tracker + hand check", Settings(use_hands=True, end_sec=seconds))):
        t0 = time.perf_counter()
        track(path, st)
        out[name] = seconds / (time.perf_counter() - t0)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", default="data/capture/videos/successful.mp4")
    ap.add_argument("--plies", type=int, default=70, help="plies played as scripted")
    ap.add_argument("--out", default="results/paper_comparison")
    ap.add_argument("--skip-chessred", action="store_true")
    ap.add_argument("--skip-model", action="store_true")
    ap.add_argument("--skip-speed", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    stem = Path(args.video).stem

    L = ["# Our results in the paper's metrics", "",
         "Metrics as in Masouris & van Gemert [1], Table 3 (from Wölflein & Arandjelović 2021). "
         "Generated by `python -m scripts.paper_comparison`; numbers marked *Paper* are quoted from [1].", "",
         "## Main table", "",
         "| Method, data | boards | mean incorrect squares / board | boards with no mistakes (95% CI) | boards with ≤ 1 mistake | per-square error |",
         "|---|---|---|---|---|---|"]
    for name, mi, nm, le1, pse in PAPER:
        n = 2129 if "ChessReD*" not in name else 732
        L.append(f"| *{name}* | {n} | {mi:.2f} | {nm:.2f}% | {le1:.2f}% | {pse:.2f}% |")
    if not args.skip_chessred:
        L.append(row("ResNeXt [1], our reproduction, 20 ChessReD test images", chessred(out)))
    by_angle, allp, phase = photos()
    for a, m in by_angle.items():
        L.append(row(f"ResNeXt [1] on our photos, {a}", m))
    L.append(row("ResNeXt [1] on our photos, all viewpoints", allp))
    v = video(args.video, args.plies, out, not args.skip_model)
    if "model" in v:
        L.append(row(f"ResNeXt [1] on our video, still frames (stand-ins not scored)", v["model"]))
    L.append(row(f"**Our tracker on the same video frames** (free run)", v["tracker"]))
    L += ["", f"Video: `{stem}`, the {v['frames']} still frames at which the tracker accepted a move "
          f"(plies 1–{args.plies}, played as scripted). The tracker is scored on all 64 squares; the model on "
          "the squares not holding a stand-in.", ""]

    L += ["## By viewpoint and number of pieces (photos)", "",
          "| pieces on the board | range | photos | mean incorrect squares | occupied squares right |", "|---|---|---|---|---|"]
    for g, rng, n, mi, oc in phase:
        L.append(f"| {g} | {rng} | {n} | {mi:.1f} | {oc:.1f}% |")
    L += ["", "The paper's analogue (Section 5.2): on 30 images its model had already recognised, with board "
          "markings removed, 100% / 60% / 40% for early / mid / end game. It reports no per-angle results.", ""]

    if "model" in v:
        L += ["## Video, by game phase (model)", "",
              "| phase | frames | mean incorrect squares | no mistakes | per-square error |", "|---|---|---|---|---|"]
        for name, m in v["model_by_phase"].items():
            L.append(f"| {name} | {m['n']} | {m['mean_incorrect']:.2f} | {m['no_mistakes']:.1f}% | {m['per_square_error']:.2f}% |")
        L += ["", "## Video, per piece type (model, scored squares on the still frames)", "",
              "| true class | squares | predicted exactly | right colour / empty | most common wrong answer |",
              "|---|---|---|---|---|"]
        for c, n, ex, col, top in v["model_per_class"]:
            L.append(f"| {c} | {n} | {ex:.1f}% | {col:.1f}% | {top} |")
        L.append("")

    lh = latency_and_hands(stem, args.plies)
    L += ["## Timing and hands (our tracker, video)", "",
          f"- Time from the end of a move (last frame with motion or a hand over the board) to the move "
          f"being read: median {lh['latency_median']:.2f} s, 90th percentile {lh['latency_p90']:.2f} s, "
          f"max {lh['latency_max']:.2f} s ({lh['n_lat']} still moments). The floor is the 0.5 s quiet window.",
          f"- Hands: a hand was in view in {lh['hand_in_view_pct']:.1f}% and over the board in "
          f"{lh['hand_over_board_pct']:.1f}% of sampled frames ({lh['duration'] / 60:.1f} min). "
          f"Frames where motion alone said 'still' while a hand was over the board: {lh['still_but_hand_pct']:.2f}%, "
          f"in {lh['still_but_hand_runs']} stretch(es) of at least 0.5 s (the only cases where the hand check "
          "can change a decision).", ""]
    if "model_sec" in v:
        L.append(f"- The authors' model: {v['model_sec']:.2f} s per frame on this laptop's CPU.")
    if not args.skip_speed:
        sp = speed(args.video)
        for name, x in sp.items():
            L.append(f"- {name}: {x:.1f}× real time on the first 2 minutes (8 frames/s sampled, CPU).")
    (out / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
