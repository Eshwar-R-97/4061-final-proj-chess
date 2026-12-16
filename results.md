# Results log

Lab notebook for the project and the source for the report. Rules (README 7.1):
**append only**, **each agent writes only in its own section**, one entry per result, and log it
in the same commit as the code or data that produced it. Never log numbers from a `SIMULATED`
folder as real results; if you log a dry run, put **SIMULATED** in the title.

### Entry template

```markdown
### YYYY-MM-DD: short title
- **Command:** `python -m scripts.… --…`
- **Commit:** abc1234
- **Data:** what it ran on (e.g. 25 test positions × 3 angles; 20 ChessReD sample images)
- **Result:**

  | metric | value |
  |---|---|
  | … | … |

- **Meaning:** one or two lines. Replaces entry "…" if it supersedes one.
```

---

## Agent 1 (vision)

### 2026-12-14: Input mode and square order on the ChessReD sample
- **Command:** `python -m chessvision.vision.check_sample`
- **Commit:** 0e13001
- **Data:** the 20 ChessReD test-split images in `data/sample/` (3072×3072, varied viewpoints,
  centred square = whole image)
- **Result:**

  | mode | square accuracy | boards fully correct | mean wrong squares | s/image |
  |---|---|---|---|---|
  | **wrap** | **94.1%** | **2/20** | **3.80** | 1.12 |
  | plain | 65.4% | 0/20 | 22.15 | 1.08 |

- **Meaning:** `wrap` is the default (README 4.5 step 2). It is in line with the paper (15.26% of
  boards fully correct and about 3.4 wrong squares per board on their full test split), which also
  confirms the square order. On this Mac, torch's own float→uint8 cast wraps as well, so the
  authors' preprocessing bug is not x86-only.

### 2026-12-14: CPU time per image
- **Command:** `python -m chessvision.vision.check_sample` (timing column)
- **Commit:** 0e13001
- **Data:** 20 sample images, 1024×1024 input, both modes
- **Result:** about 1.1 s per forward pass on an Apple M5 (arm64), torch 2.15.0, CPU only.
- **Meaning:** all 90 shoot photos take under 2 minutes.

### 2026-12-15: First real run: recognition of all 90 shoot photos
- **Command:** `python data/capture/convert_heic.py` then `python -m scripts.batch_recognize`
- **Commit:** f116c43
- **Data:** 30 positions × 3 angles (overhead, tilt, low) shot on an iPhone (5712×4284 HEIC →
  JPEG, portrait after EXIF rotation), our own wooden set, centred square crop, wrap mode
- **Result:** all 90 recognized; 2.76 s CPU per image (Apple M5; includes decoding the 24 MP
  JPEG), 2 min 23 s in total. The board is inside the centred crop in every photo checked.
- **Meaning:** the pipeline runs end to end on real photos. Accuracy: see the Agent 2 entry of the
  same date.

### 2026-12-15: Can preprocessing close the gap to our set? (dev positions only)
- **Command:** scratch script: for each dev photo, centred crop, optionally padded with the mean
  colour so the board fills less of the frame (pad 1.0 / 1.4 / 1.8), optionally grayscale +
  autocontrast (to make brown squares look like ChessReD's black ones); wrap mode
- **Commit:** f116c43
- **Data:** the 5 dev positions (P01, P02, P05, P13, P28) × 3 angles; test positions not used
- **Result** (occupied-square accuracy; all-squares accuracy in brackets):

  | angle | pad 1.0 colour | pad 1.0 gray | pad 1.4 colour | pad 1.4 gray | pad 1.8 colour | pad 1.8 gray |
  |---|---|---|---|---|---|---|
  | overhead | 6.5% (44.4%) | 6.5% (35.0%) | 29.9% (58.8%) | 13.1% (49.4%) | 29.0% (49.7%) | 11.2% (57.8%) |
  | tilt | 23.4% (60.0%) | 29.0% (61.9%) | 25.2% (58.4%) | 15.9% (59.4%) | 21.5% (55.9%) | 14.0% (57.2%) |
  | low | 10.3% (53.8%) | 17.8% (56.6%) | 15.0% (53.8%) | 24.3% (54.1%) | 15.9% (44.7%) | 28.0% (54.4%) |

- **Meaning:** zooming out helps overhead (the board fills the whole crop, unlike ChessReD photos),
  but no variant gets occupied squares above ~30%, against ~94% on ChessReD. The gap is the chess
  set and board (brown wooden board and pieces versus ChessReD's black-and-white mat and set), not
  the preprocessing. Defaults left unchanged; the choice is for the humans (see README section 0).

### 2026-12-15: Recolouring our board to look like ChessReD's (dev positions only)
- **Command:** scratch script, three filters applied after the 1024 px resize, each with and
  without zoom-out (pad 1.4): *strong gray* (grayscale, autocontrast, contrast ×2, unsharp mask);
  *brown→black* (pixels with orange/brown hue, saturation ≥ 0.22 and value ≤ 0.8 set near
  black, the rest grayscale with a strong stretch towards white); *brown→black colour* (same
  mask, the rest kept in colour with contrast ×1.4 and saturation ×1.8 so cream pieces look like
  ChessReD's light wood)
- **Commit:** 99916f1
- **Data:** the 5 dev positions × 3 angles
- **Result** (occupied-square accuracy; all squares in brackets; *orig* = no filter):

  | angle, pad | orig | strong gray | brown→black | brown→black colour |
  |---|---|---|---|---|
  | overhead, 1.0 | 6.5% (44.4%) | 13.1% (40.9%) | 1.9% (61.9%) | 5.6% (49.1%) |
  | overhead, 1.4 | **29.9%** (58.8%) | 6.5% (47.8%) | 4.7% (59.4%) | 5.6% (61.9%) |
  | tilt, 1.0 | **23.4%** (60.0%) | 15.9% (48.1%) | 13.1% (62.8%) | 9.3% (59.4%) |
  | tilt, 1.4 | **25.2%** (58.4%) | 9.3% (55.6%) | 6.5% (59.1%) | 15.0% (57.8%) |
  | low, 1.0 | 10.3% (53.8%) | 13.1% (62.5%) | 11.2% (61.3%) | **17.8%** (57.2%) |
  | low, 1.4 | 15.0% (53.8%) | 6.5% (53.8%) | 15.0% (55.6%) | **17.8%** (59.4%) |

- **Meaning:** turning the brown squares black makes the board look like ChessReD's, but it does
  not help recognise pieces: occupied-square accuracy falls at overhead and tilt and rises only
  slightly at low. The higher all-squares numbers come from predicting more empty squares, not
  from finding pieces. The model's failure is about our pieces and views, not the board's colour.
  No filter adopted.

---

## Agent 2 (engine, data, evaluation)

### 2026-12-11: The 30 test positions
- **Command:** `python -m scripts.select_positions` (seed 4061)
- **Commit:** 40d3be5
- **Data:** 174 finished classical games from two Lichess broadcasts (Kazakhstan Chess Cup 2026
  Finals, 8th Yerevan Open 2026), cached in `data/capture/source_games.pgn`; 13,272 candidate
  positions from ply 16 on.
- **Result:**

  | property | count | required |
  |---|---|---|
  | crowded (≥ 24 pieces) / mid (14–23) / sparse (≤ 13) | 10 / 10 / 10 | 10 / 10 / 10 |
  | Black to move | 16 | ≥ 8 |
  | castling rights | 5 | ≥ 4 |
  | legal en passant | 2 | ≥ 2 |
  | positions per game | 1 | ≤ 1 |
  | dev / test | 5 / 25 | 5 / 25 |

- **Meaning:** all constraints of README 5.3 are met. Waiting for human review before the shoot.

### 2026-12-11: Validity rules never reject a real position
- **Command:** `pytest tests/engine/test_legality.py`
- **Commit:** b919f8c
- **Data:** every position after every move of the 174 source games; the 20 ChessReD sample
  labels; the 30 selected positions.
- **Result:**

  | set | positions | flagged invalid |
  |---|---|---|
  | real-game positions | 15,897 | 0 |
  | ChessReD sample labels | 20 | 0 |
  | selected positions | 30 | 0 |

- **Meaning:** the reachability rules (README 5.6, item 3) are necessary conditions in practice
  as well as on paper: a board that fails them is a misread, not an unusual game.

### 2026-12-11: How many misreads the validity rules catch
- **Command:** scratch script (random corruptions of the source-game positions, seeds 0–1),
  same functions as `chessvision.engine.build_board`
- **Commit:** b919f8c
- **Data:** 20,000 single-square corruptions of random real-game positions (random square, random
  wrong class); 1,500 random real-game positions from ply 16 rotated 90°, 180° and 270°; 13,113
  positions from ply 16 for the upside-down warning.
- **Result:**

  | misread | caught by python-chess only | caught with new rules | correct rotation hinted |
  |---|---|---|---|
  | one wrong square | 34.4% | 38.0% | n/a |
  | board turned 90° | n/a | 93% | 93% |
  | board turned 270° | n/a | 93% | 93% |
  | board turned 180° | n/a | 20% | 20% |

  Upside-down **warning** (heuristic, does not make a position invalid): fires on 95% of boards
  turned 180° and on 1.6% of real positions.
- **Meaning:** validity catches only about a third of single-square errors, because most (knight
  ↔ bishop, empty ↔ piece) still give a legal board. So "valid" does not mean "read correctly",
  and the report should say so: the move-agreement metric, not validity, is the real test. Sideways
  photos are almost always caught. Upside-down photos mostly need the warning.

### 2026-12-11: Evaluation and figures run end to end (SIMULATED)
- **Command:** `python -m tests.engine.make_fake_results` then
  `python -m scripts.evaluate --recognition-dir results/fake/recognition --out results/fake/eval`
  then `python -m scripts.make_figures --eval-dir results/fake/eval --recognition-dir results/fake/recognition --out results/fake/figures`
- **Commit:** b919f8c
- **Data:** SIMULATED recognition results (random corruptions with made-up error rates per angle)
- **Result:** all output files and the 5 figures + table are produced in about 30 s (Stockfish 19,
  depth 18); every figure is stamped SIMULATED DATA. No numbers are reported: they are invented.
- **Meaning:** the evaluation is ready for Agent 1's real output; only the input folder changes.

### 2026-12-14: Validity checks and review aid on real model errors
- **Command:** scratch script: `recognize()` on every sample image, then
  `build_board(placement, GameState(turn))` for both sides to move, and `least_confident(rec, 5)`
- **Commit:** 0e13001
- **Data:** the 20 ChessReD sample images, wrap mode
- **Result:**

  | | count |
  |---|---|
  | boards with at least one wrong square | 18 / 20 |
  | of those, flagged invalid (with either side to move) | 6 / 18 |
  | wrong squares that are among the 5 least-confident squares | 41 / 76 (54%) |

  All 6 invalid boards were caught by king rules (missing or extra king); no board was caught by
  the reachability rules alone.
- **Meaning:** on real errors, validity flags a third of the wrong boards, and the review aid
  points at about half of the wrong squares. "Valid" must not be read as "correct" in the report.

### 2026-12-15: The 30 test positions, reselected for our incomplete set
- **Command:** `python -m scripts.select_positions --refresh --keep <old positions.csv>`
  (default `--missing R r p`, seed 4061), then `python -m scripts.make_setup_sheets`
- **Commit:** 0e550d2
- **Data:** our physical set is missing one White rook, one Black rook and one Black pawn. 16 of
  the old 30 positions needed one of them. Source widened to 738 finished classical games from
  11 Lichess broadcasts; 30,122 candidate positions that fit the set.
- **Result:**

  | property | count | required |
  |---|---|---|
  | kept from the old 30 / new | 14 / 16 | n/a |
  | crowded / mid / sparse | 10 / 10 / 10 | 10 / 10 / 10 |
  | Black to move | 18 | ≥ 8 |
  | castling rights | 4 | ≥ 4 |
  | legal en passant | 2 | ≥ 2 |
  | dev / test | 5 / 25 (dev = P01, P02, P05, P13, P28) | 5 / 25 |
  | pieces per position, P01 → P30 | 26 → 5 | n/a |
  | pieces to put back between consecutive positions | 56 in total, at most 4 at once | n/a |

- **Meaning:** replaces the entry "The 30 test positions" (2026-12-11). With only one rook per
  side, crowded positions are rarer (only 77 of the 738 games have one), so the crowded group
  always has a rook pair traded early; worth one sentence in the report.

### 2026-12-15: First real evaluation: the model does not transfer to our set
- **Command:** `python -m scripts.evaluate` (test split) and `--split all`, then
  `python -m scripts.make_figures`
- **Commit:** f116c43
- **Data:** the 25 test positions × 3 angles (and all 30 for the `--split all` row)
- **Result** (test split; 95% Wilson upper bound for 0/25 is 13.3%):

  | angle | boards fully correct | occupied squares right | empty squares right | invalid | move agrees |
  |---|---|---|---|---|---|
  | overhead | 0/25 | 6.3% | 53.8% | 25/25 | 0/25 |
  | tilt | 0/25 | 11.0% | 80.3% | 25/25 | 0/25 |
  | low | 0/25 | 6.8% | 77.9% | 25/25 | 0/25 |

  All 30 positions: 6.4% / 13.5% / 7.5% occupied squares right (overhead / tilt / low).
  Checks that rule out a bookkeeping error: predictions agree with the new positions better than
  with the old list (overhead 41.7% vs 40.2% of all squares, tilt 61.6% vs 56.7%, low 58.1% vs
  56.0%) and better than with any rotation of the board. Typical failures: pieces invented on empty
  squares (44 pieces predicted for the 5-piece P30 overhead), and colours swapped (P30 low reads
  the black king and bishop as white).
- **Meaning:** on ChessReD the same code gets 94% of squares; on our set it gets almost nothing.
  The pretrained end-to-end model has learned ChessReD's single set and board, not chess pieces
  in general. McNemar tests are uninformative (no successes at any angle). This is the main
  result for the report unless the humans decide to change the setup.

---

## Tracker (video)

### 2026-12-15: Tracker on synthetic video (code validation, not evaluation)
- **Command:** `pytest tests/tracker` and a scratch script with
  `chessvision.tracker.synth.make_video` (drawn board in perspective, skin-coloured blob as the
  hand, sensor noise and exposure flicker), `track(..., truth=moves)` (oracle) and `track(...)` (free)
- **Commit:** fffc8c9
- **Data:** SYNTHETIC: the 74 plies of the test game (data/game/moves.csv), 8 fps
- **Result:**

  | video | oracle per-move | free run |
  |---|---|---|
  | normal pace (1.5 s pauses) | 74/74 | all 74 exact |
  | short pauses (0.6 s) | 74/74 | all 74 exact |
  | two moves without a pause, 4 times | 73/74 | first error at ply 32 (see below) |
  | normal pace, with the MediaPipe hand check on | 74/74 | all 74 exact |

  The one miss: 16...f5 and 17.exf6 (en passant) played without a pause were read as 16...f6
  17.exf6, which leads to the **same position**; no system can tell these apart from the end
  states. The board is right afterwards.
- **Meaning:** the matcher handles castling, en passant, promotion, ambiguous captures (15...Ndxe5,
  two knights can take) and pairs of moves. Problems found and fixed on the way (docs/tracker.md):
  noise counted as motion, a resting hand accepted as a finished move (consistency check +
  reference refresh), pair search not triggered when a pair changes only 2 squares. Real numbers
  need the recorded game.

### 2026-12-16: Real recordings: first tracking run and script check
- **Command:** `python data/capture/convert_mov.py`; corners found automatically
  (`refine_corners`, checked visually for all 7 takes); `python -m scripts.viewer --videos data/capture/videos`
  (tracking with the MediaPipe hand check, then `scripts/check_game.py` logic against data/game/moves.csv)
- **Data:** our 7 iPhone recordings (1080×1920 portrait, 30 fps, 1–11 min), data/capture/videos/ (gitignored);
  ground truth for the deliberate errors in data/capture/deliberate_errors.csv
- **Result:**

  | take | length | follows the script for | first deviation reported |
  |---|---|---|---|
  | successful | 10:40 | 70 / 74 plies | ply 71 (36. Rh6 read for 36. Re7+), 10:24 |
  | long_error_1 | 4:24 | 29 | ply 30: 15...Ncxe5 for 15...Ndxe5, 3:21: **the deliberate error, confirmed by the player** |
  | long_error_2 | 4:26 | 24 | ply 25: 13. Qc2 for 13. Ng3, 4:24 |
  | longest_error_1 | 7:47 | 12 | ply 13: 7. Rc1 for 7. cxd5, 1:48 (+ several unexplained stretches) |
  | Short_error_1 | 1:07 | 6 | ply 7: 4. Nh3 for 4. Nf3, 0:47 |
  | Short_error_2 | 2:26 | 19 | ply 20: 10...Nc6 for 10...Bb7, 2:00 |
  | short_error_3 | 1:08 | 9 | ply 10: 5...b6 for 5...O-O, 0:56 |

  Automatic contrast filter: "none" chosen on 6 takes, CLAHE on `successful` (separability 2.35 vs 1.83).
  Separability on real video (1–7) is far below synthetic (~15): the real task is harder.
- **Meaning:** on the full real game the tracker followed 70 of 74 plies in its own (free) run,
  including both castles, en passant and the promotion. The long_error_1 deviation is the
  hardest kind (which knight captured on e5, both moves legal, same destination) and was found
  at the right move. The other deviations still need the player's notes to say whether each is
  the planned error or a tracker error. Per-move (oracle) accuracy and the baseline: eval_tracking
  on `successful`, running.

### 2026-12-16: MAIN RESULT: full real game, per-move accuracy and the baseline
- **Command:** `python -m scripts.eval_tracking data/capture/videos/successful.mp4 --with-model`
  (14 min on the laptop); output in results/tracking/successful/ (eval_summary.md, eval_moves.csv)
- **Commit:** 185cbd1
- **Data:** our recording `successful` (10:40, the whole scripted game, 74 plies, stand-ins as in
  RECORDING.md); truth data/game/moves.csv
- **Result:**

  | variant | per-move (oracle) | 95% CI | correct before first error (free run) | captures | castling | en passant | promotion | quiet |
  |---|---|---|---|---|---|---|---|---|
  | ours + hand check (auto filter: CLAHE) | **73/74 (98.6%)** | 92.7–99.8% | **70** | 16/16 | 2/2 | 1/1 | 1/1 | 53/54 |
  | ours, motion only | 73/74 | 92.7–99.8% | 70 | 16/16 | 2/2 | 1/1 | 1/1 | 53/54 |
  | ours, no contrast filter | 72/74 | 90.7–99.3% | 45 | 16/16 | 2/2 | 1/1 | 1/1 | 52/54 |
  | tracker with the recent model's evidence | 3/74 (4.1%) | 1.4–11.3% | 0 | 0/16 | 0/2 | 0/1 | 0/1 | 3/54 |
  | recent model alone, per quiet frame | 0/63 boards exact; 39.8% of squares, 8.1% of occupied squares (stand-ins excluded) | | | | | | | |

  Paired (McNemar, same plies): ours vs the recent model's evidence p = 1.7e-21 (70 plies right
  only with ours, 0 only with the model). Hand check vs motion only: identical (p = 1). Filter vs no
  filter: 73 vs 72 per move (p = 1), but the free run lasts 70 plies with the filter and 45
  without (one extra early error, after which the free run is off the script).
  The one miss: ply 71, 36. Re7+ read as 36. Rh6 (e6h6) at 10:24.
- **Meaning:** following the game with rules plus square-level evidence works on real video of
  our set: 98.6% of moves, every capture, both castles, en passant and the promotion. The recent
  end-to-end model, given the same frames, the same rules and the same matcher, gets 4%: its
  per-square predictions on our pieces are too wrong for the legal-move constraint to rescue.
  On this video the hand detector changed nothing (motion alone already caught the hands; a
  harder test is the fast-play/lingering-hand takes). The automatic contrast filter's per-move
  benefit is not significant (one ply), but it avoided the error that cut the no-filter free run
  to 45 plies. One full game: the CIs are wide.

### 2026-12-16: Correction to the main result: the last two moves of `successful` were played off-script
- **Command:** rescored results/tracking/successful/eval_moves.csv on plies 1–70 (no re-run)
- **Data:** the player reports messing up the last two moves of the `successful` take, so plies
  71–74 of the script are not what was played (data/capture/deliberate_errors.csv). The only
  "miss" in the entry above (ply 71) is therefore not a tracker error.
- **Result** (plies 1–70, played as scripted):

  | variant | per-move (oracle) | 95% CI | free run |
  |---|---|---|---|
  | ours + hand check | **70/70 (100%)** | 94.8–100% | all 70 exact |
  | ours, motion only | 70/70 | 94.8–100% | all 70 exact |
  | ours, no contrast filter | 69/70 (98.6%) | 92.3–99.7% | first error ply 46 (23...Kh8 read as Qg5) |
  | tracker with the recent model's evidence | 3/70 (4.3%) | 1.5–11.9% | first error ply 1 |

  What the tracker read for the off-script ending: 36. Rh6 Kxh6 37. Qe6+ Kg7 (legal; to be
  confirmed by the player, then plies 71–74 can be scored against what was really played).
- **Meaning:** on every ply of the real game that followed the script, the tracker was right, and
  it followed the whole 70-ply game on its own without an error. The contrast filter's one
  rescued ply (23...Kh8) is the difference between a perfect free run and one that breaks at 46.
  The report should use this table, not the 74-ply one, and say why.

### 2026-12-16: How noisy is the per-square state reading on real video? (decides against a "drift correction" step)
- **Command:** scratch script: `track(successful.mp4, truth=moves[:70], keep_evidence=True)`, then at every
  accepted quiet moment compare argmax P(empty/white/black) per square with the true position
- **Data:** our `successful` take, plies 1–70 (tracked position correct throughout)
- **Result:** state reading disagrees with the (correct) position at 33 of 63 quiet moments
  (≥ 2 squares: 9; ≥ 3: 2; max 5 squares, at confidence ~1.0, around ply 45 on f4–g5).
  Most often wrong: g1 (20 times; after castling, tall white king), then f1 (4), c8 (3), h1 (3).
- **Meaning:** a periodic "does the state agree with the camera?" check that edits the position
  would raise a false alarm at about half of all quiet moments, and a persistent systematic one
  on g1, so it could corrupt a correct game. Not built. Tracking is nevertheless perfect because
  the matcher relies mainly on *which squares changed* and on legality, not on absolute state.
  For future work, error recovery should be a search over alternative legal histories with a high
  acceptance bar, validated on takes with known errors.

### 2026-12-16: Our results in the paper's own metrics (comparison with Masouris & van Gemert, Table 3)
- **Command:** `python -m scripts.paper_comparison` (then `python -m scripts.make_paper_figure`)
- **Data:** 20 ChessReD test images; our 75 photos; the 61 still frames of `successful` where the
  tracker accepted a move (plies 1–70). Paper numbers verbatim in docs/report/paper_numbers.md.
- **Result** (mean incorrect squares / boards with no mistakes / ≤1 mistake / per-square error):
  paper ResNeXt on ChessReD 3.40 / 15.26% / 25.92% / 5.31%; our rerun on 20 ChessReD images
  3.80 / 10.0% / 20.0% / 5.94%; ResNeXt on our photos 29.43 / 0% / 0% / 45.98% (overhead 58.8%,
  tilt 38.1%, low 41.0% of squares wrong); ResNeXt on our video frames 37.92 / 0% / 0% / 60.60%;
  **our tracker on the same frames 0.00 / 100% / 100% / 0.00%**. Model per piece type on video:
  exact class ≤ 34%, queens/black king ~0%, 42% of empty squares called occupied. Tracker reads
  each move 0.53 s after the hand leaves (all 61 moments); 5.9–9.5× real time with hands on CPU
  (load-dependent); the model takes 1.3–1.8 s per frame.
- **Meaning:** we reproduce the paper on its data (5.9% vs 5.3% square error), so the model's
  failure on our set (46–61%) is a transfer failure, mirroring the paper's own Chesscog drop
  (93.9% → 2.3% boards). Following the game instead of recognising pieces gives perfect boards on
  the same frames. Full tables: results/paper_comparison/summary.md.

---

## Humans

_Shoot notes, decisions, and anything for the report._
