import csv
import shutil

import pytest

from chessvision.contract import STARTING_PLACEMENT, RecognitionResult, placement_to_classes
from chessvision.engine.metrics import mcnemar_exact, wilson
from scripts.evaluate import evaluate

needs_stockfish = pytest.mark.skipif(shutil.which("stockfish") is None, reason="stockfish not installed")

END = "6k1/5ppp/8/8/8/8/8/R5K1"   # white mates with Ra8


def test_wilson_and_mcnemar():
    lo, hi = wilson(0, 25)
    assert lo == 0 and abs(hi - 0.1332) < 1e-3
    lo, hi = wilson(25, 25)
    assert hi == 1 and abs(lo - 0.8668) < 1e-3
    assert mcnemar_exact(0, 0) == 1.0
    assert abs(mcnemar_exact(12, 0) - 2 * 0.5 ** 12) < 1e-9


def _write(rec_dir, angle, pid, placement):
    probs = []
    for c in placement_to_classes(placement):
        row = [0.0] * 13
        row[c] = 1.0
        probs.append(row)
    (rec_dir / angle).mkdir(parents=True, exist_ok=True)
    (rec_dir / angle / f"{pid}.json").write_text(
        RecognitionResult(image="x", placement=placement, probs=probs).to_json())


@needs_stockfish
def test_evaluate_fixture(tmp_path):
    positions = [
        {"position_id": "P01", "split": "test", "placement": STARTING_PLACEMENT, "turn": "w",
         "castling": "KQkq", "ep": "-"},
        {"position_id": "P02", "split": "test", "placement": END, "turn": "w", "castling": "-", "ep": "-"},
    ]
    rec = tmp_path / "rec"
    # overhead: both exact
    _write(rec, "overhead", "P01", STARTING_PLACEMENT)
    _write(rec, "overhead", "P02", END)
    # tilt: both have the h7 pawn read as a bishop (1 wrong each, still valid, mate still on)
    _write(rec, "tilt", "P01", "rnbqkbnr/pppppppb/8/8/8/8/PPPPPPPP/RNBQKBNR")
    _write(rec, "tilt", "P02", "6k1/5ppb/8/8/8/8/8/R5K1")
    # low: P01 missing file; P02 white king read as empty -> invalid
    _write(rec, "low", "P02", "6k1/5ppp/8/8/8/8/8/R7")

    out = tmp_path / "eval"
    res = evaluate(positions, rec, out, depth=8)
    rows = {(r["angle"], r["position_id"]): r for r in res["per_photo"]}

    assert rows[("overhead", "P01")]["all_64_correct"] and rows[("overhead", "P01")]["move_agrees"]
    assert rows[("overhead", "P02")]["ref_move"] == "a1a8" and rows[("overhead", "P02")]["move_agrees"]

    t1 = rows[("tilt", "P01")]
    assert t1["n_wrong_squares"] == 1 and t1["occupied_correct"] == 31 and t1["empty_correct"] == 32
    assert t1["pred_valid"] and not t1["all_64_correct"]
    t2 = rows[("tilt", "P02")]
    assert t2["n_wrong_squares"] == 1 and t2["occupied_correct"] == 5 and t2["occupied_total"] == 6
    assert t2["pred_move"] == "a1a8" and t2["move_agrees"]       # move survives the error

    l1 = rows[("low", "P01")]
    assert l1["pred_problems"] == "missing recognition result" and not l1["move_agrees"]
    assert l1["occupied_correct"] == 0 and l1["empty_correct"] == 0
    l2 = rows[("low", "P02")]
    assert not l2["pred_valid"] and "no white king" in l2["pred_problems"] and not l2["move_agrees"]

    summary = {s["angle"]: s for s in res["summary"]}
    assert summary["overhead"]["all_correct"] == 2 and summary["overhead"]["move_agree"] == 2
    assert summary["tilt"]["all_correct"] == 0
    assert summary["tilt"]["move_agree"] == sum(rows[("tilt", p)]["move_agrees"] for p in ("P01", "P02"))
    assert summary["low"]["n_invalid"] == 2 and summary["low"]["move_agree"] == 0
    assert summary["tilt"]["occupied_acc"] == round(36 / 38, 4)

    conf = list(csv.reader(open(out / "confusion_tilt.csv")))
    assert conf[1 + 6][1 + 9] == "2"          # black pawn read as black bishop, twice
    sq = [r for r in csv.DictReader(open(out / "square_errors.csv")) if r["angle"] == "tilt" and r["n_wrong"] != "0"]
    assert sorted(r["square_name"] for r in sq) == ["h7"]
    assert sq[0]["n_wrong"] == "2"
    mc = {(r["angle_a"], r["angle_b"], r["metric"]): r for r in csv.DictReader(open(out / "mcnemar.csv"))}
    assert mc[("overhead", "low", "move_agrees")]["b"] == "2"
    assert not (out / "SIMULATED").exists()
