"""Choose the legal move that best explains the per-square evidence.

For a candidate move, the board after it gives the expected state (empty / white / black) of
every square, and the set of squares whose state changes. The score adds, over all 64 squares,
  alpha · log P(observed state = expected state)          (occupancy classifier)
  beta  · log P(changed) if the square should change, else log P(unchanged)
The "no move" hypothesis (board unchanged) competes with every legal move, and when no single
move explains the changes, two-move sequences are tried (a move played too quickly to pause).
Captures, castling, en passant and promotion need no special cases: their changed squares
follow from the board after the move.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import chess
import numpy as np

from .evidence import states_of

CLIP = (0.02, 0.98)


@dataclass
class Candidate:
    moves: list[chess.Move]
    score: float
    expected: np.ndarray = field(repr=False)


@dataclass
class Decision:
    moves: list[chess.Move]          # [] = no move
    score: float
    null_score: float
    margin: float                    # best minus second-best hypothesis
    n_candidates: int
    second: list[chess.Move]
    residual: int = 0                # changed squares the decision does not explain, and vice versa

    @property
    def gain(self) -> float:
        return self.score - self.null_score


def residual(expected: np.ndarray, before: np.ndarray, p_change: np.ndarray) -> int:
    changed = expected != before
    return int(((p_change > 0.5) & ~changed).sum() + ((p_change < 0.5) & changed).sum())


def _score(expected: np.ndarray, before: np.ndarray, log_state: np.ndarray, p_change: np.ndarray,
           alpha: float, beta: float) -> float:
    p = np.clip(p_change, *CLIP)
    changed = expected != before
    s_state = log_state[np.arange(64), expected].sum()
    s_change = np.where(changed, np.log(p), np.log(1 - p)).sum()
    return alpha * s_state + beta * s_change


def decide(board: chess.Board, log_state: np.ndarray, p_change: np.ndarray, *,
           alpha: float = 1.0, beta: float = 1.0, min_gain: float = 4.0,
           two_ply: bool = True) -> Decision:
    before = states_of(board)
    score = lambda exp: _score(exp, before, log_state, p_change, alpha, beta)
    cands = [Candidate([], score(before), before)]
    for m in board.legal_moves:
        board.push(m)
        exp = states_of(board)
        board.pop()
        # All four promotions look identical to occupancy and colour: prefer the queen.
        under = 0.5 if m.promotion and m.promotion != chess.QUEEN else 0.0
        cands.append(Candidate([m], score(exp) - under, exp))
    cands.sort(key=lambda c: -c.score)
    null = next(c for c in cands if not c.moves)

    # Two moves between quiet moments: search every legal pair when the best single hypothesis
    # leaves some change unexplained (e.g. 7.cxd5 exd5 in one go leaves d5 black again).
    if two_ply and residual(cands[0].expected, before, p_change) > 0 and (p_change > 0.5).sum() >= 2:
        for m1 in list(board.legal_moves):
            board.push(m1)
            for m2 in board.legal_moves:
                board.push(m2)
                exp = states_of(board)
                board.pop()
                cands.append(Candidate([m1, m2], score(exp) - 2.0, exp))   # small prior against pairs
            board.pop()
        cands.sort(key=lambda c: -c.score)

    best, second = cands[0], cands[1]
    if best.moves and best.score - null.score < min_gain:
        best, second = null, cands[0]
    return Decision(best.moves, best.score, null.score, best.score - second.score, len(cands),
                    second.moves, residual(best.expected, before, p_change))
