"""Write the test game's files from the cached source PGN.

  python data/game/make_game_files.py

Writes data/game/game1.pgn (clean PGN), data/game/moves.csv (one row per ply: ply, move
number, side, SAN, UCI, flags, FEN after the move) and data/game/move_sheet.pdf (printable).
"""
import csv
import io
from pathlib import Path

import chess
import chess.pgn
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

SOURCE = Path("data/capture/source_games.pgn")
OUT = Path("data/game")
GAME_URL = "https://lichess.org/broadcast/101-final-campeonato-argentino-superior-argentine-championship/round-11/cXNBRHum/3X4ucH7C"

# Pieces our set lacks: which piece the stand-in plays, and the ply when it leaves the board.
STAND_INS = [
    ("dark stand-in", "Black pawn on d7", "3...d5 moves it to d5; captured by 7.cxd5"),
    ("dark stand-in", "Black rook on a8", "12...Rc8 moves it to c8; captured by 21.Rxc8"),
    ("light stand-in", "White rook on a1", "8.Rc1 moves it to c1; it captures 21.Rxc8, then is captured by 21...Bxc8"),
    ("light stand-in", "second White queen (promotion 32.e8=Q+)", "captured at once by 32...Bxe8"),
]


def load_game() -> chess.pgn.Game:
    with open(SOURCE) as f:
        while (g := chess.pgn.read_game(f)) is not None:
            if g.headers.get("GameURL") == GAME_URL:
                return g
    raise SystemExit("game not found in the source PGN")


def flags(board: chess.Board, move: chess.Move) -> str:
    out = []
    if board.is_castling(move):
        out.append("castle")
    if board.is_en_passant(move):
        out.append("en passant")
    elif board.is_capture(move):
        out.append("capture")
    if move.promotion:
        out.append("promotion")
    if board.gives_check(move):
        out.append("check")
    return " ".join(out)


def main() -> None:
    game = load_game()
    clean = chess.pgn.Game()
    for k in ("Event", "Site", "Date", "Round", "White", "Black", "Result", "WhiteElo", "BlackElo",
              "ECO", "Opening", "BroadcastName", "GameURL"):
        if k in game.headers:
            clean.headers[k] = game.headers[k]
    node, board, rows = clean, game.board(), []
    for ply, move in enumerate(game.mainline_moves(), start=1):
        san, fl = board.san(move), flags(board, move)
        board.push(move)
        node = node.add_variation(move)
        rows.append({"ply": ply, "move_number": (ply + 1) // 2, "side": "white" if ply % 2 else "black",
                     "san": san, "uci": move.uci(), "flags": fl, "fen_after": board.fen()})
    (OUT / "game1.pgn").write_text(str(clean) + "\n")
    with open(OUT / "moves.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # printable sheet: two pages of numbered moves, flags in the margin
    pairs = {}
    for r in rows:
        pairs.setdefault(r["move_number"], {})[r["side"]] = r
    lines = []
    for n, p in pairs.items():
        wm, bm = p.get("white"), p.get("black")
        note = "; ".join(x["flags"] for x in (wm, bm) if x and x["flags"] and x["flags"] != "check")
        lines.append((n, wm["san"] if wm else "", bm["san"] if bm else "", note))
    with PdfPages(OUT / "move_sheet.pdf") as pdf:
        for page, chunk in enumerate((lines[:20], lines[20:]), start=1):
            fig = plt.figure(figsize=(8.5, 11))
            if page == 1:
                fig.text(0.08, 0.95, "Test game: Peralta vs Mareco, Argentine Ch. 2026, round 11",
                         fontsize=15, weight="bold")
                fig.text(0.08, 0.92, "Play every move exactly as written. White moves first. "
                         "Result 1/2-1/2 (repetition) after 37...Kg7.", fontsize=10)
                y0 = 0.86
            else:
                y0 = 0.94
            for i, (n, wm, bm, note) in enumerate(chunk):
                y = y0 - i * 0.038
                fig.text(0.10, y, f"{n}.", fontsize=14, ha="right", family="DejaVu Sans Mono")
                fig.text(0.13, y, wm, fontsize=14, family="DejaVu Sans Mono")
                fig.text(0.33, y, bm, fontsize=14, family="DejaVu Sans Mono")
                fig.text(0.53, y, note, fontsize=10, color="#b35900")
            if page == 2:
                y = y0 - len(chunk) * 0.038 - 0.04
                fig.text(0.08, y, "Stand-ins for missing pieces (any small object of the right colour):",
                         fontsize=11, weight="bold")
                for j, (obj, role, when) in enumerate(STAND_INS):
                    fig.text(0.10, y - 0.03 * (j + 1), f"{obj}: {role}. {when}.", fontsize=9)
            pdf.savefig(fig)
            plt.close(fig)
    print(f"wrote {OUT}/game1.pgn, moves.csv ({len(rows)} plies), move_sheet.pdf")


if __name__ == "__main__":
    main()
