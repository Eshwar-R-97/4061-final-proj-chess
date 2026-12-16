"""Print-out for recording the test game: a setup page, then the position after every full move so
the player can check the board as they go.

  python data/game/make_playbook.py      ->  data/game/playbook.pdf
"""
import sys
import textwrap
from pathlib import Path

import chess
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from chessvision.contract import square_index  # noqa: E402
from chessvision.engine.draw import draw_board  # noqa: E402
from chessvision.tracker.testgame import rows, stand_ins_after  # noqa: E402

OUT = Path(__file__).resolve().parent / "playbook.pdf"
WHITE_MOVE, BLACK_MOVE, STAND_IN = "#f6e27a", "#9ec9f5", "#d00000"
PER_PAGE, COLS = 9, 3


def note(r: dict, board: chess.Board) -> str:
    """Instruction for a move that needs care, or ''."""
    mv = chess.Move.from_uci(r["uci"])
    ply = int(r["ply"])
    before, after = stand_ins_after(ply - 1), stand_ins_after(ply)
    frm, to = r["uci"][:2], r["uci"][2:4]
    side = "White" if r["side"] == "white" else "Black"
    if board.is_castling(mv):
        rook = "h1→f1" if side == "White" else "h8→f8"
        return f"{r['san']}: king {frm}→{to}, then rook {rook}, then hand out"
    if board.is_en_passant(mv):
        gone = chess.square_name(mv.to_square + (-8 if board.turn == chess.WHITE else 8))
        return f"{r['san']} EN PASSANT: pawn {frm}→{to} and REMOVE the pawn on {gone}"
    if mv.promotion:
        return f"{r['san']}: take the pawn off {frm}, put the LIGHT stand-in on {to}"
    bits = []
    if frm in before:
        bits.append(f"{r['san']} moves the {before[frm]} stand-in")
    if to in before and to not in after:
        bits.append(f"{r['san']} captures the {before[to]} stand-in")
    elif to in before:
        bits.append(f"{r['san']} takes the {before[to]} stand-in off {to}")
    return "; ".join(bits)


def squares_touched(uci: str, board: chess.Board) -> list[str]:
    """Every square a move changes: from, to, the rook in castling, the pawn taken en passant."""
    mv = chess.Move.from_uci(uci)
    sq = [uci[:2], uci[2:4]]
    if board.is_castling(mv):
        rank = "1" if board.turn == chess.WHITE else "8"
        sq += ["h" + rank, "f" + rank] if uci[2] == "g" else ["a" + rank, "d" + rank]
    if board.is_en_passant(mv):
        sq.append(chess.square_name(mv.to_square + (-8 if board.turn == chess.WHITE else 8)))
    return sq


def setup_page(pdf: PdfPages, title: str) -> None:
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(0.5, 0.955, title, ha="center", fontsize=17, weight="bold")
    fig.text(0.5, 0.93, "Recording playbook: set up, then play the moves on the next pages in order",
             ha="center", fontsize=10.5, color="#444")
    ax = fig.add_axes([0.08, 0.53, 0.42, 0.37])
    start = stand_ins_after(0)
    draw_board(ax, chess.Board().board_fen(), outline=[square_index(s) for s in start])
    ax.set_title("Starting position (White at the bottom of the camera view)", fontsize=9)
    fig.text(0.53, 0.87, "Stand-ins (red boxes)", fontsize=11, weight="bold")
    y = 0.84
    for line in ["d7: DARK stand-in (Black's d-pawn)", "a8: DARK stand-in (Black's a-rook)",
                 "a1: LIGHT stand-in (White's a-rook)", "Move 32: a LIGHT stand-in becomes",
                 "    White's second queen on e8", "",
                 "They must look like your pieces of that", "colour from above, matte, about the",
                 "width of a real piece's base. Not the", "colour of the squares."]:
        fig.text(0.53, y, line, fontsize=9.5)
        y -= 0.022

    checklist = [
        ("Camera (before pressing record)", [
            "Phone fixed, pointing straight down, whole board in view with a little margin",
            "Settings → Camera → Record Video: 1080p at 30 fps; HDR Video OFF; Auto FPS OFF",
            "Press and hold on the board until AE/AF LOCK appears",
            "Even light, no flash; light not from behind you (your shadow falls on the board)",
        ]),
        ("Start", [
            "Starting position set up with the stand-ins, then press record",
            "Hands out of view for about 3 seconds before the first move",
        ]),
        ("Every move", [
            "Make the whole move (for a capture: take the captured piece off too)",
            "Take your hand completely out of view and sit back",
            "Wait about 2 seconds (count 'one, two'), then the next move",
            "Do not touch or straighten other pieces; if you nudge one, put it back and pause",
        ]),
        ("If something goes wrong", [
            "Wrong move: put the board back as it was, pause 2 s, play the right move; note the time",
            "Recording stops: note the last move number, set that position up, start a new video",
            "   (see data/game/RECORDING.md: track it with --start-ply)",
        ]),
        ("After the last move", [
            "Hands out for 3 seconds, then stop. AirDrop as original to data/game/videos/",
        ]),
    ]
    y = 0.48
    for head, items in checklist:
        fig.text(0.08, y, head, fontsize=11, weight="bold")
        y -= 0.024
        for it in items:
            fig.text(0.1, y, ("" if it.startswith("   ") else "☐  ") + it.strip(), fontsize=9.5)
            y -= 0.021
        y -= 0.01
    pdf.savefig(fig)
    plt.close(fig)


def legend(fig) -> None:
    for x, colour, text in ((0.08, WHITE_MOVE, "White's move"), (0.28, BLACK_MOVE, "Black's move")):
        fig.patches.append(Rectangle((x, 0.947), 0.018, 0.012, transform=fig.transFigure,
                                     facecolor=colour, edgecolor="#555"))
        fig.text(x + 0.025, 0.948, text, fontsize=8.5)
    fig.patches.append(Rectangle((0.48, 0.947), 0.018, 0.012, transform=fig.transFigure,
                                 fill=False, edgecolor=STAND_IN, linewidth=1.5))
    fig.text(0.505, 0.948, "stand-in", fontsize=8.5)
    fig.text(0.66, 0.948, "☐ tick each move when played", fontsize=8.5)


def main() -> None:
    r = rows()
    pairs = [r[i:i + 2] for i in range(0, len(r), 2)]
    board = chess.Board()
    title = "Peralta – Mareco, 101st Argentine Ch. 2026, round 11 (½–½)"
    with PdfPages(OUT) as pdf:
        setup_page(pdf, title)
        for page_start in range(0, len(pairs), PER_PAGE):
            fig = plt.figure(figsize=(8.5, 11))
            n0 = page_start + 1
            n1 = min(page_start + PER_PAGE, len(pairs))
            fig.text(0.5, 0.968, f"Moves {n0}–{n1}" if n1 > n0 else f"Move {n0} (last)", ha="center",
                     fontsize=13, weight="bold")
            if n1 == len(pairs):
                fig.text(0.05 + 0.31 * ((n1 - n0 + 1) % COLS), 0.80 if n1 - n0 < COLS else 0.5,
                         "End of the game (draw).\n\nKeep your hands out of view for 3 seconds,\n"
                         "then stop recording.\n\nWrite down any mistakes and their video time.",
                         fontsize=11, va="top")
            legend(fig)
            for k, pair in enumerate(pairs[page_start:page_start + PER_PAGE]):
                row, col = divmod(k, COLS)
                x0, y0 = 0.05 + col * 0.31, 0.655 - row * 0.305
                tint, notes = {}, []
                for rr, colour in zip(pair, (WHITE_MOVE, BLACK_MOVE)):
                    n = note(rr, board)
                    if n:
                        notes.append(n)
                    for sq in squares_touched(rr["uci"], board):
                        tint[square_index(sq)] = colour
                    board.push_uci(rr["uci"])
                ply = int(pair[-1]["ply"])
                ax = fig.add_axes([x0, y0 + 0.035, 0.27, 0.195])
                draw_board(ax, board.board_fen(), tint=tint,
                           outline=[square_index(s) for s in stand_ins_after(ply)])
                num = pair[0]["move_number"]
                sans = "  ".join(f"☐ {p['san']}" for p in pair)
                fig.text(x0 + 0.135, y0 + 0.262, f"{num}.  {sans}", ha="center", fontsize=11, weight="bold")
                fig.text(x0 + 0.135, y0 + 0.249, f"plies {pair[0]['ply']}–{pair[-1]['ply']}"
                         if len(pair) == 2 else f"ply {pair[0]['ply']}", ha="center", fontsize=7, color="#666")
                lines = [ln for t in notes for ln in textwrap.wrap("⚠ " + t, 44, subsequent_indent="   ")]
                for j, t in enumerate(lines):
                    fig.text(x0 + 0.01, y0 + 0.022 - j * 0.014, t, fontsize=7, color="#b03000")
            fig.text(0.05, 0.03, "Mistakes / notes (video time):  ______________________________________"
                     "______________________________", fontsize=9, color="#444")
            pdf.savefig(fig)
            plt.close(fig)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
