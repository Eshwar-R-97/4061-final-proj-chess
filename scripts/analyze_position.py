"""Check a position and print Stockfish's best move as AnalysisResult JSON.

  python -m scripts.analyze_position --placement rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR \
      --turn b --castling KQkq --ep e3 --svg out.svg
  python -m scripts.analyze_position --from-json results/recognition/tilt/P07.json --turn w
"""
import argparse
import sys
from pathlib import Path

from chessvision.contract import GameState, RecognitionResult
from chessvision.engine import (DEFAULT_DEPTH, analyze, describe, least_confident,
                                orientation_warning, render)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--placement", help="FEN piece-placement field")
    src.add_argument("--from-json", help="RecognitionResult JSON file")
    ap.add_argument("--turn", required=True, help="w or b")
    ap.add_argument("--castling", default="-", help="subset of KQkq, or -")
    ap.add_argument("--ep", default="-", help="en passant square, or -")
    ap.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    ap.add_argument("--svg", help="also write an SVG of the board")
    args = ap.parse_args()

    try:
        state = GameState.parse(args.turn, args.castling, args.ep)
    except ValueError as e:
        ap.error(str(e))

    rec = None
    if args.from_json:
        rec = RecognitionResult.from_json(Path(args.from_json).read_text())
        placement = rec.placement
    else:
        placement = args.placement

    result = analyze(placement, state, depth=args.depth)
    print(result.to_json())

    highlight, caption = None, None
    warning = orientation_warning(result.fen.split()[0], state.turn) if result.valid else None
    if warning:
        print(warning, file=sys.stderr)
        caption = ["Warning: pawns face the wrong way; photo may be from Black's side."]
    if rec is not None and not result.valid:
        rows = least_confident(rec)
        highlight = [r["square"] for r in rows]
        caption = ["Least confident squares:"] + describe(rows)
        print("\n".join(caption), file=sys.stderr)
    if args.svg:
        render(result, args.svg, highlight=highlight, caption=caption)
    return 0 if result.valid else 1


if __name__ == "__main__":
    sys.exit(main())
