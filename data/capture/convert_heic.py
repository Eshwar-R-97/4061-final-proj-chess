"""Convert the shoot's iPhone HEIC photos to JPEG, named the way the pipeline expects.

Input:  data/capture/raw_heic/{n}{angle}.HEIC, n = 1..30, angle = top | tilt | slant
        (how the photos were named on the phone)
Output: data/photos/{overhead|tilt|low}/P{nn}.jpg   (README section 6; gitignored)
        data/capture/manifest.csv                     (which HEIC became which JPEG)

Angle names: top → overhead (straight down), tilt → tilt (~35°), slant → low (~65°, player's eye).

JPEG, not PNG or PDF: the model reads JPEG, HEIC is already compressed so PNG would only be
~5× bigger with nothing gained, and PDF is not an image format the model can read. Quality 95,
full resolution, EXIF (incl. orientation) kept. Uses macOS `sips`, or pillow-heif if installed.

Checks: every position 1..30 has all three angles, nothing else in the folder, shorter side
>= 2000 px. Existing JPEGs are skipped unless --force.

Usage (from the repo root):
  python data/capture/convert_heic.py [--src data/capture/raw_heic] [--dest data/photos] [--force]
"""
from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
import sys
from pathlib import Path

ANGLES = {"top": "overhead", "tilt": "tilt", "slant": "low"}
NAME = re.compile(r"(\d+)(top|tilt|slant)\.heic", re.IGNORECASE)
N_POSITIONS = 30
MIN_SIDE = 2000
QUALITY = 95


def convert(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("sips"):
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(QUALITY),
                        str(src), "--out", str(dst)], check=True, capture_output=True)
        return
    from PIL import Image
    from pillow_heif import register_heif_opener  # pip install pillow-heif (non-macOS)
    register_heif_opener()
    with Image.open(src) as im:
        im.save(dst, "JPEG", quality=QUALITY, exif=im.info.get("exif", b""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="data/capture/raw_heic")
    ap.add_argument("--dest", default="data/photos")
    ap.add_argument("--manifest", default="data/capture/manifest.csv")
    ap.add_argument("--force", action="store_true", help="re-convert existing JPEGs")
    args = ap.parse_args()

    src_dir = Path(args.src)
    files = sorted(p for p in src_dir.iterdir() if not p.name.startswith("."))
    jobs, problems = {}, []
    for p in files:
        m = NAME.fullmatch(p.name)
        if not m:
            problems.append(f"unexpected file {p.name}")
            continue
        n, angle = int(m[1]), ANGLES[m[2].lower()]
        if not 1 <= n <= N_POSITIONS:
            problems.append(f"{p.name}: position {n} out of range 1..{N_POSITIONS}")
            continue
        if (n, angle) in jobs:
            problems.append(f"{p.name}: duplicate of {jobs[(n, angle)].name}")
        jobs[(n, angle)] = p
    for n in range(1, N_POSITIONS + 1):
        for raw, angle in ANGLES.items():
            if (n, angle) not in jobs:
                problems.append(f"missing {n}{raw}.HEIC (P{n:02d} {angle})")

    rows, done = [], 0
    for (n, angle), src in sorted(jobs.items()):
        dst = Path(args.dest, angle, f"P{n:02d}.jpg")
        if args.force or not dst.exists():
            convert(src, dst)
            done += 1
        from PIL import Image
        with Image.open(dst) as im:
            w, h = im.size
        if min(w, h) < MIN_SIDE:
            problems.append(f"{dst}: {w}×{h}, shorter side below {MIN_SIDE} px")
        rows.append({"original_filename": src.name, "position_id": f"P{n:02d}", "angle": angle,
                     "photo": dst.as_posix(), "width": w, "height": h})
        print(f"{src.name:>16} → {dst}  ({w}×{h})", flush=True)

    with open(args.manifest, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["original_filename"])
        w.writeheader()
        w.writerows(rows)
    print(f"\n{done} converted, {len(rows) - done} already there; manifest: {args.manifest}")
    for p in problems:
        print("PROBLEM:", p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
