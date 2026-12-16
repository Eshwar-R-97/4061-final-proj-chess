"""Follow a game from a fixed-camera video and print the moves with Stockfish's advice.

  python -m scripts.track_game data/game/videos/overhead.mov [--no-hands] [--depth 12]
        [--evidence squares|model] [--tilt] [--out results/tracking/overhead]
        [--start-ply N | --fen FEN] [--start SEC] [--end SEC]

Restarting mid-game (e.g. the recording stopped after move 10 and you started a new video with the
position after 10...Bb7 on the board): track the new video with --start-ply 20. The tracker
learns the square appearance from whatever position it starts from.

Needs <video>.corners.json (scripts.calibrate_video). Writes <out>/track.json (every move and
every quiet moment), <out>/game.pgn, and prints each move with Stockfish's best reply.
"""
import argparse
import sys
from pathlib import Path

import chess

from chessvision.contract import GameState
from chessvision.engine import analyze
from chessvision.tracker import Settings, track
from chessvision.tracker.testgame import add_start_args, describe, start_from_args


def fmt_score(score: dict | None, white_to_move: bool) -> str:
    """Engine score from White's point of view, as chess sites show it: {'cp': 34} with Black to
    move -> '-0.34'; mates as '#3' (White mates) or '#-3' (Black mates)."""
    if not score:
        return ""
    sign = 1 if white_to_move else -1
    if "mate" in score:
        return f"#{sign * score['mate']}"
    return f"{sign * score['cp'] / 100:+.2f}"


def state_of(board: chess.Board) -> GameState:
    ep = chess.square_name(board.ep_square) if board.has_legal_en_passant() else "-"
    return GameState("w" if board.turn else "b", board.castling_xfen(), ep)


def settings_from(args) -> Settings:
    st = Settings(use_hands=not args.no_hands, evidence=args.evidence)
    if args.tilt:
        st.roi_shift, st.roi_inner = 0.15, 0.55
    return st


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--no-hands", action="store_true", help="motion only, no hand detector")
    ap.add_argument("--evidence", choices=["squares", "model"], default="squares")
    ap.add_argument("--tilt", action="store_true", help="camera tilted from White's side")
    ap.add_argument("--depth", type=int, default=12, help="Stockfish depth for the advice (0 = none)")
    ap.add_argument("--out")
    add_start_args(ap)
    args = ap.parse_args()

    out = Path(args.out or f"results/tracking/{Path(args.video).stem}")
    out.mkdir(parents=True, exist_ok=True)
    st = settings_from(args)
    start_fen = start_from_args(args, st)
    if start_fen != chess.STARTING_FEN:
        print("starting from " + (describe(args.start_ply) if args.start_ply else start_fen)
              + (f", {args.start:.1f} s into the video" if args.start else ""))
    res = track(args.video, st, start_fen=start_fen, progress=True)
    (out / "track.json").write_text(res.to_json())
    (out / "game.pgn").write_text(res.pgn() + "\n")

    if args.depth:
        print("\nStockfish advice after each move:")
        board = chess.Board(start_fen)
        for m in res.moves:
            board.push_uci(m.uci)
            a = analyze(board.board_fen(), state_of(board), depth=args.depth)
            best = f"best {a.best_move_san} ({fmt_score(a.score, board.turn)})" if a.valid else "; ".join(a.problems)
            num = f"{(m.ply + 1) // 2}{'.' if m.ply % 2 else '...'}"
            print(f"  {num:>5} {m.san:8s} → {best}")
    print(f"\n{len(res.moves)} moves; wrote {out}/track.json and game.pgn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
