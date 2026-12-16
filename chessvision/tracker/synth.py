"""Synthetic test videos: a drawn board seen in perspective, a skin-coloured 'hand' that covers
the squares while a move is made, then a pause. Used by the tests and for checking the tracker
before real recordings exist. Not evaluation data."""
from __future__ import annotations

import chess
import cv2
import numpy as np

from .geometry import save_corners

LIGHT_SQ = (150, 200, 230)    # BGR, beige
DARK_SQ = (60, 95, 150)       # brown
SKIN = (120, 160, 215)


def draw_board(board: chess.Board, size: int = 512, rng=None, white=(235, 240, 245),
               outline: bool = True) -> np.ndarray:
    """`white`/`outline`: piece colour and dark rim; white close to LIGHT_SQ and no outline gives
    the hard case of light pieces on light squares."""
    sq = size // 8
    img = np.zeros((size, size, 3), np.uint8)
    for r in range(8):
        for c in range(8):
            img[r * sq:(r + 1) * sq, c * sq:(c + 1) * sq] = LIGHT_SQ if (r + c) % 2 == 0 else DARK_SQ
            p = board.piece_at(chess.square(c, 7 - r))
            if p:
                centre = (c * sq + sq // 2, r * sq + sq // 2)
                big = {chess.PAWN: 0.28, chess.KING: 0.4, chess.QUEEN: 0.38}.get(p.piece_type, 0.34)
                col = white if p.color else (35, 30, 30)
                cv2.circle(img, centre, int(sq * big), col, -1, cv2.LINE_AA)
                if outline:
                    cv2.circle(img, centre, int(sq * big), (90, 90, 90), 2, cv2.LINE_AA)
                else:                                   # a faint shading ring, as real pieces have
                    cv2.circle(img, centre, int(sq * big), tuple(int(v * 0.9) for v in col), 2, cv2.LINE_AA)
    return img


def make_video(path: str, moves: list[str], *, fps: int = 8, quiet_frames: int = 12,
               move_frames: int = 6, size=(960, 720), seed: int = 0,
               corners=((250, 640), (760, 610), (690, 120), (300, 140)), no_pause_after=(),
               start_fen: str = chess.STARTING_FEN, white=(235, 240, 245), outline: bool = True) -> np.ndarray:
    """Write a video of `moves` (UCI) from `start_fen` (default: the starting position); return the corners used
    (a1, h1, h8, a8 in frame pixels) and save them next to the video. Plies listed in
    `no_pause_after` are followed straight away by the next move (two moves, one quiet moment)."""
    rng = np.random.default_rng(seed)
    w, h = size
    corners = np.array(corners, dtype=np.float32)
    src = np.array([[0, 512], [512, 512], [512, 0], [0, 0]], dtype=np.float32)
    Hinv = cv2.getPerspectiveTransform(src, corners)
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    board = chess.Board(start_fen)

    def frame(b: chess.Board, hand_at=None) -> np.ndarray:
        bg = np.full((h, w, 3), (170, 175, 180), np.uint8)
        top = draw_board(b, white=white, outline=outline)
        warped = cv2.warpPerspective(top, Hinv, (w, h))
        mask = cv2.warpPerspective(np.full((512, 512), 255, np.uint8), Hinv, (w, h))
        img = np.where(mask[..., None] > 0, warped, bg)
        if hand_at is not None:
            cv2.ellipse(img, hand_at, (70, 45), 30, 0, 360, SKIN, -1, cv2.LINE_AA)
            cv2.line(img, hand_at, (hand_at[0] + 300, h + 50), SKIN, 60)
        img = img.astype(np.float32) * rng.uniform(0.97, 1.03) + rng.normal(0, 3, img.shape)
        return np.clip(img, 0, 255).astype(np.uint8)

    def sq_centre(s: int) -> tuple[int, int]:
        c, r = chess.square_file(s), 7 - chess.square_rank(s)
        p = cv2.perspectiveTransform(np.array([[[c * 64 + 32, r * 64 + 32]]], np.float32), Hinv)[0, 0]
        return int(p[0]), int(p[1])

    for _ in range(quiet_frames):
        out.write(frame(board))
    for u in moves:
        mv = chess.Move.from_uci(u)
        a, b = sq_centre(mv.from_square), sq_centre(mv.to_square)
        for k in range(move_frames):
            t = k / max(1, move_frames - 1)
            jitter = rng.normal(0, 12, 2)          # a real hand is never pixel-still
            out.write(frame(board, (int(a[0] + (b[0] - a[0]) * t + jitter[0]),
                                    int(a[1] + (b[1] - a[1]) * t + jitter[1]))))
        board.push(mv)
        for _ in range(0 if len(board.move_stack) in no_pause_after else quiet_frames):
            out.write(frame(board))
    out.release()
    save_corners(path, corners, 0)
    return corners
