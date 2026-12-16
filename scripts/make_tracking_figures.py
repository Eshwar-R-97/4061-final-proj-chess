"""Report figures for the video tracker.

  python -m scripts.make_tracking_figures VIDEO [--eval-dir results/tracking/<video>]
        [--plies 21 33 63] [--out results/tracking/<video>/figures]

  figT1_system.png      system diagram (external components marked)
  figT2_evidence.jpg    how moves are found: reference and current board, P(changed) per square,
                        chosen move vs runner-up, for a few plies (default: first castle,
                        en passant, promotion of the test game)
  figT3_comparison.png  per-move accuracy by variant and by move type (needs eval_summary.csv)
If the video is synthetic (name contains 'synth' or --synthetic), every figure says so.
"""
import argparse
import csv
import sys
from pathlib import Path

import chess
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

from chessvision.tracker import Settings, track
from chessvision.tracker.testgame import add_start_args, start_from_args

TRUTH = "data/game/moves.csv"
VARIANT_COLOURS = {"ours+hands": "#257de0", "ours": "#f47230", "ours, no filter": "#ee7fac",
                   "model": "#00b894", "model alone (per frame)": "#f2a600"}
VARIANT_LABELS = {"ours+hands": "tracker + hand check", "ours": "tracker, motion only",
                  "ours, no filter": "tracker, no contrast filter",
                  "model": "tracker with recent model's evidence", "model alone (per frame)": "recent model alone"}
TEXT, MUTED = "#191919", "#666666"


def stamp(fig, synthetic: bool) -> None:
    if synthetic:
        fig.text(0.5, 0.005, "SYNTHETIC VIDEO: code check, not evaluation", ha="center", va="bottom",
                 fontsize=9, color="#c0392b", weight="bold")


def fig_system(out: Path) -> None:
    """Main row left to right; the two side inputs/outputs sit below their stage."""
    fig, ax = plt.subplots(figsize=(13.5, 3.4))
    ax.set_xlim(0, 14.0)
    ax.set_ylim(0, 3.4)
    ax.axis("off")
    style = {"ours": ("#e8f1fc", "#257de0"), "ext": ("#f2f2f2", "#888888"), "data": ("#ffffff", "#bbbbbb")}
    W, H, Y = 1.75, 1.0, 1.85
    main = [("Fixed phone video\n30 fps", "data"),
            ("Quiet moment?\nmotion + MediaPipe\nhand check", "ext"),
            ("Homography\n4 clicked corners\n→ top-down 8×8", "ours"),
            ("Per-square evidence\nempty/white/black\n+ changed?", "ours"),
            ("Legal-move matching\nnone / move / pair\n+ consistency check", "ours"),
            ("Stockfish 19\nbest reply", "ext")]
    labels = ["frames", "still", "board", "squares", "move"]
    xs = [0.1 + i * 2.35 for i in range(len(main))]

    def box(x, y, text, kind):
        fc, ec = style[kind]
        ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.03,rounding_size=0.08",
                                    fc=fc, ec=ec, lw=1.5))
        ax.text(x + W / 2, y + H / 2, text, ha="center", va="center", fontsize=8.5, color=TEXT)

    for x, (text, kind) in zip(xs, main):
        box(x, Y, text, kind)
    for i, lab in enumerate(labels):
        x0, x1 = xs[i] + W + 0.04, xs[i + 1] - 0.04
        ax.annotate("", (x1, Y + H / 2), (x0, Y + H / 2), arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.3))
        ax.text((x0 + x1) / 2, Y + H / 2 + 0.08, lab, ha="center", va="bottom", fontsize=6.5, color=MUTED)
    # side boxes: prototypes feed evidence (from below); PGN comes out of matching (downwards)
    box(xs[3], 0.25, "Prototypes learned\nfrom start position,\nrefreshed each move", "ours")
    ax.annotate("", (xs[3] + W / 2, Y - 0.04), (xs[3] + W / 2, 0.25 + H + 0.04),
                arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.3))
    box(xs[4], 0.25, "Move list (PGN)\n+ demo video", "data")
    ax.annotate("", (xs[4] + W / 2, 0.25 + H + 0.04), (xs[4] + W / 2, Y - 0.04),
                arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.3))
    ax.text(0.1, 3.2, "Blue: built in this project.   Grey: external (MediaPipe hand landmarker, Stockfish). "
            "python-chess supplies legal moves; OpenCV the warp.", fontsize=8, color=MUTED)
    fig.savefig(out / "figT1_system.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def heat(ax, p: np.ndarray, squares: list[str], title: str) -> None:
    ax.imshow(p.reshape(8, 8), cmap="Blues", vmin=0, vmax=1)
    for i in range(64):
        if p[i] > 0.5:
            ax.text(i % 8, i // 8, f"{p[i]:.2f}", ha="center", va="center", fontsize=6, color="white")
    for sq in squares:
        s = chess.parse_square(sq)
        r, c = 7 - chess.square_rank(s), chess.square_file(s)
        ax.add_patch(plt.Rectangle((c - 0.5, r - 0.5), 1, 1, fill=False, ec="#f47230", lw=2))
    ax.set_xticks(range(8), list("abcdefgh"), fontsize=7)
    ax.set_yticks(range(8), [str(8 - i) for i in range(8)], fontsize=7)
    ax.set_title(title, fontsize=9)


def changed_squares(fen: str, moves: list[str]) -> list[str]:
    b = chess.Board(fen)
    before = {s: b.piece_at(s) for s in chess.SQUARES}
    for u in moves:
        b.push_uci(u)
    def kind(p):
        return None if p is None else p.color
    return [chess.square_name(s) for s in chess.SQUARES if kind(before[s]) != kind(b.piece_at(s))]


def fig_evidence(video: str, plies: list[int], out: Path, settings: Settings, synthetic: bool,
                 start_ply: int = 0, start_fen: str = chess.STARTING_FEN) -> None:
    truth = [r["uci"] for r in csv.DictReader(open(TRUTH))][start_ply:]
    res = track(video, settings, truth=truth, keep_evidence=True, start_fen=start_fen)
    rows = [e for e in res.evidence if any(e["ply"] <= p < e["ply"] + len(e["moves"]) for p in plies)]
    if not rows:
        print("no evidence for the requested plies", file=sys.stderr)
        return
    fig, axes = plt.subplots(len(rows), 3, figsize=(9, 3.1 * len(rows)))
    axes = np.atleast_2d(axes)
    for ax_row, e in zip(axes, rows):
        b = chess.Board(e["fen_before"])
        sans = []
        for u in e["moves"]:
            sans.append(b.san(chess.Move.from_uci(u)))
            b.push_uci(u)
        n = (e["ply"] + 1) // 2
        name = f"{n}{'.' if e['ply'] % 2 else '...'} {' '.join(sans)}"
        for ax, img, t in ((ax_row[0], e["reference"], "reference (last accepted board)"),
                           (ax_row[1], e["current"], f"current quiet frame, t = {e['t']:.1f} s")):
            ax.imshow(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            ax.set_title(t, fontsize=9)
            ax.axis("off")
        sq = changed_squares(e["fen_before"], e["moves"])
        heat(ax_row[2], e["p_change"], sq,
             f"P(changed), orange = chosen move\nrunner-up {' '.join(e['second']) or 'no move'}, "
             f"margin {e['margin']:.0f}")
        ax_row[0].text(-0.02, 0.5, name, transform=ax_row[0].transAxes, rotation=90, ha="right",
                       va="center", fontsize=12, weight="bold")
    fig.tight_layout()
    stamp(fig, synthetic)
    fig.savefig(out / "figT2_evidence.jpg", dpi=160, pil_kwargs={"quality": 88})
    plt.close(fig)


def restrict(rows: list[dict], moves_csv: Path, max_ply: int) -> list[dict]:
    """Recount the per-variant oracle results on plies 1..max_ply from eval_moves.csv (for a take
    whose last moves were played off-script)."""
    per = list(csv.DictReader(open(moves_csv)))
    types = sorted(k[5:] for k in rows[0] if k.startswith("type_"))
    out = []
    for r in rows:
        mine = [m for m in per if m["variant"] == r["variant"] and int(m["ply"]) <= max_ply]
        if not mine:                                   # "model alone": per frame, kept as is
            out.append(dict(r, oracle_correct="0" if r["oracle_correct"] == "0" else r["oracle_correct"]))
            continue
        r = dict(r, plies=str(len(mine)), oracle_correct=str(sum(m["correct"] == "True" for m in mine)))
        for t in types:
            tm = [m for m in mine if m["type"] == t]
            r[f"type_{t}"] = f"{sum(m['correct'] == 'True' for m in tm)}/{len(tm)}"
        out.append(r)
    return out


def fig_comparison(eval_dir: Path, out: Path, synthetic: bool, max_ply: int = 0) -> None:
    path = eval_dir / "eval_summary.csv"
    if not path.exists():
        print(f"{path} missing: run scripts.eval_tracking first", file=sys.stderr)
        return
    rows = list(csv.DictReader(open(path)))
    if max_ply:
        rows = restrict(rows, eval_dir / "eval_moves.csv", max_ply)
    tracked = [r for r in rows if r["variant"] in ("ours+hands", "ours", "ours, no filter", "model")]
    types = sorted(k[5:] for k in rows[0] if k.startswith("type_"))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1, 2.2]})
    names = [r["variant"] for r in rows]
    vals = []
    for r in rows:
        if r["variant"] == "model alone (per frame)":
            vals.append(100 * int(r["oracle_correct"]) / max(1, int(r["plies"])))
        else:
            vals.append(100 * int(r["oracle_correct"]) / int(r["plies"]))
    y = np.arange(len(rows))[::-1]
    a1.barh(y, vals, color=[VARIANT_COLOURS[n] for n in names], height=0.6)
    for yi, v, r in zip(y, vals, rows):
        txt = (f"{v:.0f}% boards exact" if r["variant"] == "model alone (per frame)"
               else f"{v:.0f}%  ({r['oracle_correct']}/{r['plies']})")
        a1.text(v + 1, yi, txt, va="center", fontsize=8, color=TEXT)
    a1.set_yticks(y, [VARIANT_LABELS[n] for n in names], fontsize=8)
    a1.set_xlim(0, 125)
    a1.set_xticks(range(0, 101, 25))
    a1.set_xlabel("moves read correctly (oracle), %", fontsize=8)
    a1.spines[["top", "right"]].set_visible(False)

    width = 0.8 / max(1, len(tracked))
    x = np.arange(len(types))
    for k, r in enumerate(tracked):
        fr = [tuple(map(int, r[f"type_{t}"].split("/"))) for t in types]
        v = [100 * a / b if b else 0 for a, b in fr]
        bars = a2.bar(x + (k - (len(tracked) - 1) / 2) * width, v, width * 0.92,
                      color=VARIANT_COLOURS[r["variant"]], label=VARIANT_LABELS[r["variant"]])
        for bx, (a, b) in zip(bars, fr):
            a2.text(bx.get_x() + bx.get_width() / 2, bx.get_height() + 2, f"{a}/{b}", ha="center",
                    va="bottom", rotation=90, fontsize=6.5, color=TEXT)
    a2.set_xticks(x, types, fontsize=8)
    a2.set_ylim(0, 128)
    a2.set_yticks(range(0, 101, 20))
    a2.set_ylabel("correct, %", fontsize=8)
    a2.legend(fontsize=7, frameon=False, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.12))
    a2.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    stamp(fig, synthetic)
    fig.savefig(out / "figT3_comparison.png", dpi=180)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--eval-dir")
    ap.add_argument("--plies", nargs="+", type=int, default=[21, 33, 63])
    ap.add_argument("--no-hands", action="store_true")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--max-ply", type=int, default=0,
                    help="score the comparison on plies 1..N only (last moves played off-script)")
    ap.add_argument("--only", choices=["system", "evidence", "comparison"])
    add_start_args(ap, fen=False)
    args = ap.parse_args()
    eval_dir = Path(args.eval_dir or f"results/tracking/{Path(args.video).stem}")
    out = Path(args.out or eval_dir / "figures")
    out.mkdir(parents=True, exist_ok=True)
    synthetic = args.synthetic or "synth" in Path(args.video).name
    if args.only in (None, "system"):
        fig_system(out)
    st = Settings(use_hands=not args.no_hands)
    start_fen = start_from_args(args, st)
    if args.only in (None, "evidence"):
        fig_evidence(args.video, args.plies, out, st, synthetic, args.start_ply, start_fen)
    if args.only in (None, "comparison"):
        fig_comparison(eval_dir, out, synthetic, args.max_ply)
    print(f"wrote figures to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
