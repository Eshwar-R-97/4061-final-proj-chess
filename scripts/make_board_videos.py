"""Display copies of the recordings: cropped to the board and turned so White is at the bottom
(a1 bottom-left), the same orientation as the drawn board in the viewer.

  python -m scripts.make_board_videos [--videos data/capture/videos] [--size 720] [--margin 0.07] [--force]

For each video with corners (<video>.corners.json), writes <folder>/board/<video>.mp4: every frame
is mapped by the corner homography onto a square with a margin around the 8×8 grid (so pieces
leaning over the edge stay visible). With an overhead camera this is a crop plus a rotation.
Same frame rate and frame count as the original, so times match the tracking exactly.
Tracking always uses the original videos; these are only for watching.
"""
import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from chessvision.tracker.geometry import corners_path, load_corners


def board_dir(video: Path) -> Path:
    return video.parent / "board"


def display_path(video: Path) -> Path:
    return board_dir(video) / (video.stem + ".mp4")


def make(video: str, size: int, margin: float) -> str:
    video = Path(video)
    out = display_path(video)
    out.parent.mkdir(parents=True, exist_ok=True)
    m = size * margin
    dst = np.float32([[m, size - m], [size - m, size - m], [size - m, m], [m, m]])   # a1 h1 h8 a8
    H = cv2.getPerspectiveTransform(load_corners(str(video)).astype(np.float32), dst)
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    tmp = out.with_suffix(".part.mp4")
    writer = None
    for codec in ("avc1", "mp4v"):
        writer = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*codec), fps, (size, size))
        if writer.isOpened():
            break
    t, n = time.time(), 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        writer.write(cv2.warpPerspective(img, H, (size, size), flags=cv2.INTER_AREA,
                                         borderMode=cv2.BORDER_CONSTANT, borderValue=(40, 40, 40)))
        n += 1
    cap.release()
    writer.release()
    tmp.replace(out)
    return f"{video.name}: {n} frames -> {out} in {time.time() - t:.0f} s"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", default="data/capture/videos")
    ap.add_argument("--size", type=int, default=720)
    ap.add_argument("--margin", type=float, default=0.07, help="margin around the grid, fraction of the side")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    found = {}
    for v in sorted(Path(args.videos).iterdir()):
        if v.suffix.lower() in (".mp4", ".mov", ".m4v") and (v.stem not in found or v.suffix.lower() == ".mp4"):
            found[v.stem] = v
    todo = []
    for v in found.values():
        if not corners_path(str(v)).exists():
            print(f"skip {v.name}: no corners")
        elif display_path(v).exists() and not args.force and \
                display_path(v).stat().st_mtime > corners_path(str(v)).stat().st_mtime:
            print(f"skip {v.name}: {display_path(v)} is up to date")
        else:
            todo.append(str(v))
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        for msg in ex.map(make, todo, [args.size] * len(todo), [args.margin] * len(todo)):
            print(msg, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
