import csv

import chess
import numpy as np
import pytest

from chessvision.tracker import Settings, track
from chessvision.tracker.evidence import BLACK, EMPTY, WHITE, states_of
from chessvision.tracker.geometry import homography, square_rois
from chessvision.tracker.matcher import decide
from chessvision.tracker.synth import make_video

GAME = [r["uci"] for r in csv.DictReader(open("data/game/moves.csv"))]


def evidence_for(board: chess.Board, moves: list[str], noise=0.0, seed=0):
    """Perfect-ish evidence: states after `moves`, change where the state changed."""
    rng = np.random.default_rng(seed)
    before = states_of(board)
    b = board.copy()
    for u in moves:
        b.push_uci(u)
    after = states_of(b)
    log_state = np.full((64, 3), np.log(0.05))
    log_state[np.arange(64), after] = np.log(0.9)
    p = np.where(after != before, 0.95, 0.03) + rng.normal(0, noise, 64)
    return log_state, np.clip(p, 0, 1)


def test_states_and_geometry():
    s = states_of(chess.Board())
    assert (s[:16] == BLACK).all() and (s[48:] == WHITE).all() and (s[16:48] == EMPTY).all()
    H = homography(np.array([[0, 512], [512, 512], [512, 0], [0, 0]], np.float32))
    assert np.allclose(H, np.eye(3), atol=1e-6)
    assert square_rois()[0] == (13, 51, 13, 51)


@pytest.mark.parametrize("ply", [9, 20, 32, 62])     # O-O (black), O-O, exf6 e.p., e8=Q+
def test_matcher_special_moves(ply):
    board = chess.Board()
    for u in GAME[:ply]:
        board.push_uci(u)
    log_state, p = evidence_for(board, [GAME[ply]], noise=0.05)
    d = decide(board, log_state, p)
    assert [m.uci() for m in d.moves] == [GAME[ply]]


def test_matcher_ambiguous_capture_uses_colour():
    # 15...Ndxe5: knights on c6 and d7 can both take e5; occupancy alone can't tell which
    board = chess.Board()
    for u in GAME[:29]:
        board.push_uci(u)
    assert GAME[29] == "d7e5"
    log_state, p = evidence_for(board, ["d7e5"])
    assert [m.uci() for m in decide(board, log_state, p).moves] == ["d7e5"]


def test_matcher_no_move_and_two_moves():
    board = chess.Board()
    log_state, p = evidence_for(board, [])
    assert decide(board, log_state, p).moves == []
    log_state, p = evidence_for(board, GAME[:2])
    assert [m.uci() for m in decide(board, log_state, p).moves] == GAME[:2]


@pytest.fixture(scope="module")
def synth_video(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("v") / "synth.mp4")
    make_video(path, GAME[:24])
    return path


def test_tracks_synthetic_video(synth_video):
    res = track(synth_video, Settings(use_hands=False))
    assert [m.uci for m in res.moves] == GAME[:24]
    assert res.start_t is not None


def test_oracle_mode_marks_correct(synth_video):
    res = track(synth_video, Settings(use_hands=False), truth=GAME)
    assert all(m.correct for m in res.moves) and len(res.moves) == 24
