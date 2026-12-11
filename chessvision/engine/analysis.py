"""Build a position from a placement + GameState, check it, and ask Stockfish for a move.

Engine settings are fixed (README 5.6) so the same position always gives the same move:
Threads=1, Hash=64, fixed depth, and the hash cleared before every position.
"""
from __future__ import annotations

import atexit
import os
import shutil
import threading

import chess
import chess.engine

from chessvision.contract import AnalysisResult, GameState, validate_placement

DEFAULT_DEPTH = 18
HASH_MB = 64

STATUS_TEXT = {
    chess.STATUS_NO_WHITE_KING: "no white king",
    chess.STATUS_NO_BLACK_KING: "no black king",
    chess.STATUS_TOO_MANY_KINGS: "too many kings",
    chess.STATUS_TOO_MANY_WHITE_PAWNS: "more than 8 white pawns",
    chess.STATUS_TOO_MANY_BLACK_PAWNS: "more than 8 black pawns",
    chess.STATUS_PAWNS_ON_BACKRANK: "pawn on first or eighth rank",
    chess.STATUS_TOO_MANY_WHITE_PIECES: "more than 16 white pieces",
    chess.STATUS_TOO_MANY_BLACK_PIECES: "more than 16 black pieces",
    chess.STATUS_BAD_CASTLING_RIGHTS: "castling rights inconsistent with king/rook placement",
    chess.STATUS_INVALID_EP_SQUARE: "en passant square inconsistent with the board",
    chess.STATUS_OPPOSITE_CHECK: "side not to move is in check",
    chess.STATUS_EMPTY: "empty board",
    chess.STATUS_TOO_MANY_CHECKERS: "impossible number of checking pieces",
    chess.STATUS_IMPOSSIBLE_CHECK: "impossible check",
}


def find_stockfish() -> str:
    path = os.environ.get("STOCKFISH_PATH") or shutil.which("stockfish")
    if not path:
        raise FileNotFoundError("Stockfish not found: install it (brew install stockfish) "
                                "or set STOCKFISH_PATH")
    return path


class Engine:
    """Thin deterministic wrapper around a Stockfish process."""

    def __init__(self, path: str | None = None):
        self._engine = chess.engine.SimpleEngine.popen_uci(path or find_stockfish())
        self._engine.configure({"Threads": 1, "Hash": HASH_MB})
        self.name = self._engine.id.get("name", "Stockfish")

    def play(self, board: chess.Board, depth: int) -> tuple[chess.Move, dict | None]:
        # A fresh `game` object makes python-chess send ucinewgame, which clears the hash.
        res = self._engine.play(board, chess.engine.Limit(depth=depth), game=object(),
                                info=chess.engine.INFO_SCORE)
        return res.move, score_to_dict(res.info.get("score"))

    def close(self) -> None:
        try:
            self._engine.quit()
        except chess.engine.EngineTerminatedError:
            pass


def score_to_dict(score: chess.engine.PovScore | None) -> dict | None:
    if score is None:
        return None
    rel = score.relative
    if rel.is_mate():
        return {"mate": rel.mate()}
    return {"cp": rel.score()}


_ENGINE: Engine | None = None


def close_engine() -> None:
    global _ENGINE
    if _ENGINE is not None:
        _ENGINE.close()
        _ENGINE = None


def get_engine() -> Engine:
    """Shared engine process, started on first use.

    python-chess talks to the engine from a non-daemon thread, and Python joins those threads
    *before* running atexit handlers, so a plain atexit.register would hang at exit. The
    threading-level hook runs before that join.
    """
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Engine()
        register = getattr(threading, "_register_atexit", atexit.register)
        register(close_engine)
    return _ENGINE


START_COUNTS = {chess.QUEEN: 1, chess.ROOK: 2, chess.BISHOP: 2, chess.KNIGHT: 2}


def material_problems(board: chess.Board) -> list[str]:
    """Pieces beyond the starting set must come from promotions, so pawns + extras <= 8.

    python-chess does not check this; Stockfish 19 refuses such positions outright.
    """
    out = []
    for color, name in ((chess.WHITE, "White"), (chess.BLACK, "Black")):
        extras = sum(max(0, len(board.pieces(pt, color)) - n) for pt, n in START_COUNTS.items())
        pawns = len(board.pieces(chess.PAWN, color))
        if extras and pawns + extras > 8:
            out.append(f"impossible material for {name}: {pawns} pawns plus {extras} promoted piece(s)")
    return out


def build_board(placement: str, state: GameState) -> tuple[chess.Board, list[str]]:
    """Placement + game state -> board and the list of reasons it is not a valid position."""
    board = chess.Board(placement + " w - - 0 1")
    board.turn = state.turn == "w"
    board.set_castling_fen(state.castling)
    board.ep_square = None if state.ep == "-" else chess.parse_square(state.ep)

    problems: list[str] = []
    status = board.status()
    problems += [text for flag, text in STATUS_TEXT.items() if status & flag]
    if status != chess.STATUS_VALID and not problems:
        problems.append(f"invalid position (python-chess status {int(status)})")
    problems += material_problems(board)
    if not problems:
        if board.is_checkmate():
            problems.append("position is checkmate")
        elif board.is_stalemate():
            problems.append("position is stalemate")
    return board, problems


def full_fen(placement: str, state: GameState) -> str:
    return f"{placement} {state.turn} {state.castling} {state.ep} 0 1"


def analyze(placement: str, state: GameState, *, depth: int = DEFAULT_DEPTH,
            engine: Engine | None = None) -> AnalysisResult:
    """Check the position and, if valid, return Stockfish's best move."""
    try:
        validate_placement(placement)
    except ValueError as e:
        return AnalysisResult(fen=str(placement), valid=False, problems=[f"malformed placement: {e}"],
                              depth=depth)
    if not isinstance(state, GameState):
        try:
            state = GameState.parse(*state)
        except (TypeError, ValueError) as e:
            return AnalysisResult(fen=placement, valid=False, problems=[f"bad game state: {e}"],
                                  depth=depth)

    board, problems = build_board(placement, state)
    fen = full_fen(placement, state)
    if problems:
        return AnalysisResult(fen=fen, valid=False, problems=problems, depth=depth)

    eng = engine or get_engine()
    try:
        move, score = eng.play(board, depth)
    except (chess.engine.EngineTerminatedError, chess.engine.EngineError) as e:
        # Stockfish exits on positions it considers impossible; restart it for the next call.
        if engine is None:
            close_engine()
        return AnalysisResult(fen=fen, valid=False, problems=[f"engine rejected the position ({e})"],
                              depth=depth, engine=eng.name)
    return AnalysisResult(fen=fen, valid=True, problems=[], best_move_uci=move.uci(),
                          best_move_san=board.san(move), score=score, depth=depth,
                          engine=eng.name)
