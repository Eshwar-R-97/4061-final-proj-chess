"""Fetch a small ChessReD test-split sample without downloading the 24.5 GB archive.

The 4TU server supports HTTP range requests, so the zip's central directory and the chosen
members are read directly over the network.

Writes:
  data/sample/images/<file_name>.jpg     (gitignored; ChessReD is CC BY-NC-SA 4.0)
  data/sample/labels.csv                 image,placement,game_id,move_id

Usage: python -m scripts.fetch_chessred_sample [--n 20] [--seed 0]
"""
import argparse
import csv
import io
import json
import random
import zipfile
from pathlib import Path

import requests

from chessvision.contract import EMPTY, classes_to_placement, square_index

ANNOTATIONS_URL = ("https://data.4tu.nl/file/99b5c721-280b-450b-b058-b2900b69a90f/"
                   "3cae6364-daca-4967-b426-1e4b68cdb64c")
IMAGES_ZIP_URL = ("https://data.4tu.nl/file/99b5c721-280b-450b-b058-b2900b69a90f/"
                  "6329e969-616e-48e3-b893-a0379d1c15ba")
CACHE = Path("results/cache")
OUT = Path("data/sample")


class HTTPRangeFile(io.RawIOBase):
    """Read-only, seekable file over HTTP range requests."""

    def __init__(self, url: str, session: requests.Session):
        self.url, self.s, self.pos = url, session, 0
        head = self.s.head(url, allow_redirects=True, timeout=60)
        head.raise_for_status()
        self.url = head.url
        self.size = int(head.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence]
        self.pos = max(0, base + offset)
        return self.pos

    def readinto(self, b):
        if self.pos >= self.size:
            return 0
        end = min(self.pos + len(b), self.size) - 1
        r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{end}"}, timeout=120)
        if r.status_code != 206:
            raise IOError(f"range request failed: HTTP {r.status_code}")
        n = len(r.content)
        b[:n] = r.content
        self.pos += n
        return n


def load_annotations(session: requests.Session) -> dict:
    path = CACHE / "chessred_annotations.json"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print("downloading annotations.json (~22 MB)")
        r = session.get(ANNOTATIONS_URL, timeout=300)
        r.raise_for_status()
        path.write_bytes(r.content)
    return json.loads(path.read_text())


def placements_by_image(ann: dict) -> dict[int, str]:
    boards: dict[int, list[int]] = {}
    for p in ann["annotations"]["pieces"]:
        b = boards.setdefault(p["image_id"], [EMPTY] * 64)
        b[square_index(p["chessboard_position"])] = p["category_id"]
    return {img_id: classes_to_placement(b) for img_id, b in boards.items()}


def choose(ann: dict, n: int, seed: int) -> list[dict]:
    """n test images spread across games: round-robin over shuffled games."""
    test_ids = set(ann["splits"]["test"]["image_ids"])
    by_game: dict[int, list[dict]] = {}
    for img in ann["images"]:
        if img["id"] in test_ids:
            by_game.setdefault(img["game_id"], []).append(img)
    rng = random.Random(seed)
    games = sorted(by_game)
    rng.shuffle(games)
    for g in games:
        rng.shuffle(by_game[g])
    picked: list[dict] = []
    while len(picked) < n and any(by_game.values()):
        for g in games:
            if by_game[g] and len(picked) < n:
                picked.append(by_game[g].pop())
    return picked


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    session = requests.Session()
    ann = load_annotations(session)
    placements = placements_by_image(ann)
    picked = choose(ann, args.n, args.seed)

    (OUT / "images").mkdir(parents=True, exist_ok=True)
    print("reading zip central directory over HTTP")
    raw = HTTPRangeFile(IMAGES_ZIP_URL, session)
    zf = zipfile.ZipFile(io.BufferedReader(raw, buffer_size=4 << 20))
    members = {Path(name).name: name for name in zf.namelist() if name.lower().endswith(".jpg")}

    rows = []
    for img in picked:
        dest = OUT / "images" / img["file_name"]
        if not dest.exists():
            member = members.get(img["file_name"])
            if member is None:
                print(f"  missing in zip: {img['file_name']}")
                continue
            dest.write_bytes(zf.read(member))
            print(f"  {img['file_name']}  ({dest.stat().st_size // 1024} KB)")
        rows.append({"image": str(dest), "placement": placements.get(img["id"], "8/8/8/8/8/8/8/8"),
                     "game_id": img["game_id"], "move_id": img["move_id"]})

    with open(OUT / "labels.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["image", "placement", "game_id", "move_id"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} images and {OUT / 'labels.csv'}")


if __name__ == "__main__":
    main()
