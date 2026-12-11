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

_No entries yet. Expected first entries: wrap vs plain input mode on the 20 sample images
(README 4.5 step 2), crop decision on P01–P05, CPU time per image._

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

---

## Humans

_Shoot notes, decisions, and anything for the report._
