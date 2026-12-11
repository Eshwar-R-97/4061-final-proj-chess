"""Checks that a board could have come from a real game, beyond what python-chess checks.

python-chess `status()` catches missing kings, pawns on the back rank, bad castling rights,
impossible checks and so on. It accepts many boards that no game can reach, and those are
exactly what a misread square produces (a pawn read as a rook, a piece read in the wrong
colour). Every rule here is a *necessary* condition for a reachable position: a position from a
real game always passes, so a failure proves the board was misread.

Rules, per side:
  1. Promotions: every piece beyond the starting set (2nd queen, 3rd rook/knight, 2nd bishop on
     the same square colour) needs a promoted pawn, so pawns + promoted pieces <= 8.
  2. Trapped bishops: a bishop whose two diagonal exits are still blocked by unmoved pawns
     (e.g. White pawns b2 and d2) can never have left its home square. If that home square does
     not hold the bishop, every bishop of that square colour on the board was promoted.
  3. Pawn structure: a pawn changes file only by capturing, one file per capture, and a pawn on
     its 2nd rank (7th for Black) has never moved. Each pawn is matched to a different starting
     file; the cheapest matching gives the fewest captures the pawns must have made. That
     cannot exceed the number of enemy pieces missing from the board (16 - enemy count).
     A pawn on rank r cannot have captured more often than it has advanced.
  4. Pawns cannot pass through each other: if, however the pawns are explained, some White and
     Black pawn both stayed on their file with the White pawn above the Black one, the board is
     impossible (this catches most boards read upside down).

`orientation_hints` handles the other common failure: a photo read with the board turned (taken
from Black's side, or sideways). It tries the three other rotations and reports those that give
a reachable position.
"""
from __future__ import annotations

import chess

from chessvision.contract import classes_to_placement, placement_to_classes

START_COUNTS = {chess.QUEEN: 1, chess.ROOK: 2, chess.KNIGHT: 2}
SIDE_NAME = {chess.WHITE: "White", chess.BLACK: "Black"}

# (bishop home square, the two pawn squares that wall it in), per colour
BISHOP_HOMES = {
    chess.WHITE: [(chess.C1, chess.B2, chess.D2), (chess.F1, chess.E2, chess.G2)],
    chess.BLACK: [(chess.C8, chess.B7, chess.D7), (chess.F8, chess.E7, chess.G7)],
}


def _is_light(sq: int) -> bool:
    return (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1


def promoted_pieces(board: chess.Board, color: chess.Color) -> int:
    """Fewest pieces of `color` that must be promoted pawns (rules 1 and 2)."""
    extras = sum(max(0, len(board.pieces(pt, color)) - n) for pt, n in START_COUNTS.items())
    allowed = {True: 1, False: 1}  # bishops allowed per square colour (light=True)
    for home, p1, p2 in BISHOP_HOMES[color]:
        walled = all(board.piece_at(s) == chess.Piece(chess.PAWN, color) for s in (p1, p2))
        if walled and board.piece_at(home) != chess.Piece(chess.BISHOP, color):
            allowed[_is_light(home)] = 0
    bishops = board.pieces(chess.BISHOP, color)
    for light in (True, False):
        n = sum(1 for sq in bishops if _is_light(sq) == light)
        extras += max(0, n - allowed[light])
    return extras


def _pawns(board: chess.Board, color: chess.Color) -> list[tuple[int, int, int]]:
    """(file, rank, ranks advanced) for each pawn of `color`."""
    out = []
    for sq in board.pieces(chess.PAWN, color):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        out.append((f, r, r - 1 if color == chess.WHITE else 6 - r))
    return out


def min_pawn_captures(board: chess.Board, color: chess.Color) -> int | None:
    """Fewest captures `color`'s pawns must have made, or None if no assignment exists (rule 3)."""
    best = {0: 0}  # bitmask of starting files used -> cheapest cost
    for f, _, adv in _pawns(board, color):
        nxt: dict[int, int] = {}
        for mask, cost in best.items():
            for start in range(8):
                d = abs(f - start)
                # one file per capture, and each capture is also a step forward
                if mask >> start & 1 or d > adv:
                    continue
                m = mask | 1 << start
                if cost + d < nxt.get(m, 10 ** 6):
                    nxt[m] = cost + d
        best = nxt
        if not best:
            return None
    return min(best.values())


MAX_ASSIGNMENTS = 5000


def _straight_sets(board: chess.Board, color: chess.Color, budget: int) -> set[frozenset] | None:
    """Every possible set of (file, rank) of pawns that never left their file, over all
    pawn-to-starting-file assignments needing <= budget captures. None if too many to list."""
    pawns = _pawns(board, color)
    out: set[frozenset] = set()
    count = 0

    def go(i: int, used: int, cost: int, straight: tuple) -> bool:
        nonlocal count
        if i == len(pawns):
            out.add(frozenset(straight))
            count += 1
            return count < MAX_ASSIGNMENTS
        f, r, adv = pawns[i]
        for start in range(8):
            d = abs(f - start)
            if used >> start & 1 or d > adv or cost + d > budget:
                continue
            if not go(i + 1, used | 1 << start, cost + d, straight + (((f, r),) if d == 0 else ())):
                return False
        return True

    return out if go(0, 0, 0, ()) else None


def pawns_cross(board: chess.Board) -> bool:
    """True if every way of explaining the pawns has a White and a Black pawn that both stayed on
    the same file with the White pawn *above* the Black one: they would have had to pass
    through each other (rule 4). Typical of a board read upside down."""
    missing = {c: 16 - len(chess.SquareSet(board.occupied_co[c])) for c in (chess.WHITE, chess.BLACK)}
    white = _straight_sets(board, chess.WHITE, missing[chess.BLACK])
    black = _straight_sets(board, chess.BLACK, missing[chess.WHITE])
    if not white or not black:  # nothing to check, or too many to decide: assume fine
        return False
    for ws in white:
        for bs in black:
            if not any(fw == fb and rw > rb for fw, rw in ws for fb, rb in bs):
                return False
    return True


def reachability_problems(board: chess.Board) -> list[str]:
    """Reasons the board cannot come from a real game (empty if none found)."""
    out = []
    for color in (chess.WHITE, chess.BLACK):
        name = SIDE_NAME[color]
        pawns = len(board.pieces(chess.PAWN, color))
        promoted = promoted_pieces(board, color)
        if promoted and pawns + promoted > 8:
            out.append(f"impossible material for {name}: {pawns} pawns plus {promoted} promoted piece(s)")
        caps = min_pawn_captures(board, color)
        enemy_missing = 16 - len(chess.SquareSet(board.occupied_co[not color]))
        if caps is None:
            out.append(f"impossible pawn structure for {name}: pawns cannot have reached these files")
        elif caps > enemy_missing:
            out.append(f"impossible pawn structure for {name}: needs at least {caps} pawn captures "
                       f"but only {enemy_missing} {SIDE_NAME[not color]} pieces are missing")
    if not out and pawns_cross(board):
        out.append("impossible pawn structure: White and Black pawns on the same file have passed "
                   "through each other")
    return out


# ---------------------------------------------------------------- orientation

def rotate_placement(placement: str, quarter_turns: int) -> str:
    """Rotate the board picture clockwise by 90° * quarter_turns (as seen from White's side)."""
    grid = [placement_to_classes(placement)[r * 8:(r + 1) * 8] for r in range(8)]
    for _ in range(quarter_turns % 4):
        grid = [[grid[7 - c][r] for c in range(8)] for r in range(8)]
    return classes_to_placement([x for row in grid for x in row])


ROTATION_NAMES = {2: "rotated 180° (photo taken from Black's side?)",
                  1: "rotated 90° clockwise (photo taken from the side?)",
                  3: "rotated 90° anticlockwise (photo taken from the side?)"}


def orientation_hints(placement: str, turn: str) -> list[str]:
    """Rotations of an invalid board that would give a reachable position, as readable hints.

    Castling and en passant are ignored here (they depend on orientation), only the pieces and
    the side to move are checked.
    """
    from .analysis import build_board  # local import: analysis imports this module
    from chessvision.contract import GameState

    hints = []
    for q in (2, 1, 3):
        rotated = rotate_placement(placement, q)
        _, problems = build_board(rotated, GameState(turn), check_orientation=False)
        if not problems:
            hints.append(f"hint: the board is a valid position if {ROTATION_NAMES[q]}: {rotated}")
    return hints


def orientation_warning(placement: str, turn: str) -> str | None:
    """Heuristic (not proof) for a board that is valid but probably upside down.

    Fires when White's pawns sit, on average, higher up the board than Black's *and* the board
    turned 180° is also reachable. On the 13,113 positions from ply 16 on in
    data/capture/source_games.pgn this fires on 1.6% of real positions and 95% of the same
    positions turned 180°, so it is a warning for the user, never a reason to call the
    position invalid.
    """
    from .analysis import build_board
    from chessvision.contract import GameState

    board = chess.Board(placement + " w - - 0 1")
    white = [chess.square_rank(s) for s in board.pieces(chess.PAWN, chess.WHITE)]
    black = [chess.square_rank(s) for s in board.pieces(chess.PAWN, chess.BLACK)]
    if not white or not black or sum(black) / len(black) >= sum(white) / len(white):
        return None
    rotated = rotate_placement(placement, 2)
    if build_board(rotated, GameState(turn), check_orientation=False)[1]:
        return None
    return ("warning: White's pawns are further up the board than Black's; the photo may be taken "
            f"from Black's side. Turned 180° the board reads {rotated}")
