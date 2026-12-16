"""Convert the iPhone recordings in data/capture/videos/ from .mov to .mp4 (H.264, at most 1080p).

Usage (from the repo root):
  python data/capture/convert_mov.py [--src data/capture/videos] [--preset Preset1920x1080] [--force]

Each X.mov becomes X.mp4 next to it; the .mov is kept. Existing .mp4 files are skipped unless
--force. After converting, each pair is checked: same length (±0.5 s) and readable by OpenCV.

Why: iPhones record HEVC (often HDR) in .mov. The tracker reads that too, but H.264 .mp4 plays
everywhere (report links, slides, other computers) and HDR is converted to normal colour, so every
tool sees the same picture. 1080p is all the tracker uses (it works at 1280 px).

Uses macOS's built-in `avconvert` (hardware encoder, keeps the rotation). Elsewhere it falls back
to re-encoding with OpenCV (no audio; the tracker does not need it).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2


def info(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    ok = cap.read()[0]
    cap.release()
    return {"fps": fps, "frames": n, "seconds": n / fps if fps else 0.0, "size": f"{w}x{h}", "readable": ok}


def convert_avconvert(src: Path, dst: Path, preset: str) -> None:
    subprocess.run(["avconvert", "--source", str(src), "--output", str(dst), "--preset", preset,
                    "--replace"], check=True, capture_output=True, text=True)


def convert_opencv(src: Path, dst: Path, max_side: int = 1920) -> None:
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    writer = None
    while True:
        ok, img = cap.read()
        if not ok:
            break
        s = min(1.0, max_side / max(img.shape[:2]))
        if s < 1:
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        img = img[:img.shape[0] // 2 * 2, :img.shape[1] // 2 * 2]
        if writer is None:
            for codec in ("avc1", "mp4v"):
                writer = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*codec), fps,
                                         (img.shape[1], img.shape[0]))
                if writer.isOpened():
                    break
        writer.write(img)
    cap.release()
    if writer:
        writer.release()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="data/capture/videos")
    ap.add_argument("--preset", default="Preset1920x1080",
                    help="avconvert preset (H.264). Preset3840x2160 keeps 4K; see `avconvert --help`")
    ap.add_argument("--force", action="store_true", help="redo existing .mp4 files")
    args = ap.parse_args()
    src = Path(args.src)
    if not src.is_dir():
        print(f"{src} does not exist: put the .mov files there first", file=sys.stderr)
        return 1
    movs = sorted(p for p in src.iterdir() if p.suffix.lower() == ".mov")
    if not movs:
        print(f"no .mov files in {src}")
        return 0
    use_av = shutil.which("avconvert") is not None
    print(f"{len(movs)} .mov file(s) in {src}; converting with {'avconvert' if use_av else 'OpenCV'}")
    failed = 0
    for mov in movs:
        mp4 = mov.with_suffix(".mp4")
        if mp4.exists() and not args.force:
            print(f"  skip {mov.name}: {mp4.name} exists (--force to redo)")
            continue
        t = time.time()
        try:
            if use_av:
                convert_avconvert(mov, mp4, args.preset)
            else:
                convert_opencv(mov, mp4)
        except subprocess.CalledProcessError as e:
            print(f"  FAILED {mov.name}: {(e.stderr or e.stdout or '').strip()[:300]}")
            failed += 1
            continue
        a, b = info(mov), info(mp4)
        good = b["readable"] and abs(a["seconds"] - b["seconds"]) <= 0.5
        failed += not good
        print(f"  {'ok  ' if good else 'CHECK'} {mov.name} ({a['size']}, {a['seconds']:.1f} s, "
              f"{mov.stat().st_size / 1e6:.0f} MB) -> {mp4.name} ({b['size']}, {b['seconds']:.1f} s, "
              f"{mp4.stat().st_size / 1e6:.0f} MB) in {time.time() - t:.0f} s")
    if failed:
        print(f"{failed} file(s) failed or differ in length: see above")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
