"""data/crops.csv: optional hand-chosen square crops per photo (README 4.3, 4.5 step 3).

Format: angle,position_id,left,top,right,bottom, in pixels of the upright photo.

Hand picker (opens a window per photo; click two opposite corners of the board, or close the
window to keep the centred square):
  python -m chessvision.vision.crops --angles low [--positions P01 P02] [--margin 0.04]
The clicked box is expanded to a square with a small margin and clipped to the image.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

CROPS_CSV = "data/crops.csv"
FIELDS = ["angle", "position_id", "left", "top", "right", "bottom"]


def read_crops(path: str = CROPS_CSV) -> dict[tuple[str, str], list[int]]:
    if not Path(path).exists():
        return {}
    with open(path) as f:
        return {(r["angle"], r["position_id"]): [int(r[k]) for k in FIELDS[2:]] for r in csv.DictReader(f)}


def write_crops(crops: dict, path: str = CROPS_CSV) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for (angle, pid), box in sorted(crops.items()):
            w.writerow([angle, pid, *box])


def square_box(x0, y0, x1, y1, width, height, margin=0.04) -> list[int]:
    """Smallest square around two clicked corners, plus a margin, kept inside the image."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = min(max(abs(x1 - x0), abs(y1 - y0)) * (1 + 2 * margin), width, height)
    left = int(round(min(max(cx - side / 2, 0), width - side)))
    top = int(round(min(max(cy - side / 2, 0), height - side)))
    return [left, top, left + int(side), top + int(side)]


def main() -> None:
    import matplotlib.pyplot as plt

    from .preprocess import load_upright

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--angles", nargs="+", default=["overhead", "tilt", "low"])
    ap.add_argument("--positions", nargs="*")
    ap.add_argument("--photos", default="data/photos")
    ap.add_argument("--margin", type=float, default=0.04)
    args = ap.parse_args()

    crops = read_crops()
    for angle in args.angles:
        for photo in sorted(Path(args.photos, angle).glob("*.jpg")):
            pid = photo.stem
            if args.positions and pid not in args.positions:
                continue
            image = load_upright(str(photo))
            fig, ax = plt.subplots(figsize=(9, 9))
            ax.imshow(image)
            ax.set_title(f"{angle}/{pid}: click two opposite board corners (close = centred square)")
            pts = plt.ginput(2, timeout=0)
            plt.close(fig)
            if len(pts) == 2:
                (x0, y0), (x1, y1) = pts
                crops[(angle, pid)] = square_box(x0, y0, x1, y1, *image.size, margin=args.margin)
                write_crops(crops)
                print(f"{angle}/{pid}: {crops[(angle, pid)]}")
            else:
                print(f"{angle}/{pid}: kept centred square")


if __name__ == "__main__":
    main()
