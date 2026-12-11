"""Photo -> best move, end to end. The only file where the vision and engine halves meet.

  python -m scripts.run_pipeline data/photos/tilt/P07.jpg --turn w --castling KQkq --ep - --svg out.svg
  python -m scripts.run_pipeline --recognition results/recognition/tilt/P07.json --turn w   # skip vision

Prints the RecognitionResult and AnalysisResult as JSON (one per line). If the position is
invalid, also lists the least-confident squares so the user knows where to look.
Exit code: 0 valid, 1 invalid, 2 vision unavailable.
"""
import argparse
import sys
from pathlib import Path

from chessvision.contract import GameState, RecognitionResult
from chessvision.engine import (DEFAULT_DEPTH, analyze, describe, least_confident,
                                orientation_warning, render)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo", nargs="?")
    ap.add_argument("--recognition", help="use an existing RecognitionResult JSON instead of running vision")
    ap.add_argument("--crop", nargs=4, type=int, metavar=("L", "T", "R", "B"))
    ap.add_argument("--turn", required=True)
    ap.add_argument("--castling", default="-")
    ap.add_argument("--ep", default="-")
    ap.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    ap.add_argument("--svg")
    args = ap.parse_args()
    if bool(args.photo) == bool(args.recognition):
        ap.error("give either a photo or --recognition")
    try:
        state = GameState.parse(args.turn, args.castling, args.ep)
    except ValueError as e:
        ap.error(str(e))

    if args.recognition:
        rec = RecognitionResult.from_json(Path(args.recognition).read_text())
    else:
        try:
            from chessvision.vision import recognize
        except ImportError as e:
            print(f"vision half not available yet ({e}); use --recognition FILE", file=sys.stderr)
            return 2
        rec = recognize(args.photo, crop_box=args.crop)
    print(rec.to_json())

    result = analyze(rec.placement, state, depth=args.depth)
    print(result.to_json())

    highlight, caption = None, None
    warning = orientation_warning(result.fen.split()[0], state.turn) if result.valid else None
    if warning:
        print(warning, file=sys.stderr)
        caption = ["Warning: pawns face the wrong way; photo may be from Black's side."]
    if result.valid:
        print(f"Best move: {result.best_move_san} ({result.best_move_uci})", file=sys.stderr)
    else:
        rows = least_confident(rec)
        highlight = [r["square"] for r in rows]
        caption = ["Least confident squares:"] + describe(rows)
        print("Position needs review:\n  " + "\n  ".join(result.problems + caption), file=sys.stderr)
    if args.svg:
        render(result, args.svg, highlight=highlight, caption=caption)
    return 0 if result.valid else 1


if __name__ == "__main__":
    sys.exit(main())
