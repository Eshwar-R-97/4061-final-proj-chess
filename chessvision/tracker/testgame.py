"""The recorded test game (data/game/moves.csv): true moves and positions, so a recording can be
tracked or scored from any point in the game, e.g. after restarting mid-game."""
import csv
from pathlib import Path

import chess

MOVES_CSV = Path(__file__).resolve().parents[2] / "data" / "game" / "moves.csv"


def rows(path: str | Path = MOVES_CSV) -> list[dict]:
    return list(csv.DictReader(open(path)))


def fen_after(ply: int, path: str | Path = MOVES_CSV) -> str:
    """Position after `ply` plies (0 = starting position)."""
    if ply == 0:
        return chess.STARTING_FEN
    r = rows(path)
    if not 0 < ply <= len(r):
        raise ValueError(f"ply must be 0..{len(r)}")
    return r[ply - 1]["fen_after"]


def describe(ply: int) -> str:
    """'after 10...Bb7 (ply 20), White to move'"""
    if ply == 0:
        return "the starting position, White to move"
    r = rows()[ply - 1]
    side = "Black" if ply % 2 else "White"
    return f"after {r['move_number']}{'.' if ply % 2 else '...'} {r['san']} (ply {ply}), {side} to move"


def add_start_args(ap, fen: bool = True) -> None:
    """Command-line options to track from part-way through a video and a game."""
    ap.add_argument("--start-ply", type=int, default=0,
                    help="position on the board when tracking starts: after this many plies of the "
                         "test game (data/game/moves.csv), e.g. 20 = after 10...Bb7")
    if fen:
        ap.add_argument("--fen", help="position on the board when tracking starts, as a FEN (any game)")
    ap.add_argument("--start", type=float, default=0.0, metavar="SEC",
                    help="skip the video before this time; the board must be still and show the start "
                         "position soon after it")
    ap.add_argument("--end", type=float, default=0.0, metavar="SEC", help="stop at this time (0 = end)")


def start_from_args(args, settings) -> str:
    """Apply --start/--end to `settings`; return the FEN tracking starts from."""
    settings.start_sec, settings.end_sec = args.start, args.end
    if getattr(args, "fen", None):
        if args.start_ply:
            raise SystemExit("give --start-ply or --fen, not both")
        return chess.Board(args.fen).fen()
    return fen_after(args.start_ply)


# Our set is missing Black's d-pawn and a-rook and White's a-rook, and has no second White queen
# for 32.e8=Q+: those are played with stand-ins (data/game/RECORDING.md).
STAND_IN_START = {"d7": "dark", "a8": "dark", "a1": "light"}


def stand_ins_after(ply: int) -> dict[str, str]:
    """{square: 'dark'|'light'} of the squares holding a stand-in after `ply` plies."""
    board = chess.Board()
    where = {chess.parse_square(s): c for s, c in STAND_IN_START.items()}
    for r in rows()[:ply]:
        mv = chess.Move.from_uci(r["uci"])
        moved = where.pop(mv.from_square, None)
        where.pop(mv.to_square, None)                                   # captured
        if board.is_en_passant(mv):
            where.pop(mv.to_square + (-8 if board.turn == chess.WHITE else 8), None)
        if board.is_castling(mv):                                       # the rook moves too
            rank = 0 if board.turn == chess.WHITE else 7
            kingside = chess.square_file(mv.to_square) == 6
            r_from = chess.square(7 if kingside else 0, rank)
            r_to = chess.square(5 if kingside else 3, rank)
            if r_from in where:
                where[r_to] = where.pop(r_from)
        if mv.promotion:
            moved = "light" if board.turn == chess.WHITE else "dark"
        if moved:
            where[mv.to_square] = moved
        board.push(mv)
    return {chess.square_name(s): c for s, c in sorted(where.items())}
