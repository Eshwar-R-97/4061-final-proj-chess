"""Matplotlib board drawing, shared by the setup sheets and the result figures.

Pieces are Unicode chess glyphs from DejaVu Sans (bundled with matplotlib), drawn as
filled shapes for both colours: white pieces white with a dark outline, black pieces dark.
"""
from __future__ import annotations

import matplotlib.patheffects as pe
from matplotlib.patches import FancyArrowPatch, Rectangle

from chessvision.contract import CLASS_SYMBOLS, placement_to_classes

GLYPH = {"k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}
LIGHT, DARK = "#f0d9b5", "#b58863"


def _xy(index: int) -> tuple[int, int]:
    """Square index (0 = a8) -> lower-left corner (file, rank-1) in board coordinates."""
    row, col = divmod(index, 8)
    return col, 7 - row


def draw_board(ax, placement: str, *, arrow: str | None = None, outline: list[int] | None = None,
               tint: dict[int, str] | None = None, coords: bool = True, title: str | None = None,
               piece_size: float | None = None) -> None:
    """Draw `placement` from White's side on `ax`.

    arrow:   UCI move (e.g. "e2e4") drawn as a green arrow
    outline: square indices outlined in red (e.g. wrong squares)
    tint:    {square index: colour} background overrides
    """
    ax.set_xlim(-0.6 if coords else 0, 8)
    ax.set_ylim(-0.6 if coords else 0, 8)
    ax.set_aspect("equal")
    ax.axis("off")
    tint = tint or {}
    bbox = ax.get_window_extent().transformed(ax.figure.dpi_scale_trans.inverted())
    size = piece_size or max(6.0, min(bbox.width, bbox.height) * 72 / 8 * 0.78)

    classes = placement_to_classes(placement)
    for i, c in enumerate(classes):
        x, y = _xy(i)
        colour = tint.get(i, LIGHT if (x + y) % 2 else DARK)
        ax.add_patch(Rectangle((x, y), 1, 1, facecolor=colour, edgecolor="none", zorder=0))
        sym = CLASS_SYMBOLS[c]
        if sym is None:
            continue
        white = sym.isupper()
        ax.text(x + 0.5, y + 0.47, GLYPH[sym.lower()], ha="center", va="center",
                fontsize=size, family="DejaVu Sans", zorder=2,
                color="white" if white else "#222222",
                path_effects=[pe.withStroke(linewidth=max(1.0, size / 14), foreground="#222222")]
                if white else [])
    ax.add_patch(Rectangle((0, 0), 8, 8, fill=False, edgecolor="#333333", linewidth=1, zorder=3))

    for i in outline or []:
        x, y = _xy(i)
        ax.add_patch(Rectangle((x + 0.04, y + 0.04), 0.92, 0.92, fill=False,
                               edgecolor="#d00000", linewidth=2.2, zorder=4))
    if arrow:
        f0, r0 = "abcdefgh".index(arrow[0]), int(arrow[1]) - 1
        f1, r1 = "abcdefgh".index(arrow[2]), int(arrow[3]) - 1
        ax.add_patch(FancyArrowPatch((f0 + 0.5, r0 + 0.5), (f1 + 0.5, r1 + 0.5),
                                     arrowstyle="simple,head_width=1.2,head_length=1.2",
                                     mutation_scale=max(8.0, size * 0.45), color="#1f7a1fcc",
                                     zorder=5, linewidth=0))
    if coords:
        fs = max(5.0, size * 0.28)
        for k in range(8):
            ax.text(k + 0.5, -0.32, "abcdefgh"[k], ha="center", va="center", fontsize=fs, color="#444")
            ax.text(-0.32, k + 0.5, str(k + 1), ha="center", va="center", fontsize=fs, color="#444")
    if title:
        ax.set_title(title, fontsize=max(7.0, size * 0.35))
