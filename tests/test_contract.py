import pytest

from chessvision.contract import (
    EMPTY, STARTING_PLACEMENT, AnalysisResult, GameState, RecognitionResult,
    classes_to_placement, placement_to_classes, square_index, square_name, validate_placement,
)


def test_square_order():
    assert square_name(0) == "a8"
    assert square_name(7) == "h8"
    assert square_name(8) == "a7"
    assert square_name(56) == "a1"
    assert square_name(63) == "h1"
    for i in range(64):
        assert square_index(square_name(i)) == i


def test_starting_position_classes():
    c = placement_to_classes(STARTING_PLACEMENT)
    assert len(c) == 64
    assert c[0] == 7       # a8 black rook
    assert c[4] == 11      # e8 black king
    assert c[8] == 6       # a7 black pawn
    assert c[16:48] == [EMPTY] * 32
    assert c[60] == 5      # e1 white king
    assert c[63] == 1      # h1 white rook


@pytest.mark.parametrize("p", [
    STARTING_PLACEMENT,
    "8/8/8/8/8/8/8/8",
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R",
    "4k3/8/8/3Pp3/8/8/8/4K3",
    "K7/8/8/8/8/8/8/7k",
])
def test_round_trip(p):
    assert classes_to_placement(placement_to_classes(p)) == p


@pytest.mark.parametrize("bad", [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP",            # 7 ranks
    "rnbqkbnr/ppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",     # short rank
    "rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR",    # 9
    "rnbqkbnr/pppppppp/44/8/8/8/PPPPPPPP/RNBQKBNR",   # consecutive digits
    "rnbqkbnr/pppppppx/8/8/8/8/PPPPPPPP/RNBQKBNR",    # bad char
    STARTING_PLACEMENT + " w KQkq - 0 1",             # full FEN
])
def test_validate_rejects(bad):
    with pytest.raises(ValueError):
        validate_placement(bad)


def test_classes_to_placement_rejects():
    with pytest.raises(ValueError):
        classes_to_placement([EMPTY] * 63)
    with pytest.raises(ValueError):
        classes_to_placement([13] + [EMPTY] * 63)


def test_game_state():
    assert GameState.parse("white", "qK", "E3") == GameState("w", "Kq", "e3")
    assert GameState.parse("b") == GameState("b", "-", "-")
    for args in [("x",), ("w", "KX"), ("w", "-", "e4"), ("w", "-", "i3")]:
        with pytest.raises(ValueError):
            GameState.parse(*args)


def _probs(placement):
    rows = []
    for c in placement_to_classes(placement):
        row = [0.0] * 13
        row[c] = 1.0
        rows.append(row)
    return rows


def test_recognition_json_round_trip():
    r = RecognitionResult(image="x.jpg", placement=STARTING_PLACEMENT,
                          probs=_probs(STARTING_PLACEMENT), crop_box=[0, 0, 10, 10])
    r2 = RecognitionResult.from_json(r.to_json())
    assert r2 == r
    with pytest.raises(ValueError):
        RecognitionResult(image="x", placement=STARTING_PLACEMENT, probs=[[1.0] * 13] * 63)


def test_analysis_json_round_trip():
    a = AnalysisResult(fen=STARTING_PLACEMENT + " w KQkq - 0 1", valid=True,
                       best_move_uci="e2e4", best_move_san="e4", score={"cp": 30},
                       depth=18, engine="Stockfish")
    assert AnalysisResult.from_json(a.to_json()) == a
