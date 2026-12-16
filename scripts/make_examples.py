"""Best examples from our real recordings, for the report and poster.

  python -m scripts.make_examples [--out results/examples] [--no-model]

Each example: the real board just before a move, just after it (the move's squares outlined), and
the board as the tracker read it. Frames come from the board-view copies
(scripts.make_board_videos), so photo and drawing have the same orientation (White at the bottom).
Tracked moves come from results/tracking/<video>/viewer_track.json (python -m scripts.viewer).

  ex1_castle.jpg        11. O-O (four squares change)                    successful
  ex2_en_passant.jpg    17. exf6 e.p. (a pawn vanishes off the destination) successful
  ex3_promotion.jpg     32. e8=Q+ (stand-in queen)                       successful
  ex4_error_caught.jpg  15...Ncxe5 played instead of the scripted Ndxe5  long_error_1
  ex5_filter.jpg        23...Kh8: right with the contrast filter, wrong without   successful
  ex6_model.jpg         the recent model's board for the same real frame vs the truth   successful
  fig_examples.jpg      ex1-ex4 in one figure (report Figure 4)
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import chess
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle, FancyArrowPatch

from scripts.make_board_videos import display_path

VIDEOS = Path("data/capture/videos")
TRACK = Path("results/tracking")
SIZE, MARGIN = 720, 0.07                       # must match make_board_videos defaults
LIGHT, DARK = "#efd9b5", "#b58863"
GLYPH = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
         "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}
OK, BAD, MARK = "#1a9850", "#d73027", "#f2a600"


def script_moves() -> list[dict]:
    return list(csv.DictReader(open("data/game/moves.csv")))


def tracked(stem: str) -> dict:
    return json.load(open(TRACK / stem / "viewer_track.json"))["track"]


def frame_at(stem: str, t: float) -> np.ndarray:
    cap = cv2.VideoCapture(str(display_path(VIDEOS / f"{stem}.mp4")))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"cannot read {stem} at {t:.1f} s: run python -m scripts.make_board_videos")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def touched(board: chess.Board, move: chess.Move) -> list[int]:
    sq = [move.from_square, move.to_square]
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        kingside = chess.square_file(move.to_square) > chess.square_file(move.from_square)
        sq += [chess.square(7 if kingside else 0, rank), chess.square(5 if kingside else 3, rank)]
    if board.is_en_passant(move):
        sq.append(chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square)))
    return sq


def outline_photo(ax, squares, colour=MARK):
    s = SIZE * (1 - 2 * MARGIN) / 8
    for q in squares:
        x = SIZE * MARGIN + chess.square_file(q) * s
        y = SIZE * MARGIN + (7 - chess.square_rank(q)) * s
        ax.add_patch(Rectangle((x, y), s, s, fill=False, ec=colour, lw=2.2))


def draw_board(ax, board: chess.Board, squares=(), arrow=None, title="", colour=MARK, wrong=()):
    for f in range(8):
        for r in range(8):
            ax.add_patch(Rectangle((f, r), 1, 1, color=LIGHT if (f + r) % 2 else DARK, lw=0))
    for q in wrong:
        ax.add_patch(Rectangle((chess.square_file(q), chess.square_rank(q)), 1, 1, fc=BAD, alpha=0.45, lw=0))
    for q in squares:
        ax.add_patch(Rectangle((chess.square_file(q) + .04, chess.square_rank(q) + .04), .92, .92,
                               fill=False, ec=colour, lw=2.2))
    for q, p in board.piece_map().items():
        ax.text(chess.square_file(q) + .5, chess.square_rank(q) + .45, GLYPH[p.symbol()], ha="center",
                va="center", fontsize=19, family="DejaVu Sans",
                color="#ffffff" if p.color else "#111111",
                path_effects=[matplotlib.patheffects.withStroke(linewidth=1.6, foreground="#111111" if p.color else "#ffffff")])
    for a, b in ([arrow] if arrow and isinstance(arrow[0], int) else (arrow or [])):
        ax.add_patch(FancyArrowPatch((chess.square_file(a) + .5, chess.square_rank(a) + .5),
                                     (chess.square_file(b) + .5, chess.square_rank(b) + .5),
                                     arrowstyle="-|>", mutation_scale=16, color=colour, lw=2.5, alpha=.85))
    for i in range(8):
        ax.text(i + .5, -.28, "abcdefgh"[i], ha="center", va="center", fontsize=7, color="#555")
        ax.text(-.25, i + .5, str(i + 1), ha="center", va="center", fontsize=7, color="#555")
    ax.set_xlim(-.45, 8); ax.set_ylim(-.5, 8); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(title, fontsize=9)


def board_after(fen: str, ucis: list[str]) -> chess.Board:
    b = chess.Board(fen)
    for u in ucis:
        b.push_uci(u)
    return b


def example_row(axes, stem: str, ply: int, label: str):
    """Three panels for the move at `ply` (1-based) as the tracker read it in `stem`."""
    tr = tracked(stem)
    moves = tr["moves"]
    k = next(i for i, m in enumerate(moves) if m["ply"] == ply)
    event = [x for x in moves if abs(x["t"] - moves[k]["t"]) < 1e-6]   # moves read at one still moment
    k = moves.index(event[0])
    board = board_after(tr["start_fen"], [x["uci"] for x in moves[:k]])
    script = script_moves()
    sq, arrows, names, as_scripted = [], [], [], True
    for x in event:
        mv = chess.Move.from_uci(x["uci"])
        sq += touched(board, mv)
        arrows.append((mv.from_square, mv.to_square))
        num = f"{(x['ply'] + 1) // 2}." + ("" if x["ply"] % 2 else "..")
        ok = script[x["ply"] - 1]["uci"] == x["uci"]
        names.append(f"{num} {x['san']}" + ("" if ok else f" (script: {script[x['ply'] - 1]['san']})"))
        as_scripted &= ok
        board.push(mv)
    t = event[0]["t"]
    t_before = time_before(tr, t)
    colour = OK if as_scripted else BAD
    axes[0].imshow(frame_at(stem, t_before)); axes[0].axis("off")
    axes[0].set_title(f"{label}: before ({_mmss(t_before)})", fontsize=9, loc="left")
    axes[1].imshow(frame_at(stem, t)); axes[1].axis("off")
    outline_photo(axes[1], set(sq), MARK if as_scripted else BAD)
    axes[1].set_title(f"after ({_mmss(t)}), changed squares outlined", fontsize=9, loc="left")
    title = "tracker read " + "  ".join(names) + ("  (as scripted)" if as_scripted else "")
    if len(event) > 1:
        title += "\ntwo moves read at one still moment"
    draw_board(axes[2], board, set(sq), arrows, title, colour)
    return as_scripted


def time_before(tr: dict, t: float) -> float:
    """Just after the last still moment strictly before t (moves read together share a time)."""
    earlier = [m["t"] for m in tr["moves"] if m["t"] < t - 0.2]
    return (max(earlier) if earlier else tr["start_t"]) + 0.3


def _mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


EXAMPLES = [("ex1_castle", "successful", 21, "11. O-O: castling changes four squares"),
            ("ex2_en_passant", "successful", 33, "17. exf6 e.p.: the captured pawn vanishes from f5"),
            ("ex3_promotion", "successful", 63, "32. e8=Q+ Bxe8: promotion (a light stand-in plays the queen), recaptured at once"),
            ("ex4_error_caught", "long_error_1", 30, "deliberate mistake: wrong knight captures on e5")]


def single(name, stem, ply, label, out):
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9), gridspec_kw={"width_ratios": [1, 1, 1]})
    example_row(axes, stem, ply, stem)
    fig.suptitle(label, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / f"{name}.jpg", dpi=110, pil_kwargs={"quality": 88})
    plt.close(fig)


def combined(out):
    fig, axes = plt.subplots(4, 3, figsize=(10, 14))
    for row, (name, stem, ply, label) in zip(axes, EXAMPLES):
        example_row(row, stem, ply, label.split(":")[0])
    fig.tight_layout()
    fig.savefig(out / "fig_examples.jpg", dpi=100, pil_kwargs={"quality": 88})
    plt.close(fig)


def filter_example(out):
    """23...Kh8 (ply 46): what the tracker read with and without the contrast filter (oracle runs)."""
    ply = 46
    reads = {}
    for v, f in [("with filter", "track_ours+hands_oracle.json"), ("without filter", "track_ours-nofilter_oracle.json")]:
        d = json.load(open(TRACK / "successful" / f))
        reads[v] = next(m for m in d["moves"] if m["ply"] == ply)
    truth = script_moves()
    before = board_after(chess.STARTING_FEN, [r["uci"] for r in truth[:ply - 1]])
    tr = tracked("successful")
    t = next(m["t"] for m in tr["moves"] if m["ply"] == ply)
    t0 = time_before(tr, t)
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.9))
    axes[0].imshow(frame_at("successful", t0)); axes[0].set_title(f"before ({_mmss(t0)})", fontsize=9, loc="left")
    axes[1].imshow(frame_at("successful", t)); axes[1].set_title(f"after ({_mmss(t)})", fontsize=9, loc="left")
    good = chess.Move.from_uci(truth[ply - 1]["uci"])
    outline_photo(axes[1], [good.from_square, good.to_square])
    for a in axes[:2]:
        a.axis("off")
    for ax, (v, m) in zip(axes[2:], reads.items()):
        mv = chess.Move.from_uci(m["uci"])
        right = m["uci"] == truth[ply - 1]["uci"]
        draw_board(ax, board_after(before.fen(), [m["uci"]]), [mv.from_square, mv.to_square],
                   (mv.from_square, mv.to_square), f"{v}: read 23...{m['san']} " + ("✓" if right else "✗"),
                   OK if right else BAD)
    fig.suptitle("23...Kh8: the dark king on a dark square. The contrast filter makes the difference "
                 "(no filter: the free run breaks here, at ply 46)", fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "ex5_filter.jpg", dpi=110, pil_kwargs={"quality": 88})
    plt.close(fig)


def model_example(out):
    """The recent model on one real quiet frame, vs the true board (ply 20, before 11. O-O)."""
    from chessvision.contract import classes_to_placement, placement_to_classes
    from chessvision.tracker.geometry import load_corners
    from chessvision.tracker.track import ModelEvidence
    from chessvision.tracker.testgame import stand_ins_after
    ply = 20
    tr = tracked("successful")
    t = next(m["t"] for m in tr["moves"] if m["ply"] == ply)
    cap = cv2.VideoCapture(str(VIDEOS / "successful.mp4"))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, img = cap.read()
    cap.release()
    p = ModelEvidence(load_corners(str(VIDEOS / "successful.mp4"))).probs(img)
    pred = p.argmax(1)
    truth = board_after(chess.STARTING_FEN, [r["uci"] for r in script_moves()[:ply]])
    true_cls = np.array(placement_to_classes(truth.board_fen()))
    pb = chess.Board(None)
    pb.set_board_fen(classes_to_placement([int(c) for c in pred]))
    stand = {chess.parse_square(s) for s in stand_ins_after(ply)}
    from chessvision.contract import square_name
    wrong = [chess.parse_square(square_name(i)) for i in range(64) if pred[i] != true_cls[i]]
    wrong = [q for q in wrong if q not in stand]
    occ = [q for q in truth.piece_map() if q not in stand]
    occ_ok = sum(1 for q in occ if q not in wrong)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9))
    axes[0].imshow(frame_at("successful", t)); axes[0].axis("off")
    axes[0].set_title(f"our video, after 10...Bb7 ({_mmss(t)})", fontsize=9, loc="left")
    draw_board(axes[1], truth, title="true position (our tracker: correct)")
    draw_board(axes[2], pb, wrong=wrong,
               title=f"recent model [1]: {occ_ok}/{len(occ)} pieces right (red = wrong)")
    fig.tight_layout()
    fig.savefig(out / "ex6_model.jpg", dpi=110, pil_kwargs={"quality": 88})
    plt.close(fig)
    return occ_ok, len(occ)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="results/examples")
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    import matplotlib.patheffects  # noqa: F401  (used in draw_board)
    for ex in EXAMPLES:
        single(*ex, out)
        print("wrote", out / f"{ex[0]}.jpg")
    combined(out)
    filter_example(out)
    print("wrote", out / "fig_examples.jpg", out / "ex5_filter.jpg")
    if not args.no_model:
        k, n = model_example(out)
        print(f"wrote {out / 'ex6_model.jpg'} (model: {k}/{n} pieces right)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
