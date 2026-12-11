"""Import the shoot's photos into data/photos/{angle}/{position_id}.jpg.

Default: photos in SRC_DIR are taken in shooting order (sheet, overhead, tilt, low for each
position in data/positions.csv order). Order is taken from the EXIF capture time, falling
back to the file name. With --map, a CSV `original_filename,position_id,angle` (angle may be
`sheet`) says exactly what each file is.

Checks: every position has all 3 angles, shorter side >= 2000 px, no duplicates, no leftovers.
Writes data/capture/manifest.csv. Never overwrites without --force.

Usage: python -m scripts.ingest_photos SRC_DIR [--map FILE] [--force] [--dry-run]
"""
import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

ANGLES = ["overhead", "tilt", "low"]
SHOT_ORDER = ["sheet"] + ANGLES
EXTS = {".jpg", ".jpeg", ".heic", ".heif", ".png"}
MIN_SHORT_SIDE = 2000
PHOTOS = Path("data/photos")
MANIFEST = Path("data/capture/manifest.csv")


def capture_time(path: Path) -> str:
    """EXIF DateTimeOriginal (or DateTime) as a sortable string; '' if missing."""
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            return exif.get_ifd(0x8769).get(36867) or exif.get(306) or ""
    except Exception:
        return ""


def as_jpeg(src: Path, tmp: Path) -> Path:
    """HEIC -> JPEG via macOS sips (keeps orientation metadata). Other formats pass through."""
    if src.suffix.lower() not in (".heic", ".heif"):
        return src
    if shutil.which("sips") is None:
        raise SystemExit(f"{src.name} is HEIC and sips is unavailable: export as JPEG "
                         "(iPhone: Settings > Camera > Formats > Most Compatible)")
    out = tmp / (src.stem + ".jpg")
    subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "95", str(src), "--out", str(out)],
                   check=True, capture_output=True)
    return out


def upright_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).size


def plan_from_order(files: list[Path], ids: list[str]) -> list[tuple[Path, str, str]]:
    files = sorted(files, key=lambda p: (capture_time(p), p.name))
    expected = len(ids) * len(SHOT_ORDER)
    if len(files) != expected:
        print(f"warning: {len(files)} photos, expected {expected} "
              f"({len(ids)} positions x {len(SHOT_ORDER)} shots). Assignment by order may be "
              f"wrong: check the result, or use --map.", file=sys.stderr)
    plan = []
    for k, f in enumerate(files):
        pos, shot = divmod(k, len(SHOT_ORDER))
        if pos >= len(ids):
            print(f"leftover: {f.name}", file=sys.stderr)
            continue
        plan.append((f, ids[pos], SHOT_ORDER[shot]))
    return plan


def plan_from_map(src: Path, map_file: Path, ids: set[str]) -> list[tuple[Path, str, str]]:
    plan = []
    for row in csv.DictReader(open(map_file)):
        f = src / row["original_filename"]
        if not f.exists():
            raise SystemExit(f"map refers to missing file {f}")
        if row["position_id"] not in ids or row["angle"] not in SHOT_ORDER:
            raise SystemExit(f"bad map row {row}")
        plan.append((f, row["position_id"], row["angle"]))
    return plan


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("--map", type=Path)
    ap.add_argument("--positions", default="data/positions.csv")
    ap.add_argument("--dest", type=Path, default=PHOTOS)
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--force", action="store_true", help="overwrite existing photos")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    ids = [r["position_id"] for r in csv.DictReader(open(args.positions))]
    files = [p for p in args.src.iterdir() if p.suffix.lower() in EXTS and not p.name.startswith(".")]
    plan = (plan_from_map(args.src, args.map, set(ids)) if args.map else plan_from_order(files, ids))

    seen: dict[tuple[str, str], Path] = {}
    errors, manifest = [], []
    with tempfile.TemporaryDirectory() as tmpdir:
        for src, pid, angle in plan:
            if angle == "sheet":
                continue
            key = (pid, angle)
            if key in seen:
                errors.append(f"duplicate {pid}/{angle}: {seen[key].name} and {src.name}")
                continue
            seen[key] = src
            jpg = as_jpeg(src, Path(tmpdir))
            w, h = upright_size(jpg)
            if min(w, h) < MIN_SHORT_SIDE:
                errors.append(f"{src.name} ({pid}/{angle}) is only {w}x{h}")
            dest = args.dest / angle / f"{pid}.jpg"
            manifest.append({"position_id": pid, "angle": angle, "original_filename": src.name,
                             "width": w, "height": h, "timestamp": capture_time(jpg)})
            if args.dry_run:
                print(f"{src.name} -> {dest}")
                continue
            if dest.exists() and not args.force:
                errors.append(f"{dest} exists (use --force to overwrite)")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(jpg, dest)

    used = {p for p, _, _ in plan}
    errors += [f"not assigned: {f.name}" for f in files if f not in used and not args.map]
    missing = [f"{pid}/{a}" for pid in ids for a in ANGLES if (pid, a) not in seen]
    if missing:
        errors.append(f"missing {len(missing)} photos: {', '.join(missing)}")

    if not args.dry_run:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        with open(args.manifest, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["position_id", "angle", "original_filename", "width", "height", "timestamp"])
            w.writeheader()
            w.writerows(sorted(manifest, key=lambda r: (r["position_id"], ANGLES.index(r["angle"]))))
    print(f"{len(manifest)} board photos " + ("planned" if args.dry_run else f"imported to {args.dest}/"))
    for e in errors:
        print("problem:", e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
