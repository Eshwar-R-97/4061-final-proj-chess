# Engine half (Agent 2): notes

Everything after the photo becomes a placement string: test images, the 30 positions, shoot
materials, photo import, position checking, Stockfish, rendering, evaluation and figures.

## Commands

| Step | Command |
|---|---|
| ChessReD sample for Agent 1 | `python -m scripts.fetch_chessred_sample` |
| Choose the 30 positions | `python -m scripts.select_positions` (already run; output committed) |
| Setup sheets PDF | `python -m scripts.make_setup_sheets` (already run; output committed) |
| Import the shoot | `python -m scripts.ingest_photos /path/to/phone/folder` |
| Analyse one position | `python -m scripts.analyze_position --placement STR --turn w --castling KQkq --ep - --svg out.svg` |
| Evaluate | `python -m scripts.evaluate` |
| Figures | `python -m scripts.make_figures` |
| Whole pipeline | `python -m scripts.run_pipeline PHOTO --turn w --castling - --ep -` |
| Dry run on fake data | see below |

### Dry run on simulated data

```bash
python -m tests.engine.make_fake_results
python -m scripts.evaluate --recognition-dir results/fake/recognition --out results/fake/eval
python -m scripts.make_figures --eval-dir results/fake/eval --recognition-dir results/fake/recognition \
    --out results/fake/figures
```

Fake results carry a `SIMULATED` marker. `evaluate` copies it into the eval folder and
`make_figures` stamps "SIMULATED DATA" on every figure and the table, so these can never be
mistaken for real results. Real runs (default folders) have no marker.

## Decisions and spec clarifications

These are places where the README left room for interpretation. The humans should confirm them.

1. **Validity goes beyond python-chess.** Positions that no game can reach are invalid
   (README 5.6, `chessvision/engine/legality.py`): promotions (pawns + promoted pieces ≤ 8),
   trapped bishops, pawn captures versus missing enemy pieces, and pawns passing through each
   other. All are necessary conditions, checked against every position of 174 real games.
   Invalid boards get `hint:` lines for rotations that would be valid. Valid but probably
   upside-down boards get a printed warning only. If Stockfish still rejects a position,
   `analyze` restarts it and reports "engine rejected the position" as invalid.
2. **En passant means a legal capture.** In `positions.csv` the `ep` field is set only when an
   en passant capture is actually legal (python-chess `en_passant="legal"`), which is what the
   user would enter.
3. **Missing recognition files** count as every square wrong (occupied and empty correct = 0),
   invalid, and no move agreement, and are listed as warnings.
4. **`data/sample/labels.csv`** has two extra columns, `game_id` and `move_id`, after the spec's
   `image,placement`.
5. **Engine:** Stockfish 19 (Homebrew), `Threads=1`, `Hash=64`, depth 18, hash cleared per
   position. The engine version is stored in `results/eval/ref_moves.csv`; cached reference moves
   are recomputed automatically if the version, depth or position changes.
6. **Evaluation scope:** `--split test` (P06–P30) by default; `--split dev` or `all` for checks.

## For Agent 1

- `data/sample/images/` holds 20 ChessReD test images (3072×3072 JPEG, ~2 MB each), with true
  placements in `data/sample/labels.csv`. **They are not all taken from White's side.** ChessReD
  photos come from varied viewpoints, and the model was trained that way, so its output is in
  board coordinates regardless of camera side. Our own photos are always from White's side.
- ChessReD's preprocessed 1024 px images were made by the authors offline; the originals here
  are 3072 px, so resize them as in README 4.3.

## The 30 positions

Reselected on 2026-12-15 because our set is missing one White rook, one Black rook and one Black
pawn (`--missing R r p`). Source: 738 finished classical games from 11 Lichess broadcasts
(list in `scripts/select_positions.py`; PGN cached in `data/capture/source_games.pgn`). The 14
earlier positions that still fit the set were kept; 16 new ones fill the quotas. 10 crowded /
10 mid / 10 sparse; 18 Black to move, 4 with castling rights, 2 with en passant; one position
per game; seed 4061. IDs follow the shooting order (most pieces first); dev = P01, P02, P05,
P13, P28 (the `split` column). The `source` column links each game and move.

Crowded positions are now rarer (both sides must have lost a rook while 24+ pieces remain), so
the crowded group comes from fewer games than the others.

## Data credits

ChessReD: Masouris & van Gemert, doi:10.4121/99b5c721-280b-450b-b058-b2900b69a90f,
CC BY-NC-SA 4.0. The sample images are kept out of git.
Game sources: Lichess broadcasts (CC0).
