"""Printable setup sheets for the photo shoot: data/capture/setup_sheets.pdf.

Page 1 is a short instruction page; then one page per position with the ID in large type,
the board from White's side, the game state, a piece list by square, and angle tick boxes.
Photograph each position's page before its three board photos (see data/capture/PROTOCOL.md).

Usage: python -m scripts.make_setup_sheets [--positions data/positions.csv]
"""
import argparse
from collections import Counter
import csv
from pathlib import Path

import chess
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from chessvision.engine.draw import draw_board  # noqa: E402

OUT = Path("data/capture/setup_sheets.pdf")
ANGLES = ["overhead", "tilt", "low"]
NAMES = {chess.KING: "K", chess.QUEEN: "Q", chess.ROOK: "R", chess.BISHOP: "B", chess.KNIGHT: "N",
         chess.PAWN: "P"}


def piece_list(placement: str, color: bool) -> str:
    board = chess.Board(placement + " w - - 0 1")
    parts = []
    for pt in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
        sqs = sorted(chess.square_name(s) for s in board.pieces(pt, color))
        if sqs:
            parts.append(f"{NAMES[pt]}: {' '.join(sqs)}")
    return "   ".join(parts)


SHORT = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight", "P": "pawn"}


def changes(prev: str | None, nxt: str) -> str:
    """Pieces to take off / put back from the previous position (by colour and type)."""
    count = lambda p: Counter(ch for ch in p if ch.isalpha())
    if prev is None:
        return "Start: set up the full position."
    off, on = count(prev) - count(nxt), count(nxt) - count(prev)
    fmt = lambda c: ", ".join(f"{n}× {'White' if s.isupper() else 'Black'} {SHORT[s.upper()]}"
                              for s, n in sorted(c.items(), key=lambda x: (x[0].islower(), x[0]))) or "nothing"
    return f"From previous: take off {fmt(off)}; put back {fmt(on)}. Then move pieces to match."


def cover(pdf, rows) -> None:
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(0.08, 0.92, "Chess photo shoot: setup sheets", fontsize=22, weight="bold")
    lines = [
        f"{len(rows)} positions: {sum(r['split'] == 'dev' for r in rows)} dev, "
        f"{sum(r['split'] == 'test' for r in rows)} test.",
        "",
        "Positions are in shooting order, most pieces first, so you mostly take",
        "pieces off. Each page says what to take off / put back from the page before.",
        "The set is missing 1 White rook, 1 Black rook, 1 Black pawn; no position",
        "needs them.",
        "",
        "For each position, in this order:",
        "  1. Set up the board from the sheet and check it square by square.",
        "  2. Photograph the sheet page (the big ID must be readable).",
        "  3. Photograph the board: overhead, then tilt, then low.",
        "  4. Tick the boxes on the sheet. Re-shoot anything blurred or blocked.",
        "",
        "Always shoot from White's side (rank 1 nearest the camera).",
        "Same phone, same room, same lighting, no flash, no zoom, default 4:3.",
        "Whole board including its border in frame, roughly centred.",
        "",
        "Camera spots (mark with tape before starting):",
        "  overhead: lens ~50 cm above the board centre, pointing straight down",
        "  tilt:     ~35 degrees from vertical",
        "  low:      ~65 degrees from vertical, ~60 cm away, ~15 cm above the table",
        "",
        "Full checklist: data/capture/PROTOCOL.md",
    ]
    fig.text(0.08, 0.86, "\n".join(lines), fontsize=12, va="top", family="DejaVu Sans", linespacing=1.6)
    pdf.savefig(fig)
    plt.close(fig)


def sheet(pdf, r, prev: str | None = None) -> None:
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(0.5, 0.93, r["position_id"], fontsize=72, weight="bold", ha="center", va="center")
    fig.text(0.5, 0.875, f"{r['split']} set", fontsize=14, ha="center", color="#555")

    ax = fig.add_axes([0.14, 0.36, 0.72, 0.48])
    draw_board(ax, r["placement"])

    side = "White" if r["turn"] == "w" else "Black"
    info = [
        f"Side to move: {side}      Castling: {r['castling']}      En passant: {r['ep']}",
        f"White  {piece_list(r['placement'], chess.WHITE)}",
        f"Black  {piece_list(r['placement'], chess.BLACK)}",
        f"Placement: {r['placement']}",
    ]
    fig.text(0.08, 0.185, changes(prev, r["placement"]), fontsize=10, va="top", color="#b35900",
             wrap=True)
    fig.text(0.08, 0.31, "\n".join(info), fontsize=11, va="top", family="DejaVu Sans Mono", linespacing=1.8)

    for k, angle in enumerate(ANGLES):
        x = 0.12 + k * 0.27
        fig.patches.append(plt.Rectangle((x, 0.1), 0.035, 0.027, fill=False, linewidth=1.5,
                                         transform=fig.transFigure, figure=fig))
        fig.text(x + 0.05, 0.113, angle, fontsize=14, va="center")
    fig.text(0.08, 0.05, r["source"].replace(" https://", "\nhttps://"), fontsize=7, color="#777",
             va="top", linespacing=1.5)
    pdf.savefig(fig)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--positions", default="data/positions.csv")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.positions)))
    if not rows:
        raise SystemExit(f"{args.positions} is empty; run scripts.select_positions first")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(args.out) as pdf:
        cover(pdf, rows)
        prev = None
        for r in rows:
            sheet(pdf, r, prev)
            prev = r["placement"]
    print(f"wrote {args.out} ({len(rows) + 1} pages)")


if __name__ == "__main__":
    main()
