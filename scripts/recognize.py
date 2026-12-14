"""Recognize one photo and print its RecognitionResult as JSON (README 4.4).

  python -m scripts.recognize PHOTO [--crop L T R B] [--mode wrap|plain]
"""
import argparse
import sys

from chessvision.vision import recognize


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo")
    ap.add_argument("--crop", nargs=4, type=int, metavar=("L", "T", "R", "B"))
    ap.add_argument("--mode", choices=["wrap", "plain"], help="input mode (default: wrap)")
    args = ap.parse_args()
    print(recognize(args.photo, crop_box=args.crop, input_mode=args.mode).to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
