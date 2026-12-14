"""Recognize every shoot photo: data/photos/{angle}/{position_id}.jpg ->
results/recognition/{angle}/{position_id}.json (README 4.4).

Crops come from data/crops.csv when a row exists for the photo, otherwise the centred square.
Existing results are skipped unless --force (they are re-done if the crop or mode changed).
Prints CPU seconds per image at the end.

  python -m scripts.batch_recognize [--angles overhead tilt low] [--mode wrap|plain] [--force]
"""
import argparse
import json
import platform
import sys
import time
from pathlib import Path

import torch

from chessvision.vision import recognize
from chessvision.vision.crops import read_crops
from chessvision.vision.recognize import default_mode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--angles", nargs="+", default=["overhead", "tilt", "low"])
    ap.add_argument("--photos", default="data/photos")
    ap.add_argument("--crops", default="data/crops.csv")
    ap.add_argument("--out", default="results/recognition")
    ap.add_argument("--mode", choices=["wrap", "plain"])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    mode = args.mode or default_mode()
    crops = read_crops(args.crops)
    photos = [p for a in args.angles for p in sorted(Path(args.photos, a).glob("*.jpg"))]
    if not photos:
        print(f"no photos under {args.photos}/{{{','.join(args.angles)}}}/", file=sys.stderr)
        return 1

    times, done, skipped = [], 0, 0
    for photo in photos:
        angle, pid = photo.parent.name, photo.stem
        out = Path(args.out, angle, f"{pid}.json")
        crop = crops.get((angle, pid))
        if out.exists() and not args.force:
            old = json.loads(out.read_text())
            fresh_crop = crop if crop is not None else old.get("crop_box")
            if old.get("input_mode") == mode and old.get("crop_box") == fresh_crop:
                skipped += 1
                continue
        t0 = time.process_time()
        result = recognize(str(photo), crop_box=crop, input_mode=mode)
        times.append(time.process_time() - t0)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result.to_json())
        done += 1
        print(f"{angle}/{pid}: {result.placement}", flush=True)

    print(f"\n{done} recognized, {skipped} up to date; mode {mode}; results in {args.out}/")
    if times:
        warm = times[1:] or times
        print(f"CPU time per image: {sum(warm) / len(warm):.2f} s (first image incl. model load "
              f"{times[0]:.1f} s); {platform.machine()} {platform.processor() or ''}, "
              f"torch {torch.__version__}, {torch.get_num_threads()} threads")
    return 0


if __name__ == "__main__":
    sys.exit(main())
