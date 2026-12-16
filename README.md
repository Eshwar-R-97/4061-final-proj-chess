# Chess: from camera to best move

> **Project change (2026-12-15).** The original plan (sections 1–9 below) read a position from
> one photo with the recent end-to-end model of Masouris & van Gemert. On our own chess set that
> model failed (0/25 boards, 6–11% of occupied squares; `results.md`), and recolouring or
> reframing the photos did not help. The project now **follows a game from a fixed-camera
> video**: knowing the starting position and the rules, it only needs to see which squares
> change, which needs no training and works with any set. The recent method stays as the
> baseline, run on our photos and on the same video. Everything below still works and is used
> for the baseline and the engine half.
>
> | What | Where |
> |---|---|
> | Tracker method and design decisions | `docs/tracker.md` |
> | Tracker code | `chessvision/tracker/` (geometry, video, hands, evidence, matcher, track, synth) |
> | Test game: PGN, move list, printable move sheet, recording guide | `data/game/` |
> | Calibrate / track / evaluate / demo video | `scripts/calibrate_video.py`, `track_game.py`, `eval_tracking.py`, `render_tracking.py` |
> | Report notes (by rubric section) and citations | `docs/report/notes.md`, `docs/report/citations.md` |
> | All results so far | `results.md` |
>
> ```bash
> python data/capture/convert_mov.py                                 # .mov -> .mp4 in data/capture/videos
> python -m scripts.viewer --calibrate                              # review every video next to the tracked board
> python -m scripts.check_game data/capture/videos/take1.mp4        # where does a take leave the script?
> python -m scripts.calibrate_video data/game/videos/overhead.mov   # click a1, h1, h8, a8 once
> python -m scripts.track_game data/game/videos/overhead.mov        # moves + Stockfish advice
> python -m scripts.eval_tracking data/game/videos/overhead.mov --with-model
> python -m scripts.render_tracking data/game/videos/overhead.mov   # demo clip for the report
> python -m scripts.make_tracking_figures data/game/videos/overhead.mov  # system, evidence, comparison figures
> python -m scripts.wordcount docs/report/draft.md                  # report draft: words + placeholders left
> ```
>
> The hand detector downloads `weights/hand_landmarker.task` (MediaPipe, 7.8 MB) on first use.

**Team:** Shaan Sidhu, Eshwar Rajasekar · Computer Vision final project

This README is the project plan and the shared spec. Two agents build the system in parallel:
**Agent 1** owns the vision pipeline and **Agent 2** owns the engine, the image data and the
evaluation. Sections 2–6 are binding on both agents. Changing them requires agreement from both
humans and a separate commit that touches only `chessvision/contract.py` and this README.

**If you are an agent starting work:** read this whole file first, then section 0 (what is
already done) and section 7 (how to commit). Agent 2's detailed notes are in `docs/engine.md`.
**Every result you produce goes in `results.md`** (section 7.1): numbers that only live in a
terminal or a gitignored folder are lost.

## Quick start

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install stockfish                      # or set STOCKFISH_PATH
python -m scripts.download_weights          # 1.06 GB checkpoint → weights/
python -m scripts.fetch_chessred_sample     # 20 ChessReD images → data/sample/images/
pytest                                      # contract + both halves' tests

# Engine half: analyse a position typed by hand
python -m scripts.analyze_position --placement rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR \
    --turn b --castling KQkq --ep e3 --svg out.svg

# Full pipeline (once both halves are merged)
python -m scripts.run_pipeline data/photos/tilt/P07.jpg --turn w --castling KQkq --ep - --svg out.svg
```

---

## 0. Status (update this when a milestone lands)

| Piece | State | Where |
|---|---|---|
| Bootstrap: plan, contract, config | **done** | `main` |
| Agent 2: engine, validity checks, SVG render | **done** | `chessvision/engine/` |
| Agent 2: reachability checks + orientation hints | **done** (5.6) | `chessvision/engine/legality.py` |
| Results log | started | `results.md` |
| Agent 2: ChessReD sample for Agent 1 (20 images + labels) | **done** (images are local only, see 5.2) | `data/sample/` |
| Agent 2: the 30 positions | **done**, waiting for human review | `data/positions.csv` |
| Agent 2: setup sheets PDF + shoot protocol | **done** | `data/capture/` |
| Agent 2: photo importer | **done**, waiting for the shoot | `scripts/ingest_photos.py` |
| Agent 2: evaluation + figures | **done**, tested on simulated data only | `scripts/evaluate.py`, `scripts/make_figures.py` |
| Agent 2: end-to-end script + review aid | **done**, works photo → move on sample images | `scripts/run_pipeline.py` |
| Agent 1: model, preprocessing, `recognize()` | **done**; wrap mode chosen (94.1% squares on the sample) | `chessvision/vision/` |
| Agent 1: `recognize`, `batch_recognize`, crop picker, sample check | **done**, waiting for the shoot | `scripts/`, `chessvision/vision/` |
| Photo shoot (90 photos) | **done** 2026-12-15; HEICs in `data/capture/raw_heic/` (not in git), JPEGs via `data/capture/convert_heic.py` | `data/photos/` |
| Real evaluation, figures | **done**: 0/25 boards, 6–11% of occupied squares right; the model does not transfer to our set (results.md) | `results/` |
| Game tracker (video) | **built**, 74/74 plies on synthetic video; waiting for the recorded game | `chessvision/tracker/`, `docs/tracker.md` |
| Test game + recording guide | **done** | `data/game/` |
| Recording of the game | **not started** | `data/game/videos/` (gitignored) |
| Report | **full draft** (1,937 words, placeholders for the video results) | `docs/report/draft.md` |

All 64 tests pass on `main` (`pytest`); the Stockfish tests skip if Stockfish is not installed, and
the model tests skip until the checkpoint and sample images are downloaded.

---

## 1. System overview

The user photographs a physical chessboard from White's side with a phone. The system
reconstructs the position as a digital board. The user enters the side to move, castling rights
and en passant square. The system checks that the position is legal and draws Stockfish's
recommended move as an arrow, or flags the reconstruction as invalid for review.

```
phone photo
   │  Agent 1: vision
   ▼
RecognitionResult  (placement string + 64×13 probabilities)
   │  + GameState from the user (turn, castling, en passant)
   │  Agent 2: engine
   ▼
AnalysisResult  (valid? problems, best move, score)  →  SVG board with arrow
   │  Agent 2: evaluation
   ▼
results/eval/*.csv  →  results/figures/*.png
```

**Vision method:** the pretrained ResNeXt-101 from Masouris & van Gemert, *End-to-End Chess
Recognition* (VISAPP 2024), trained on ChessReD. Nothing is trained or fine-tuned in this
project. The network reads the whole image and gives each of the 64 squares one of 13 labels.

**External dependencies:** the authors' checkpoint
(github.com/tmasouris/end-to-end-chess-recognition, MIT licence), PyTorch and torchvision,
python-chess, Stockfish, and a small sample of ChessReD images
(doi:10.4121/99b5c721-280b-450b-b058-b2900b69a90f, CC BY-NC-SA 4.0) for development only.

**Work split:**
- **Agent 1 (vision):** photo → `RecognitionResult`.
- **Agent 2 (engine, data, evaluation):** development images, choosing the test positions,
  shoot materials, photo import, building and checking the position, the Stockfish move,
  rendering, evaluation and figures.
- **Humans:** reviewing the selected positions, the photo shoot, reviewing PRs, the report.

---

## 2. Bootstrap (already on `main`)

These files are shared and **read-only for both agents**:

```
README.md                  # this plan
.gitignore
pyproject.toml             # pytest config (repo root on the path, importlib mode)
requirements.txt           # -r requirements/vision.txt, -r requirements/engine.txt
chessvision/__init__.py    # empty, stays empty
chessvision/contract.py    # section 3
scripts/__init__.py        # empty
tests/test_contract.py
results.md                 # shared results log: append-only, each agent in its own section (7.1)
```

**Environment:** Python 3.12 in `.venv` at the repo root. Stockfish installed separately
(`brew install stockfish` on macOS). Run everything from the repo root as `python -m scripts.<name>`.

---

## 3. Shared contract: `chessvision/contract.py`

Both agents import from this file. Neither agent edits it or re-implements anything in it.

### 3.1 Class ids

Fixed, matching ChessReD's `annotations.json`.

| id | name | FEN | | id | name | FEN |
|---|---|---|---|---|---|---|
| 0 | white-pawn | `P` | | 6 | black-pawn | `p` |
| 1 | white-rook | `R` | | 7 | black-rook | `r` |
| 2 | white-knight | `N` | | 8 | black-knight | `n` |
| 3 | white-bishop | `B` | | 9 | black-bishop | `b` |
| 4 | white-queen | `Q` | | 10 | black-queen | `q` |
| 5 | white-king | `K` | | 11 | black-king | `k` |
| | | | | 12 | empty | none |

Constants: `NUM_CLASSES = 13`, `EMPTY = 12`, `CLASS_SYMBOLS`, `CLASS_NAMES`, `SYMBOL_TO_CLASS`,
`STARTING_PLACEMENT`.

### 3.2 Square index

Squares are numbered 0–63 row by row from White's view, starting at the top-left:
`0 = a8, 1 = b8, …, 7 = h8, 8 = a7, …, 56 = a1, …, 63 = h1`.
Formula: `index = 8 * (8 - rank_number) + file_index`, with a=0 … h=7.

This is both the model's output order and FEN's reading order. **Every 64-length list or array
in the project uses this order.**

### 3.3 Placement string

Exactly the first field of a FEN: 8 ranks, rank 8 first, separated by `/`; pieces as in 3.1;
runs of empty squares as digits 1–8; every rank sums to 8; no spaces and no other fields.
Example: `rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR`.

A placement string must always be well-formed but does not have to be legal chess. Checking
legality is Agent 2's job.

### 3.4 Helpers

| Function | Behaviour |
|---|---|
| `classes_to_placement(classes) -> str` | 64 class ids → placement string |
| `placement_to_classes(placement) -> list[int]` | placement string → 64 class ids |
| `validate_placement(placement) -> None` | raises `ValueError` if malformed |
| `square_name(index) -> str` | `0 → "a8"` |
| `square_index(name) -> int` | `"a8" → 0` |

### 3.5 `GameState`

Frozen dataclass: `turn` is `"w"` or `"b"`; `castling` is `"-"` or a subset of `KQkq` in that
order (e.g. `"Kq"`); `ep` is `"-"` or a square on rank 3 or 6 (e.g. `"e3"`).
`GameState.parse(turn, castling="-", ep="-")` normalizes and checks the format only (not chess
legality).

### 3.6 `RecognitionResult` (produced by Agent 1)

```json
{
  "schema": "recognition/v1",
  "image": "data/photos/tilt/P07.jpg",
  "placement": "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R",
  "probs": [[0.0, "... 13 floats ..."], "... 64 rows ..."],
  "crop_box": [0, 504, 3024, 3528],
  "input_mode": "wrap",
  "checkpoint": "weights/chessresnext.ckpt"
}
```

- `image`: path relative to the repo root.
- `placement`: most likely class per square, converted with `classes_to_placement`.
- `probs`: 64 rows × 13 columns; rows follow the square index, columns the class id; each row
  is a softmax summing to 1; rounded to 6 decimals in JSON.
- `crop_box`: `[left, top, right, bottom]` in the upright image (after the phone's orientation
  tag is applied), or `null`.
- `input_mode`: `"wrap"` or `"plain"` (section 4.3).

Methods: `to_json()`, `from_json()`.

### 3.7 `AnalysisResult` (produced by Agent 2)

```json
{
  "schema": "analysis/v1",
  "fen": "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 1",
  "valid": true,
  "problems": [],
  "best_move_uci": "f1b5",
  "best_move_san": "Bb5",
  "score": {"cp": 34},
  "depth": 18,
  "engine": "Stockfish 19"
}
```

- `fen`: full 6-field FEN, halfmove clock `0`, fullmove number `1`.
- `problems`: human-readable reasons, empty when `valid`.
- `best_move_uci`, `best_move_san`, `score`: `null` when invalid.
- `score`: `{"cp": int}` or `{"mate": int}`, from the side to move's point of view.

Methods: `to_json()`, `from_json()`.

---

## 4. Agent 1: vision pipeline

### 4.1 Files owned (Agent 1 may only create or edit these)

```
chessvision/vision/**
scripts/download_weights.py
scripts/recognize.py
scripts/batch_recognize.py
tests/vision/**
requirements/vision.txt
docs/vision.md
data/crops.csv
```

### 4.2 Public API

```python
chessvision.vision.load_model(checkpoint: str | None = None)      # cached after first call
chessvision.vision.recognize(image_path: str, *, crop_box=None,
                             input_mode: str | None = None) -> RecognitionResult
```

**Checkpoint:** path from the env var `CHESS_CKPT`, default `weights/chessresnext.ckpt`.
`scripts/download_weights.py` fetches it from the authors' Google Drive link (in their README)
with `gdown`.

**As built** (details in `docs/vision.md`): the default input mode is **`wrap`** (94.1% of
squares and 2/20 boards right on the sample, against 65.4% and 0/20 for `plain`); `crop_box` is
always the box actually used; about 1.1 s per image on an Apple M5 CPU. Extra tools:
`python -m chessvision.vision.check_sample` (accuracy per mode on the sample) and
`python -m chessvision.vision.crops` (click two board corners per photo → `data/crops.csv`).

**Model:** `torchvision.models.resnext101_32x8d(weights=None)`; keep all layers except the final
fc as `feature_extractor` (an `nn.Sequential`); add `classifier = nn.Linear(2048, 832)`.
**Keep these attribute names**: the checkpoint is loaded by key name after stripping any prefix
before `feature_extractor.` or `classifier.`. Load strictly. Reshape logits to `(64, 13)` and
apply softmax per square. CPU only.

### 4.3 Preprocessing (in this order)

1. Open the photo, rotate upright with `PIL.ImageOps.exif_transpose`, convert to RGB.
2. Crop to a square: `crop_box` if given, otherwise a centred square.
3. Resize to 1024×1024, bilinear.
4. Convert to 8-bit integers.
5. If `input_mode == "wrap"`, replace each pixel x with `(255 * x) % 256`.
6. Divide by 255 and normalize: mean `[0.47225544, 0.51124555, 0.55296206]`,
   std `[0.27787283, 0.27054584, 0.27802786]`.

**Why two input modes.** The authors' transform calls `ToPILImage()` on a float tensor already in
the 0–255 range. It multiplies by 255 again and casts to uint8. On x86 the cast wraps around, so
the checkpoint was probably trained on near-negative images. On Apple Silicon the same cast may
saturate to 255 instead. Do not rely on platform behaviour: implement both modes and pick the
default empirically (4.5).

### 4.4 Command-line tools

- `python -m scripts.recognize PHOTO [--crop L T R B] [--mode wrap|plain]` prints one
  `RecognitionResult` as JSON.
- `python -m scripts.batch_recognize [--angles overhead tilt low]` reads every
  `data/photos/{angle}/{position_id}.jpg`, applies crops from `data/crops.csv` if present, and
  writes `results/recognition/{angle}/{position_id}.json`.

### 4.5 Order of work

1. Checkpoint download and model loading, with a test that checks the output shape.
2. Verify square order and input mode on `data/sample/` (ChessReD images from Agent 2, 5.2):
   run both modes on every sample image and report per-square accuracy and fully correct boards
   per mode. The right mode should come close to the paper (a little over 15% of boards fully
   correct). Record the result in `docs/vision.md` and make that mode the default.
3. When the dev photos exist (the 5 `dev` rows of `data/positions.csv`), confirm the mode on them and decide whether a centred
   crop is good enough at each angle. If not, add a helper for choosing crops by hand that
   writes `data/crops.csv` (`angle,position_id,left,top,right,bottom`).
4. Run `batch_recognize` on all 90 photos.
5. Record CPU time per image and the machine in `docs/vision.md`.

---

## 5. Agent 2: engine, images, evaluation

### 5.1 Files owned (Agent 2 may only create or edit these)

```
chessvision/engine/**
scripts/fetch_chessred_sample.py
scripts/select_positions.py
scripts/make_setup_sheets.py
scripts/ingest_photos.py
scripts/analyze_position.py
scripts/evaluate.py
scripts/make_figures.py
scripts/run_pipeline.py
data/positions.csv
data/capture/**
data/sample/labels.csv
tests/engine/**
requirements/engine.txt
docs/engine.md
```

### 5.2 Development images: `scripts/fetch_chessred_sample.py` (first; Agent 1 needs it)

Fetch about 20 ChessReD test-split images, spread across games, without downloading the
24.5 GB archive (HTTP range requests on the zip). Write them to `data/sample/images/`
(gitignored, licence) and `data/sample/labels.csv` (`image,placement`), with placements built
from ChessReD's `annotations.json`, where a missing square means empty.

**As built:** 20 images, one per game where possible, seed 0. `labels.csv` has two extra columns
after the spec's, `game_id` and `move_id`. The images are 3072×3072 JPEGs (~2 MB each); resize
them as in 4.3. **They are not all taken from White's side**: ChessReD uses varied viewpoints,
and the labels (and the model's output) are in board coordinates regardless of camera side.
Our own photos are always from White's side. The images are gitignored, so on a fresh clone
run `python -m scripts.fetch_chessred_sample` to get them (about 46 MB, under a minute).

### 5.3 Choosing the positions: `scripts/select_positions.py`

30 positions from real games in a public PGN source, fixed random seed.
- **Density mix:** 10 crowded (≥ 24 pieces), 10 mid (14–23), 10 sparse (≤ 13).
- **Constraints:** valid and not checkmate/stalemate under `chessvision.engine.analyze`; playable
  with one physical set (no promoted extra pieces); at least 4 with castling rights, at least 2
  with an en passant square, at least 8 with Black to move.
- **Split:** 5 `dev` positions (one per density group plus 2 random) and 25 `test`, given by the
  `split` column. *(Changed 2026-12-15: they used to be P01–P05.)*
- **Physical set:** our set is missing one White rook, one Black rook and one Black pawn, so no
  position may need them (`--missing R r p`, the default).
- **Shooting order:** IDs follow the shoot: P01 has the most pieces, P30 the fewest, so the
  shoot mostly takes pieces off. Each setup sheet lists what to take off and put back.

The humans review `data/positions.csv` before the shoot.

**As built (2026-12-15, reselected for our incomplete set):** 738 finished classical games from
11 Lichess broadcasts (CC0; list in `scripts/select_positions.py`), cached in
`data/capture/source_games.pgn` so the selection is reproducible offline. Candidates start at
ply 16; one position per game; seed 4061. The 14 earlier positions that the set can still show
were kept (`--keep`), and 16 new ones fill the quotas. Result: 10 crowded / 10 mid / 10 sparse,
18 Black to move, 4 with castling rights, 2 with en passant; dev = P01, P02, P05, P13, P28. The `source` column is `Event rRound White-Black after N.SAN URL`. **The `ep` field is
set only when an en passant capture is actually legal**, which is what a user would enter.

### 5.4 Shoot materials

- `scripts/make_setup_sheets.py` → `data/capture/setup_sheets.pdf`: one page per position with
  the ID in large type, a board diagram from White's side, placement, side to move, castling,
  en passant, and tick boxes for `overhead`, `tilt`, `low`.
- `data/capture/PROTOCOL.md`: the human shooting checklist (equipment, camera spots, framing,
  order of shots).

### 5.5 Importing photos: `scripts/ingest_photos.py SRC_DIR [--map FILE] [--force]`

Phone photos in shooting order, 4 per position (ID page, overhead, tilt, low). Copies board
photos to `data/photos/{angle}/{position_id}.jpg`, never overwrites without `--force`, checks
completeness, resolution (shorter side ≥ 2000 px) and leftovers, and writes
`data/capture/manifest.csv`. `--map FILE` (`original_filename,position_id,angle`) is the fallback
when the order got mixed up.

**As built:** order comes from the EXIF capture time (file name as fallback); iPhone HEIC files
are converted to JPEG with macOS `sips` (or set the camera to "Most Compatible"); `--dry-run`
prints the plan without copying; exits 1 if anything is missing, duplicated or too small.

### 5.6 Engine and validity

```python
chessvision.engine.analyze(placement: str, state: GameState, *, depth: int = 18) -> AnalysisResult
chessvision.engine.render(result: AnalysisResult, out_path: str) -> None
```

**Invalid** if any of these hold (each gives a readable line in `problems`):
1. The placement is malformed or the `GameState` fails to parse.
2. `board.status() != chess.STATUS_VALID`: missing or extra kings, more than 8 pawns or 16 pieces
   a side, pawns on the first or eighth rank, castling rights that don't match the king and rooks,
   an en passant square that doesn't match the pawns, the side not to move in check, impossible
   checks.
3. **The board cannot come from a real game** (`chessvision/engine/legality.py`). Every rule is
   a necessary condition, so a board that fails one is *guaranteed* to be a misread:
   - *Promotions:* pieces beyond the starting set (2nd queen, 3rd rook or knight, 2nd bishop on
     the same square colour) must be promoted pawns, so pawns + promoted pieces ≤ 8 per side.
     Stockfish 19 crashes on positions that break this.
   - *Trapped bishops:* if both pawns walling in a bishop's home square (b2/d2 for c1, e2/g2 for
     f1, b7/d7 for c8, e7/g7 for f8) have never moved, a bishop of that square colour anywhere
     else must be promoted.
   - *Pawn captures:* a pawn changes file only by capturing, one file per capture, and only as
     far as it has advanced; a pawn on its starting rank never moved. The fewest captures that
     explain all of a side's pawns cannot exceed the number of enemy pieces missing.
   - *Pawns can't pass through each other:* if every way of explaining the pawns leaves a White
     and a Black pawn on their original file with the White one above, the board is impossible.
4. The position is checkmate or stalemate (no move to recommend).
5. Stockfish refuses the position (`engine rejected the position (...)`).

**Orientation (another pose).** The model assumes the photo is taken from White's side. When a
board is invalid, `analyze` also tries the board turned 90°, 180° and 270° and adds a `hint: …`
line to `problems` for each rotation that would be valid, with that rotation's placement. For a
board that is *valid* but probably upside down (White's pawns further up the board than Black's,
and the 180° board also valid), `orientation_warning()` returns a warning that `run_pipeline`
and `analyze_position` print; it is a heuristic, so it never makes a position invalid.

**Measured** on the 174 games in `data/capture/source_games.pgn`. Run with
`pytest tests/engine/test_legality.py`; the numbers are logged in `results.md`.
- No position from any of the 15,897 real-game positions is flagged.
- One random wrong square: 34.4% caught by python-chess alone, 38.0% with the new rules. Most
  single misreads (knight ↔ bishop, an empty square read as a piece) still give a legal board.
  That is why the review aid (5.9) and the evaluation matter.
- Board turned 90°: 93% flagged, with the correct rotation hinted.
- Board turned 180°: 20% proven impossible; the warning catches 95%, at a cost of 1.6% false
  warnings on real positions.

**Engine settings:** binary from `STOCKFISH_PATH`, otherwise `stockfish` on PATH; `Threads=1`,
`Hash=64`, `Limit(depth=18)`; `game=object()` on every `play` call so the hash is cleared. Same
settings for predicted and reference positions, so the same position always gives the same move.

**Engine failures:** if Stockfish still crashes or refuses a position, `analyze` restarts it
and returns the position as invalid with the problem `engine rejected the position (...)`.
The engine is closed automatically at interpreter exit.

**Rendering:** SVG via `chess.svg`; arrow when valid, problems as a caption when invalid.

**CLI:** `python -m scripts.analyze_position --placement STR | --from-json FILE --turn w
--castling KQkq --ep - [--depth 18] [--svg OUT]`, prints an `AnalysisResult` as JSON.

### 5.7 Evaluation: `scripts/evaluate.py [--recognition-dir results/recognition] [--split test]`

Reads only `data/positions.csv` and `RecognitionResult` JSON, so it needs no vision code.

- `results/eval/per_photo.csv`:
  `angle,position_id,n_wrong_squares,occupied_correct,occupied_total,empty_correct,empty_total,all_64_correct,pred_valid,pred_problems,pred_move,ref_move,move_agrees`
- Occupied and empty squares are defined by the reference position.
  `move_agrees` is true only if the predicted position is valid and both UCI moves are equal.
  **Invalid outputs and missing files count as failures.** Reference analyses are cached in
  `results/eval/ref_moves.csv`.
- `results/eval/summary.csv`, one row per angle:
  `angle,n_positions,all_correct,all_correct_ci_low,all_correct_ci_high,occupied_acc,empty_acc,n_invalid,move_agree,move_agree_ci_low,move_agree_ci_high`
  (95% Wilson intervals).
- `results/eval/mcnemar.csv`: `angle_a,angle_b,metric,b,c,p_value`, exact McNemar for
  `all_64_correct` and `move_agrees` (paired: the same 25 positions at every angle).
- `results/eval/confusion.csv` (pooled) and `confusion_{angle}.csv`: 13×13 counts, rows true,
  columns predicted, by class id.
- `results/eval/square_errors.csv`: `angle,square_index,square_name,n_wrong,n_photos`.

`python -m tests.engine.make_fake_results` writes synthetic recognition results (k random
squares corrupted) so the evaluation and figures can be built and checked before real data exists.

**As built:** options `--positions --recognition-dir --split test|dev|all --depth --out`.
Reference moves are recomputed automatically if the engine version, depth or position changes.
Dry run on simulated data:

```bash
python -m tests.engine.make_fake_results                      # → results/fake/recognition
python -m scripts.evaluate --recognition-dir results/fake/recognition --out results/fake/eval
python -m scripts.make_figures --eval-dir results/fake/eval \
    --recognition-dir results/fake/recognition --out results/fake/figures
```

Fake results carry a `SIMULATED` marker file; `evaluate` copies it into its output folder and
`make_figures` stamps "SIMULATED DATA" on every figure and the table. **Never report numbers from
a folder that has this marker.** Real runs use the default folders and have no marker.

### 5.8 Figures: `scripts/make_figures.py`

| File | Content |
|---|---|
| `fig1_examples.png` | Per angle: photo → predicted board with wrong squares outlined → best move. |
| `fig2_all_correct_by_angle.png` | Fully correct boards and move agreement out of 25 per angle, Wilson intervals. |
| `fig3_errors_per_board.png` | Histogram of 0 / 1 / 2 / 3+ wrong squares per board, by angle. |
| `fig4_confusion.png` | Pooled 13×13 confusion matrix, row-normalized, counts in cells. |
| `fig5_error_heatmap.png` | One 8×8 error-rate grid per angle, a8 top-left. |
| `table1_summary.md` | Summary table as markdown for the report. |

One fixed colour per angle across every figure.

### 5.9 After both halves are on `main`

- `scripts/run_pipeline.py PHOTO --turn --castling --ep [--svg OUT]` imports both halves. It is
  the **only** file where the two halves meet.
- Review aid: when a position is invalid, list the 5 least-confident squares from `probs`.

**As built:** `scripts/run_pipeline.py` imports `chessvision.vision.recognize` lazily, so it
already works with `--recognition FILE.json` (skip vision) and exits 2 with a clear message if the
vision half is missing. Exit codes: 0 valid, 1 invalid, 2 vision unavailable. Agent 1 only has to
provide `recognize()` exactly as in 4.2.

---

## 6. Data conventions

**`data/positions.csv`** (comma-separated):

| Column | Format |
|---|---|
| `position_id` | `P01`–`P30` |
| `split` | `dev` (5 positions) or `test` (25); always use this column, not the ID |
| `placement` | section 3.3 |
| `turn`, `castling`, `ep` | `GameState` formats (3.5) |
| `source` | game and move reference |

**Photos:** `data/photos/{angle}/{position_id}.jpg`, `angle` ∈ `overhead`, `tilt`, `low`
(always lowercase, always these three). Taken from White's side. Not in git: share originals
through a shared drive folder.

**Shoot files:** `data/capture/setup_sheets.pdf` (print this), `data/capture/PROTOCOL.md`,
`data/capture/source_games.pgn` (source of the positions), `data/capture/manifest.csv` (written
by the importer: which phone file became which photo).

**Crops (optional):** `data/crops.csv` (`angle,position_id,left,top,right,bottom`), owned by Agent 1.

**Generated outputs:** everything under `results/` is generated and gitignored.

**Environment variables:** `CHESS_CKPT` (default `weights/chessresnext.ckpt`), `STOCKFISH_PATH`
(default `stockfish` on PATH).

---

## 7. Parallel work without merge conflicts

- **Commits go straight to `main`** (the humans decided this once the file split was in place;
  the old `agent2/engine` branch is merged and no longer used). Workflow for every agent:
  `git pull --rebase` → work → `pytest` → commit only your own files → `git pull --rebase` →
  `git push`. Because the file lists don't overlap, a rebase never conflicts. If one does,
  someone edited a file they don't own: stop and tell the humans.
- **Commit messages** start with the area: `Vision: …`, `Engine: …`, `Data: …`, `Eval: …`,
  `Docs: …`.
- **No shared files:** the lists in 4.1 and 5.1 don't overlap; the bootstrap files (section 2)
  are read-only to both.
- **Dependencies:** each agent adds packages only to its own `requirements/*.txt`.
- **Handoffs happen through files:** Agent 2 → Agent 1: `data/sample/`, `data/positions.csv`,
  `data/photos/`. Agent 1 → Agent 2: `results/recognition/**.json`.
- **The code meets only in** `scripts/run_pipeline.py`.
- **If the spec is unclear:** note it in your own docs file (`docs/vision.md` or
  `docs/engine.md`) under "Decisions and spec clarifications"; the humans update this README and
  `contract.py` in a separate commit.

### 7.1 Logging results: `results.md`

`results.md` at the repo root is the project's lab notebook and the source for the report.
**Both agents must log every result there**: a measurement, an experiment (e.g. wrap vs plain
mode), a timing, an evaluation run, or a check that something works on real data. Do it in the
same commit as the code or data that produced it.

- **Append only.** Never edit or delete another entry. If a result is superseded, add a new entry
  that says which entry it replaces.
- **Own section only.** Agent 1 appends at the end of `## Agent 1 (vision)`, Agent 2 at the end of
  `## Agent 2 (engine, data, evaluation)`, tracker results go at the end of `## Tracker (video)`.
  The humans write in `## Humans`. This keeps
  `git pull --rebase` conflict-free.
- **Entry format** (copy the template at the top of the file): date, title, the exact command,
  the commit it ran on, the input data, the numbers (a small table is best), and one or two lines
  on what it means.
- **Real vs simulated.** Never log numbers from a folder with a `SIMULATED` marker as results.
  If you log a dry run, put **SIMULATED** in the title.
- When a milestone lands, also update the status table in section 0.

## 8. Definition of done (each agent, each commit)

- Public API and file formats match this spec exactly.
- Command-line tools run from the repo root.
- `pytest tests/<own folder>` and `pytest tests/test_contract.py` pass.
- Only owned files are changed; new dependencies are in the agent's own requirements file.
- Ambiguities and deviations are listed in the agent's docs file.
- Every result produced is logged in `results.md` (7.1).

## 9. Human tasks and timeline

| # | Task | Who | Blocks |
|---|---|---|---|
| 1 | Run Agent 1 and Agent 2 in parallel | Both | — |
| 2 | Review `data/positions.csv`, print `data/capture/setup_sheets.pdf` | Humans | shoot |
| 3 | Mark camera spots, shoot 30 positions × (ID page + 3 angles) | Humans | ingest |
| 4 | Run `ingest_photos.py` | Agent 2 | batch recognition |
| 5 | Run `batch_recognize` on all 90 photos | Agent 1 | real eval |
| 6 | Run `evaluate.py` and `make_figures.py` | Agent 2 | report |
| 7 | Write the report: method, setup, results, failure analysis | Humans | — |

**Expected results:** the authors report about 15% of ChessReD test boards fully correct, on the
chess set the model was trained on. Our photos use a different set, so expect lower full-board
accuracy, especially at the low angle. Figures 3–5 explain where the errors come from even when
few boards are fully correct.
