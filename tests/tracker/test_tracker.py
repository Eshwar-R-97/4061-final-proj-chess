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


# ---- starting part-way through a game (a restarted recording) ----

def test_test_game_positions():
    from chessvision.tracker.testgame import describe, fen_after
    assert fen_after(0) == chess.STARTING_FEN
    b = chess.Board()
    for u in GAME[:20]:
        b.push_uci(u)
    assert fen_after(20) == b.fen()
    assert describe(20).startswith("after 10...") and "White to move" in describe(20)


@pytest.fixture(scope="module")
def mid_video(tmp_path_factory):
    from chessvision.tracker.testgame import fen_after
    path = str(tmp_path_factory.mktemp("v") / "mid.mp4")
    make_video(path, GAME[20:30], start_fen=fen_after(20), seed=3)
    return path


def test_tracks_from_mid_game(mid_video):
    import io
    import chess.pgn
    from chessvision.tracker.testgame import fen_after
    res = track(mid_video, Settings(use_hands=False), start_fen=fen_after(20))
    assert [m.uci for m in res.moves] == GAME[20:30]
    assert [m.ply for m in res.moves] == list(range(21, 31))           # numbered as in the game
    assert res.start_mismatch == []
    game = chess.pgn.read_game(io.StringIO(res.pgn()))                   # PGN carries the start FEN
    assert game.end().board().fen() == fen_after(30)


def test_wrong_start_position_is_flagged(mid_video):
    from chessvision.tracker.testgame import fen_after
    res = track(mid_video, Settings(use_hands=False, end_sec=3), start_fen=fen_after(18))
    assert len(res.start_mismatch) > 2


def test_start_and_end_times(synth_video):
    from chessvision.tracker.testgame import fen_after
    full = track(synth_video, Settings(use_hands=False))
    t = full.moves[11].t + 0.1                                          # just after ply 12 was read
    tail = track(synth_video, Settings(use_hands=False, start_sec=t), start_fen=fen_after(12))
    assert [m.uci for m in tail.moves] == GAME[12:24] and tail.start_t >= t
    head = track(synth_video, Settings(use_hands=False, end_sec=t))
    assert [m.uci for m in head.moves] == GAME[:12]


# ---- checking a recording against the script (scripts/check_game.py) ----

@pytest.fixture(scope="module")
def check():
    from scripts.check_game import check as run
    return lambda path: run(path, Settings(use_hands=False), 0, chess.STARTING_FEN)[0]


def test_check_finds_incomplete_video(synth_video, check):
    rep = check(synth_video)                                   # first 24 plies of the script
    assert rep["matching_plies"] == 24 and rep["incomplete"]["next_ply"] == 25


def test_check_finds_wrong_and_illegal_moves(tmp_path, check):
    legal = str(tmp_path / "legal.mp4")
    make_video(legal, GAME[:14] + ["a2a3", "c8d7"], seed=7)      # 8.a3 instead of 8.Rc1
    rep = check(legal)
    assert rep["matching_plies"] == 14
    assert rep["deviation"]["ply"] == 15 and rep["deviation"]["seen_uci"] == "a2a3"
    assert rep["deviation"]["then"] == ["Bd7"]
    illegal = str(tmp_path / "illegal.mp4")
    make_video(illegal, GAME[:14] + ["f3f5"], seed=7)          # knight f3 to f5: not a knight move
    rep = check(illegal)
    assert rep["matching_plies"] == 14 and rep["deviation"]["seen"] is None
    assert set(rep["deviation"]["squares"]) == {"f3", "f5"}
