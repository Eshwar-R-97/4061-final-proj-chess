"""Demo video: the camera view next to the tracked board with Stockfish's suggested move.

  python -m scripts.render_tracking data/game/videos/overhead.mov
        [--track results/tracking/overhead/track.json] [--out results/tracking/overhead/demo.mp4]
        [--fps 10] [--depth 12] [--start 0] [--end 0]

Left: the video frame with the calibrated grid. Right: the board as tracked at that moment, the
last move highlighted, and an arrow for Stockfish's best move in that position.
"""
import argparse
import json
import sys
from pathlib import Path

import chess
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from chessvision.contract import GameState, square_index
from chessvision.engine import analyze
from chessvision.engine.draw import draw_board
from chessvision.tracker.geometry import load_corners
from chessvision.tracker.video import frames, scale_for

H = 720


def fmt_score(score: dict | None, white_to_move: bool) -> str:
    """Engine score from White's point of view, as chess sites show it: {'cp': 34} with Black to
    move -> '-0.34'; mates as '#3' (White mates) or '#-3' (Black mates)."""
    if not score:
        return ""
    sign = 1 if white_to_move else -1
    if "mate" in score:
        return f"#{sign * score['mate']}"
    return f"{sign * score['cp'] / 100:+.2f}"


def board_panel(board: chess.Board, last: str | None, label: str, depth: int, cache: dict) -> np.ndarray:
    key = (board.fen(), last)
    if key in cache:
        return cache[key]
    ep = chess.square_name(board.ep_square) if board.has_legal_en_passant() else "-"
    a = analyze(board.board_fen(), GameState("w" if board.turn else "b", board.castling_xfen(), ep), depth=depth)
    fig = plt.figure(figsize=(6, 7.2), dpi=100)
    ax = fig.add_axes([0.05, 0.12, 0.9, 0.75])
    tint = {}
    if last:
        for sq in (last[:2], last[2:4]):
            tint[square_index(sq)] = "#f6e27a"
    draw_board(ax, board.board_fen(), arrow=a.best_move_uci if a.valid else None, tint=tint or None)
    fig.text(0.5, 0.95, label, ha="center", fontsize=15, weight="bold")
    side = "White" if board.turn else "Black"
    advice = f"{side} to move · Stockfish: {a.best_move_san} ({fmt_score(a.score, board.turn)})" if a.valid else "game over"
    fig.text(0.5, 0.05, advice, ha="center", fontsize=12)
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[..., :3]
    plt.close(fig)
    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    img = cv2.resize(img, (round(img.shape[1] * H / img.shape[0]), H))
    cache[key] = img
    return img


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--track")
    ap.add_argument("--out")
    ap.add_argument("--fps", type=float, default=10)
    ap.add_argument("--depth", type=int, default=12)
    ap.add_argument("--start", type=float, default=0, help="seconds")
    ap.add_argument("--end", type=float, default=0, help="seconds (0 = to the end)")
    args = ap.parse_args()
    d = Path(f"results/tracking/{Path(args.video).stem}")
    tr = json.loads(Path(args.track or d / "track.json").read_text())
    out = args.out or str(d / "demo.mp4")
    moves = tr["moves"]
    corners = load_corners(args.video) * scale_for(args.video, 1280)

    writer, cache = None, {}
    start_fen = tr.get("start_fen", chess.STARTING_FEN)
    for fr in frames(args.video, args.fps, 1280, args.start):
        if fr.t < args.start or (args.end and fr.t > args.end):
            continue
        done = [m for m in moves if m["t"] <= fr.t]
        board = chess.Board(start_fen)
        for m in done:
            board.push_uci(m["uci"])
        last = done[-1] if done else None
        label = (f"{(last['ply'] + 1) // 2}{'.' if last['ply'] % 2 else '...'} {last['san']}" if last else "start")
        right = board_panel(board, last["uci"] if last else None, label, args.depth, cache)
        left = fr.image.copy()
        cv2.polylines(left, [corners.astype(np.int32).reshape(-1, 1, 2)], True, (0, 200, 255), 2)
        left = cv2.resize(left, (round(left.shape[1] * H / left.shape[0]), H))
        frame = np.hstack([left, right])
        cv2.putText(frame, f"{fr.t:6.1f}s", (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        frame = frame[:frame.shape[0] // 2 * 2, :frame.shape[1] // 2 * 2]      # H.264 needs even sizes
        if writer is None:
            for codec in ("avc1", "mp4v"):            # H.264 plays everywhere; mp4v as a fallback
                writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*codec), args.fps,
                                         (frame.shape[1], frame.shape[0]))
                if writer.isOpened():
                    break
        writer.write(frame)
    if writer:
        writer.release()
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
