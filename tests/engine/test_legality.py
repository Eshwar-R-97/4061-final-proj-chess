import csv

import chess
import chess.pgn
import pytest

from chessvision.contract import GameState
from chessvision.engine import (build_board, orientation_hints, orientation_warning,
                                reachability_problems, rotate_placement)

REAL = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"


def problems(placement, turn="w"):
    return build_board(placement, GameState(turn))[1]


def test_trapped_bishop_counts_as_promoted():
    # b2 and d2 never moved, so the c1 bishop never left; a dark bishop on e3 must be promoted,
    # which 8 pawns cannot explain
    p = problems("rnbqkbnr/pppppppp/8/8/4P3/4B3/PPPP1PPP/RN1QKBNR")
    assert "impossible material for White: 8 pawns plus 1 promoted piece(s)" in p
    # same bishop with the d-pawn moved is fine
    assert problems("rnbqkbnr/pppppppp/8/8/3PP3/4B3/PPP2PPP/RN1QKBNR") == []


def test_doubled_pawns_need_a_capture():
    # d3 + d2: one pawn came from another file, but no Black piece is missing
    p = problems("rnbqkbnr/pppppppp/8/8/8/3P4/PPPP1PPP/RNBQKBNR")
    assert any("needs at least 1 pawn captures but only 0 Black pieces are missing" in x for x in p)
    # with a Black piece gone it is possible
    assert problems("r1bqkbnr/pppppppp/8/8/8/3P4/PPPP1PPP/RNBQKBNR") == []


def test_pawn_cannot_reach_file():
    # a3 would have to come from c2 (two files) after a single step forward
    p = problems("rnbqkbnr/pppppppp/8/8/8/P7/PP1PPPPP/RNBQKBNR")
    assert "impossible pawn structure for White: pawns cannot have reached these files" in p


def test_upside_down_board_is_invalid_with_hint():
    flipped = rotate_placement(REAL, 2)
    p = problems(flipped)
    assert any("passed through each other" in x for x in p)
    assert any(x.startswith("hint:") and "180" in x and x.endswith(REAL) for x in p)


@pytest.mark.parametrize("q,undo", [(1, "anticlockwise"), (3, "clockwise")])
def test_sideways_board_hint(q, undo):
    p = problems(rotate_placement(REAL, q))
    hint = [x for x in p if x.startswith("hint:")]
    assert len(hint) == 1 and f"90° {undo}" in hint[0] and hint[0].endswith(REAL)


def test_rotation_roundtrip():
    for q in range(4):
        assert rotate_placement(rotate_placement(REAL, q), (4 - q) % 4) == REAL
    assert rotate_placement(REAL, 2) == "/".join(r[::-1] for r in REAL.split("/")[::-1])


def test_no_hints_on_valid_board():
    assert problems(REAL) == [] and orientation_hints(REAL, "w") == []


def test_orientation_warning():
    assert orientation_warning(REAL, "w") is None
    w = orientation_warning("4k3/8/3P4/8/8/2p5/8/4K3", "w")
    assert w and "Black's side" in w and w.endswith("3K4/8/5p2/8/8/4P3/8/3k4")


def test_never_flags_real_games():
    """Every rule is a necessary condition: no position from a real game may fail one."""
    n = 0
    with open("data/capture/source_games.pgn") as f:
        while (game := chess.pgn.read_game(f)):
            board = game.board()
            for move in game.mainline_moves():
                board.push(move)
                assert reachability_problems(board) == [], board.fen()
                n += 1
    assert n > 10000


def test_sample_and_selected_positions_pass():
    for row in csv.DictReader(open("data/sample/labels.csv")):
        assert reachability_problems(chess.Board(row["placement"] + " w - - 0 1")) == [], row["image"]
    for row in csv.DictReader(open("data/positions.csv")):
        state = GameState.parse(row["turn"], row["castling"], row["ep"])
        assert build_board(row["placement"], state)[1] == [], row["position_id"]
