"""Download the authors' pretrained ChessReD checkpoint (README 4.2).

Masouris & van Gemert, End-to-End Chess Recognition (VISAPP 2024); checkpoint linked from
github.com/tmasouris/end-to-end-chess-recognition (MIT licence). Saved to $CHESS_CKPT, default
weights/chessresnext.ckpt (gitignored).

Usage: python -m scripts.download_weights [--force]
"""
import argparse
import sys
from pathlib import Path

from chessvision.vision.model import DEFAULT_CKPT, checkpoint_path

DRIVE_ID = "1sEkIj5MrFncGnmHQt66o_huKjqoMkNQ3"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="download even if the file exists")
    args = ap.parse_args()

    out = Path(checkpoint_path())
    if out.exists() and not args.force:
        print(f"{out} already exists ({out.stat().st_size / 1e6:.0f} MB); use --force to re-download")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    import gdown
    tmp = out.with_suffix(".part")
    got = gdown.download(id=DRIVE_ID, output=str(tmp), quiet=False)
    if not got or not tmp.exists() or tmp.stat().st_size < 10_000_000:
        print("download failed (Google Drive may be rate-limiting; try again later, or download "
              f"https://drive.google.com/file/d/{DRIVE_ID} by hand to {out})", file=sys.stderr)
        return 1
    tmp.rename(out)
    print(f"saved {out} ({out.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
