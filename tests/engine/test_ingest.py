import csv
import sys

from PIL import Image

from scripts import ingest_photos


def _setup(tmp_path, n_positions=2, size=(2800, 2100), drop=None):
    pos = tmp_path / "positions.csv"
    with open(pos, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["position_id", "split", "placement", "turn", "castling", "ep", "source"])
        for i in range(1, n_positions + 1):
            w.writerow([f"P{i:02d}", "dev", "8/8/8/8/8/8/8/8", "w", "-", "-", "x"])
    src = tmp_path / "phone"
    src.mkdir()
    k = 0
    for i in range(n_positions):
        for shot in ingest_photos.SHOT_ORDER:
            k += 1
            if drop == k:
                continue
            Image.new("RGB", size, (i * 40, 0, 0)).save(src / f"IMG_{k:04d}.jpg")
    return pos, src


def _run(monkeypatch, tmp_path, pos, src, *extra):
    argv = ["ingest", str(src), "--positions", str(pos), "--dest", str(tmp_path / "photos"),
            "--manifest", str(tmp_path / "manifest.csv"), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    return ingest_photos.main()


def test_ingest_in_order(tmp_path, monkeypatch):
    pos, src = _setup(tmp_path)
    assert _run(monkeypatch, tmp_path, pos, src) == 0
    for pid in ("P01", "P02"):
        for angle in ingest_photos.ANGLES:
            assert (tmp_path / "photos" / angle / f"{pid}.jpg").exists()
    rows = list(csv.DictReader(open(tmp_path / "manifest.csv")))
    assert len(rows) == 6
    assert rows[0]["original_filename"] == "IMG_0002.jpg" and rows[0]["angle"] == "overhead"
    # second run refuses to overwrite
    assert _run(monkeypatch, tmp_path, pos, src) == 1
    assert _run(monkeypatch, tmp_path, pos, src, "--force") == 0


def test_ingest_reports_missing_and_small(tmp_path, monkeypatch, capsys):
    pos, src = _setup(tmp_path, size=(1200, 900), drop=8)
    assert _run(monkeypatch, tmp_path, pos, src) == 1
    err = capsys.readouterr().err
    assert "only 1200x900" in err and "missing" in err


def test_ingest_with_map(tmp_path, monkeypatch):
    pos, src = _setup(tmp_path, n_positions=1)
    m = tmp_path / "map.csv"
    m.write_text("original_filename,position_id,angle\n"
                 "IMG_0001.jpg,P01,low\nIMG_0002.jpg,P01,tilt\nIMG_0003.jpg,P01,overhead\nIMG_0004.jpg,P01,sheet\n")
    assert _run(monkeypatch, tmp_path, pos, src, "--map", str(m)) == 0
    rows = {r["angle"]: r["original_filename"] for r in csv.DictReader(open(tmp_path / "manifest.csv"))}
    assert rows == {"overhead": "IMG_0003.jpg", "tilt": "IMG_0002.jpg", "low": "IMG_0001.jpg"}
