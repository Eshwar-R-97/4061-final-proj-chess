import shutil

import chess
import pytest

from chessvision.contract import STARTING_PLACEMENT, AnalysisResult, GameState
from chessvision.engine import analyze, build_board, render_svg

needs_stockfish = pytest.mark.skipif(shutil.which("stockfish") is None, reason="stockfish not installed")


def problems(placement, *state):
    return build_board(placement, GameState.parse(*state))[1]


def test_start_is_valid():
    assert problems(STARTING_PLACEMENT, "w", "KQkq") == []


@pytest.mark.parametrize("placement,state,expect", [
    ("rnbq1bnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", ("w",), "no black king"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQ1BNR", ("w",), "no white king"),
    ("Pnbqkbnr/1ppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", ("w",), "pawn on first or eighth rank"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQ1BNR".replace("RNBQ1BNR", "RNBQKBN1"), ("w", "KQkq"),
     "castling rights inconsistent with king/rook placement"),
    ("4k3/8/8/8/8/8/8/4K2R", ("w", "-", "e6"), "en passant square inconsistent with the board"),
    ("4k3/4Q3/8/8/8/8/8/4K3", ("w",), "side not to move is in check"),
    ("4k3/8/8/8/8/8/8/4K3", ("w", "-", "-"), None),
])
def test_problems(placement, state, expect):
    p = problems(placement, *state)
    if expect is None:
        assert p == []
    else:
        assert expect in p


def test_terminal_positions():
    assert problems("7k/6Q1/6K1/8/8/8/8/8", "b") == ["position is checkmate"]
    assert problems("7k/8/6QK/8/8/8/8/8", "b") == ["position is stalemate"]


def test_malformed_placement():
    r = analyze("8/8/8", GameState("w"))
    assert not r.valid and r.problems[0].startswith("malformed placement")
    assert r.best_move_uci is None


@needs_stockfish
def test_mate_in_one_found():
    r = analyze("6k1/5ppp/8/8/8/8/8/R5K1", GameState("w"), depth=10)
    assert r.valid and r.best_move_uci == "a1a8" and r.best_move_san == "Ra8#"
    assert r.score == {"mate": 1}
    assert "Stockfish" in r.engine
    assert AnalysisResult.from_json(r.to_json()) == r


@needs_stockfish
def test_deterministic():
    placement = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"
    a = analyze(placement, GameState("w", "KQkq"), depth=12)
    b = analyze(placement, GameState("w", "KQkq"), depth=12)
    assert a == b


@needs_stockfish
def test_en_passant_move_is_legal():
    r = analyze("4k3/8/8/3Pp3/8/8/8/4K3", GameState("w", "-", "e6"), depth=8)
    assert r.valid
    assert chess.Move.from_uci(r.best_move_uci) in chess.Board(r.fen).legal_moves


def test_render_svg_invalid_shows_problems():
    r = AnalysisResult(fen="8/8/8/8/8/8/8/8 w - - 0 1", valid=False, problems=["no white king"])
    svg = render_svg(r, highlight=["e4"], caption=["extra"])
    assert "INVALID POSITION" in svg and "no white king" in svg and "extra" in svg


def test_render_svg_valid_has_arrow():
    r = AnalysisResult(fen=STARTING_PLACEMENT + " w KQkq - 0 1", valid=True, best_move_uci="e2e4",
                       best_move_san="e4", score={"cp": 30}, depth=18, engine="Stockfish")
    svg = render_svg(r)
    assert "arrow" in svg and "Best: e4" in svg


def test_impossible_material():
    # 8 white pawns plus a third rook needs a promotion that could not have happened
    p = problems("2Rqrnk1/p3bp2/2p2pp1/1pPb3p/3P1B2/2Nb1P2/PPQ2PPP/1K1R3R", "b")
    assert p == ["impossible material for White: 8 pawns plus 1 promoted piece(s)"]
    # 7 pawns plus a second queen is fine
    assert problems("4k3/8/8/8/8/8/PPPPPPP1/QQ2K3", "w") == []
