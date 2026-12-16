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
