"""SVG output for an AnalysisResult: the board with the best move as an arrow, or the
problems as a caption when the position is invalid."""
from __future__ import annotations

import re
from html import escape
from pathlib import Path

import chess
import chess.svg

from chessvision.contract import AnalysisResult

BOARD_PX = 480
LINE_PX = 20


def render_svg(result: AnalysisResult, *, highlight: list[str] | None = None,
               caption: list[str] | None = None) -> str:
    """Return SVG text. `highlight` = square names to tint (e.g. least-confident squares)."""
    try:
        board = chess.Board(result.fen)
    except ValueError:
        board = chess.Board(result.fen.split()[0] + " w - - 0 1")

    arrows = []
    if result.valid and result.best_move_uci:
        mv = chess.Move.from_uci(result.best_move_uci)
        arrows.append(chess.svg.Arrow(mv.from_square, mv.to_square, color="#1f7a1f"))
    fill = {chess.parse_square(s): "#e8590c88" for s in (highlight or [])}
    inner = chess.svg.board(board, arrows=arrows, fill=fill, size=BOARD_PX, coordinates=True)
    inner = re.sub(r"^<\?xml[^>]*>\s*", "", inner)

    lines = list(caption or [])
    if result.valid:
        score = ""
        if result.score:
            score = (f"mate in {result.score['mate']}" if "mate" in result.score
                     else f"{result.score['cp'] / 100:+.2f}")
        side = "White" if result.fen.split()[1] == "w" else "Black"
        lines.insert(0, f"{side} to move. Best: {result.best_move_san} ({score}, depth {result.depth})")
    else:
        lines.insert(0, "INVALID POSITION: review needed")
        lines[1:1] = [f"- {p}" for p in result.problems]

    h = BOARD_PX + LINE_PX * (len(lines) + 1)
    text = "".join(
        f'<text x="8" y="{BOARD_PX + LINE_PX * (i + 1)}" font-family="sans-serif" font-size="14" '
        f'fill="{"#b00020" if not result.valid and i == 0 else "#222"}">{escape(line)}</text>'
        for i, line in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{BOARD_PX}" height="{h}" viewBox="0 0 {BOARD_PX} {h}">'
            f'<rect width="100%" height="100%" fill="white"/>{inner}{text}</svg>')


def render(result: AnalysisResult, out_path: str, *, highlight: list[str] | None = None,
           caption: list[str] | None = None) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(render_svg(result, highlight=highlight, caption=caption))
