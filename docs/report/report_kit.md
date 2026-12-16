# Report kit: everything the report needs, in one place

Written 2026-12-16 after the real recordings were tracked. Every number below is verified and has
its source file. The prose draft is `docs/report/draft.md`; raw notes are `docs/report/notes.md`.
Report: 2,000–3,000 words including captions (hard limit), due Dec 21, 11:59 pm.
Count words with `python -m scripts.wordcount docs/report/draft.md`.

---

## 0. Still needed from us before the report is final

| What | Why | Where it goes |
|---|---|---|
| What was deliberately done wrong in long_error_2, longest_error_1, Short_error_1, Short_error_2, short_error_3 | Turns Table 3 into a measured detection rate (now 1 of 6 takes confirmed) | Table 3, `data/capture/deliberate_errors.csv` |
| What was actually played at the end of `successful` (the tracker read 36. Rh6 Kxh6 37. Qe6+ Kg7) | If confirmed, the tracker read all 74 plies as played | Section 4.4 text |
| Peer feedback from Dec 10 and what we changed | Rubric asks for it in the reflection | Section 4.6 |
| Were exposure/focus locked on the phone? (playbook said HDR off, Auto FPS off) | The draft claims "exposure and focus locked" | Section 4.2 |
| Demo clip link (optional) | `python -m scripts.render_tracking data/capture/videos/successful.mp4` → upload, link | Section 4.4 |


**Optional extra recordings that would strengthen the comparison with the paper** (each 10–15 min):
| Recording | What it answers | Why it matters for the comparison |
|---|---|---|
| A partial game (~20 plies) with the phone **tilted** (~35°, like the tilt photos) | Does the tracker still work at an oblique angle? (`eval_tracking --tilt`) | The paper's model handles any angle; ours is only tested overhead. This is the most obvious reviewer question. |
| A **second full game** (any game; the playbook game again is fine) | Tighter confidence interval (70/70 → lower bound 94.8%; 140/140 → ~97.3%) | One game is our weakest point statistically |
| A take with a **lighting change** (lamp on/off mid-game) | Robustness of the online update | Their dataset has varied light; we claim drift handling without evidence |

**Other deliverables still to do**
| Deliverable | Status | Next step |
|---|---|---|
| Report (2,000–3,000 words) | draft 1,937 words with placeholders; everything to fill it is in this file | fill sections 4.2–4.6 from the tables below, then `python -m scripts.wordcount docs/report/draft.md` |
| Poster (individual) | not started | layout below (section 7) |
| Demo clip | not made | `python -m scripts.render_tracking data/capture/videos/successful.mp4`, upload, link |
| Code zip + README | waiting (you asked not to zip yet) | at the end, after the last code change |

---

## 1. Headline results (say these in the abstract/intro and on the poster)

1. **On the real game, the tracker read every move that was played as scripted: 70 of 70 plies
   (95% CI 94.8–100%), including all 16 captures, both castles, the en passant capture and the
   promotion. Left to run on its own from the start position, it followed all 70 without a single
   error.** (`results.md` 2026-12-16 "Correction to the main result"; `results/tracking/successful/eval_moves.csv`)
2. **The recent published method [1], given the same frames, the same rules and the same move
   matcher, got 3 of 70 (4.3%, CI 1.5–11.9%); alone, frame by frame, it got 0 of 63 boards
   exactly right and 8.1% of occupied squares.** Paired McNemar ours vs it: 70 vs 0 discordant,
   p = 1.7 × 10⁻²¹. (`results/tracking/successful/eval_summary.md`)
3. **On our photos the recent method got 0/25 boards at every viewpoint** (95% CI 0–13%) and
   6–11% of occupied squares, against 94.1% of squares on its own dataset (ChessReD).
   (`results/figures/table1_summary.md`, `results.md` 2026-12-15)
4. **The tracker caught a real deliberate mistake on its own**: in take long_error_1 the wrong
   knight captured on e5 (15...Ncxe5 instead of Ndxe5); the tracker reported exactly that move at
   3:21.1. The player confirmed it. (`data/capture/deliberate_errors.csv`, `results/tracking/long_error_1/check.txt`)
5. **Ablation: the automatic contrast filter matters on real video.** Without it the tracker
   misreads 23...Kh8 (dark king onto a dark square) as 23...Qg5 and its free run breaks at ply 46;
   with it the free run is perfect to ply 70. Per-move accuracy 70/70 vs 69/70 (not significant
   on its own, p = 1). The hand detector made no difference on this take (70/70 either way).
6. **Why it works:** the per-square empty/white/black reading alone is wrong somewhere at 33 of
   63 still moments (≥ 2 squares at 9), yet tracking is perfect, because decisions rest on *which
   squares changed* plus *legality*, not on recognising what is on each square.
   (`results.md` 2026-12-16 "How noisy is the per-square state reading")

---

## 2. Tables (ready to paste)

### Table 1. The recent method [1] on our 25 held-out photo positions
| Viewpoint | Boards fully correct | 95% CI | Occupied squares correct | Empty squares correct | Illegal positions |
|---|---|---|---|---|---|
| Overhead | 0/25 | 0–13% | 6.3% | 53.8% | 25/25 |
| Tilted (~35°) | 0/25 | 0–13% | 11.0% | 80.3% | 25/25 |
| Low (~65°) | 0/25 | 0–13% | 6.8% | 77.9% | 25/25 |

Same model on 20 ChessReD test images (its own data): 94.1% of squares correct.
Source: `results/figures/table1_summary.md`, `results/eval/summary.csv`.

### Table 2. Tracking the recorded game (70 plies played as scripted)
| Method | Per-move accuracy (95% CI) | Correct before first error (on its own) | Captures | Castling | En passant | Promotion |
|---|---|---|---|---|---|---|
| Ours (motion + hand check) | **70/70, 100% (94.8–100)** | **70 / 70** | 16/16 | 2/2 | 1/1 | 1/1 |
| Ours, motion only | 70/70, 100% (94.8–100) | 70 / 70 | 16/16 | 2/2 | 1/1 | 1/1 |
| Ours, no contrast filter | 69/70, 98.6% (92.3–99.7) | 45 / 70 | 16/16 | 2/2 | 1/1 | 1/1 |
| Tracker using the recent model's evidence [1] | 3/70, 4.3% (1.5–11.9) | 0 / 70 | 0/16 | 0/2 | 0/1 | 0/1 |
| Recent model alone, per still frame [1] | 0/63 boards exact; 8.1% of occupied squares | n/a | | | | |

Per-move accuracy = "oracle" mode: the tracker is reset to the true position after every move,
so each move is scored on its own. "Correct before first error" = "free" mode, as a user would
use it. Squares holding stand-ins are not scored for the recent model.
Sources: `results/tracking/successful/eval_moves.csv` (plies 1–70), `results.md` 2026-12-16.
Note: the full 74-ply table in `eval_summary.md` counts the last two (off-script) moves as
errors; do not use it, and say in one sentence why the last 4 plies are excluded.

### Table 3. Does the system notice when a take leaves the script?
| Take | Length | Follows the script for | First deviation the system reports | Played deliberately (truth) | Verdict |
|---|---|---|---|---|---|
| successful | 10:40 | 70 plies | ply 71 at 10:24: 36. Rh6 for 36. Re7+ | last two moves messed up by accident | correct (deviation location) |
| long_error_1 | 4:24 | 29 plies | ply 30 at 3:21: 15...Ncxe5 for Ndxe5 | wrong knight captured on e5 | **correct, confirmed** |
| long_error_2 | 4:26 | 24 plies | ply 25 at 4:24: 13. Qc2 for Ng3 (+ an unexplained change at 4:18.7) | [[ask]] | |
| longest_error_1 | 7:47 | 12 plies | ply 13 at 1:48: 7. Rc1 for cxd5 | [[ask]] | |
| Short_error_1 | 1:07 | 6 plies | ply 7 at 0:47: 4. Nh3 for Nf3 | [[ask]] | |
| Short_error_2 | 2:26 | 19 plies | ply 20 at 2:00: 10...Nc6 for Bb7 | [[ask]] | |
| short_error_3 | 1:08 | 9 plies | ply 10 at 0:56: 5...b6 for O-O | [[ask]] | |

Source: `results/tracking/<take>/check.txt`. Fill the last two columns once the deliberate
errors are known; if the reported ply and move match what was done, the system located the
deviation correctly.

---

### Table 4. Comparison with the paper, in the paper's own metrics (its Table 3)
| Method, data | boards | mean incorrect squares / board | boards with no mistakes | boards with ≤ 1 mistake | per-square error |
|---|---|---|---|---|---|
| *Paper:* ResNeXt [1] on ChessReD (its own chess set) | 2,129 | 3.40 | 15.26% | 25.92% | 5.31% |
| *Paper:* Chesscog (previous method) on ChessReD | 2,129 | 42.87 | 2.30% | 7.79% | 73.64% |
| ResNeXt [1], our rerun on 20 ChessReD test images | 20 | 3.80 | 10.0% | 20.0% | 5.94% |
| ResNeXt [1] on our photos (25 positions × 3 viewpoints) | 75 | 29.43 | 0% (CI 0–5%) | 0% | 45.98% |
| … overhead / tilted / low | 25 each | 37.64 / 24.40 / 26.24 | 0% each | 0% each | 58.81% / 38.12% / 41.00% |
| ResNeXt [1] on our video, still frames | 61 | 37.92 | 0% (CI 0–6%) | 0% | 60.60% |
| **Our tracker, same 61 video frames** | 61 | **0.00** | **100% (CI 94–100%)** | **100%** | **0.00%** |

Source: `results/paper_comparison/summary.md` (`python -m scripts.paper_comparison`); paper numbers
verbatim in `docs/report/paper_numbers.md`. Figure: `results/figures/fig_paper_comparison.png`.
Stand-in squares are not scored for the model (out of the denominator too).

**How to say it (report 4.4/4.5 and poster):**
- *We reproduced their result on their data* (5.94% vs 5.31% per-square error; 3.80 vs 3.40
  incorrect squares per board; the difference is within what 20 images allow). So the failure on
  our set is not a bug in our use of their model.
- *On our set the same model is about 8–11× worse per square* (46% of squares wrong on photos,
  61% on video frames, vs 5.3%) and *never gets a board right* (0 of 136 boards).
- *The paper itself shows the same pattern one generation earlier*: Chesscog went from 93.86%
  perfect boards on its own synthetic data to 2.30% on ChessReD. Methods trained on one chess set
  fail on the next; the authors name the single chess set as their main limitation (Sec. 6.1).
- *Our tracker on the same frames: 0 incorrect squares on all 61 boards.* Not because it
  recognises pieces better (it does not recognise piece types at all) but because it follows the
  game: it needs only "changed?" and "empty/white/black", learned from the first frames.
- *Fairness caveats to state:* different tasks (one photo vs a video from the start position);
  our tracker needs a fixed camera and the start of the game, their model needs neither; the
  paper's test set is 2,129 images, ours 75 photos + 61 frames of one game (CIs given); we did not
  retrain their model on our set (no labelled data for it — that is the point).

### Finer-grained results (pick 2–3 for the report, more for the poster)
From `results/paper_comparison/summary.md` unless noted.
- **Viewpoint (model, photos):** tilted 38% and low 41% of squares wrong, overhead worst at 59%.
  Overhead is the angle our tracker uses, and the one the model handles worst on our set.
- **Number of pieces (model, photos):** 9.7% of occupied squares right with 22–26 pieces, 7.0%
  with 13–20, 5.3% with 5–12. The paper's own marking ablation also falls from early to end game
  (100% → 60% → 40%).
- **Game phase (model, video):** 63% of squares wrong in plies 1–29, 59% in plies 30–70: no phase
  where it works.
- **Per piece type (model, video):** exact class right for at most 34% of any piece type (black
  knights); 0–2% for both queens, the black king and black bishops; even the colour is right for
  only 3–56% depending on the piece; 42% of *empty* squares are called occupied (mostly "black
  pawn"). This is the reason the model's evidence cannot drive the tracker (Table 2: 3/70).
- **Per move type (tracker, Table 2):** captures 16/16, castling 2/2, en passant 1/1, promotion
  1/1, quiet moves 50/50.
- **Delay (tracker):** every move was read 0.53 s after the hand left the board (all 61 still
  moments): the 0.5 s stillness window plus one frame. Near real time for a user.
- **Speed (tracker, CPU laptop, two runs, depends on load):** 7.7–12.9× faster than real time with
  motion only, 5.9–9.5× with the hand check; the authors' model needs 1.3–1.8 s per frame on the
  same CPU (under one board per second, without any tracking). Quote "at least 6× real time".
- **Hands:** a hand was over the board in 17% of sampled frames; only 1.6% of frames (2 stretches
  ≥ 0.5 s) had a hand over the board while motion alone said "still" — the only moments the hand
  check can matter, which is why it made no difference on this take (Table 2).
- **Per-square reading noise (tracker):** at 33 of 63 still moments at least one square's
  empty/white/black reading is wrong (most often g1), yet 70/70 moves: decisions rest on change +
  legality (`results.md` 2026-12-16).
- **Contrast filter:** auto-selected CLAHE (separability 2.35 vs 1.83); without it, one misread
  (23...Kh8) and the free run ends at ply 46 instead of 70 (Fig. 6).
- **Deviation detection (Table 3):** first deviation located in every take; 1 confirmed so far.

## 3. Figures

All are committed. Photo figures are JPEG (small). Use at most ~6 in the report; captions count
towards the word limit, so keep them to 1–2 sentences.

| # in report | File | Caption (ready) | Section |
|---|---|---|---|
| Fig. 1 | `results/figures/fig1_examples.png` | Our set from the three photo viewpoints, and the recent model's predicted boards: plausible but wrong at every angle. | 4.2 / 4.4 |
| Fig. 2 | `results/figures/tracking/figT1_system.png` | System overview. External components (MediaPipe hand detector, python-chess, Stockfish) are marked. | 4.3 |
| Fig. 3 | `results/figures/tracking/figT2_evidence.jpg` | How a move is found (real video): the last accepted board, the current still frame, and the probability that each square changed; orange = squares of the chosen move. Castling changes four squares; en passant empties f5, which is not the destination; the promotion and the recapture were made in one pause and read as a pair. Changes no legal move explains (bottom right, row 3: an arm's shadow) are ignored; the promotion piece cannot be seen (margin 0 vs a rook), so a queen is assumed. | 4.3 / 4.4 |
| Fig. 4 | `results/examples/fig_examples.jpg` | Real frames before and after a move (board-view crop, White at the bottom), and the move the tracker read. Rows: castling; en passant; promotion and recapture read as a pair; a deliberate mistake (wrong knight) reported as played. | 4.4 |
| Fig. 5 | `results/examples/ex6_model.jpg` | The same real frame read by the recent model [1]: 6 of 28 pieces right (red = wrong); our tracker had the position right. | 4.4 |
| Fig. 6 | `results/examples/ex5_filter.jpg` | The one failure on the real game, without the contrast filter: the dark king moving onto a dark square (23...Kh8) is read as 23...Qg5. With the filter it is read correctly. | 4.4 failures |
| Fig. 7 (or poster) | `results/figures/fig_paper_comparison.png` | Our results in the paper's metrics: per-square error and boards with no mistakes, for the numbers the paper reports on its own data (green), the paper's model on our chess set (orange) and our tracker (blue). | 4.4 / 4.5 |
| optional | `results/figures/tracking/figT3_comparison.png` | Per-move accuracy by method and by move type (same data as Table 2; use the table OR this, not both). | 4.4 |
| optional | `results/figures/fig5_error_heatmap.png`, `fig4_confusion.png` | Where on the board / which pieces the recent model gets wrong on our photos. | 4.4 |

Single examples for the poster: `results/examples/ex1_castle.jpg`, `ex2_en_passant.jpg`,
`ex3_promotion.jpg`, `ex4_error_caught.jpg`. Screenshot of the viewer (video next to the tracked
board, hands/moves timeline) is a good poster centrepiece:
`python -m scripts.viewer --videos data/capture/videos --serve`, open `successful.mp4`.

Regenerate: `python -m scripts.make_examples` (needs the board-view videos:
`python -m scripts.make_board_videos`) and
`python -m scripts.make_tracking_figures data/capture/videos/successful.mp4 --out results/figures/tracking`.

---

## 4. Section by section (rubric 4.1–4.6)

### 4.1 System and contribution: draft is fine; add one sentence of result
- Add: "On a full recorded game it read all 70 moves that were played as scripted, while the
  recent method managed 3."
- Ours vs others' parts are already listed; keep.

### 4.2 Data: corrections to the draft
- Video: portrait 1080×1920, 30 fps iPhone, phone fixed overhead; the board appears sideways in
  the frame (handled by the corner calibration). [[confirm exposure/focus lock]]
- Seven takes, all ours: one complete game (`successful`, 10:40) and six takes that leave the
  script on purpose (1–8 min) to test whether the system notices (Table 3). Replace the
  "[[Optional extra recordings ...]]" placeholder with this.
- The last two moves of the complete game were played wrongly by accident; we score the 70 plies
  played as scripted.
- Stand-ins: dark ones for the a8 rook and d7 pawn, a light coin for the a1 rook, a light knight
  as the promoted queen. The tracker needs only the colour; stand-in squares are not scored for
  the recent model.
- Figure 1 caption: use a board-view frame (e.g. from `results/examples/ex1_castle.jpg`, first panel).

### 4.3 Method: keep the draft; add the two real-video details
- Change is measured as the fraction of pixels in a square that changed (minus the board-wide
  median), robust to pale pieces on light squares.
- A contrast filter (CLAHE on the L channel) is chosen automatically per video from the start
  position by leave-one-out separability; on `successful` it chose CLAHE (2.35 vs 1.83 for none).
- Display only: each video is also warped to a board-view (White at the bottom) for the viewer
  and figures.

### 4.4 Results: fill the placeholders
- Table 1 and Table 2 above.
- Text for the placeholder after Table 2: "On every move of the recorded game that followed the
  script, the tracker was right (70/70, 95% CI 94.8–100%), and running on its own it followed the
  whole game without an error. Using the recent model's per-square predictions in the same tracker
  gives 3/70 (p = 1.7 × 10⁻²¹, McNemar). The hand detector changed nothing on this take: motion
  alone already rejected every frame with a hand in it."
- Text for "why the model-evidence variant performs as it does": "Its per-square predictions are
  confidently wrong on our pieces (8.1% of occupied squares right), so the change it reports is
  noise, and the legal-move constraint has nothing correct to choose from."
- Figure 3/4 sentence: castling changes four squares; en passant removes a pawn from a square
  that is not the destination (f5); the promotion and Black's immediate recapture happened within
  one pause and were read as a legal pair.
- Section 4.3 "Where it fails" (replace the placeholder): no error on the scripted part of the
  real game. The informative failures are (a) without the contrast filter, 23...Kh8, a dark king
  onto a dark square, is misread as 23...Qg5 and the free run breaks at ply 46 (Fig. 6): the
  *evidence* component, low piece/square contrast; (b) the per-square reading is noisy (33 of 63
  still moments have at least one wrong square, most often g1 with the tall white king after
  castling), harmless because the matcher relies on change and legality; (c) a fundamental limit:
  16...f5 17.exf6 e.p. played without a pause ends in the same position as 16...f6 17.exf6; it
  cannot be told apart from end states (seen on synthetic video; the board is right afterwards);
  (d) Table 3: how the system reports a take leaving the script. [[fill after user notes]]
- Demo link: [[upload clip or drop the sentence]].
- Synthetic videos were for development only (74/74, 74/74 fast, 73/74 no-pause): one sentence
  at most, clearly labelled as validation, not evaluation.

### 4.5 Relation to published work: the draft is fine
- One added sentence: "On the same frames, the rules plus change evidence did 70/70 where the
  end-to-end recognition did 3/70: knowing the history of the game substitutes for recognising
  pieces."

### 4.6 Reflection and limitations: additions
- [[Peer feedback from Dec 10]].
- We considered adding a periodic "does the board agree with the camera?" correction and decided
  against it: on real video the absolute reading disagrees with a *correct* position at about half
  of the still moments, so it would introduce errors. Error recovery should instead re-search
  recent legal histories, with a high bar (future work).
- Recording lessons: the board shifted between takes (corners are found per take), a take can go
  wrong part-way (resume from any ply), stand-ins only need the right colour.
- Limitations already in the draft stay: needs the start position, fixed camera, queen assumed for
  promotions, one set, one room, one complete game (wide CIs).

---

## 5. Draft lines that are now wrong (fix while filling)

| Draft says | Should say |
|---|---|
| "one complete tournament game ... 37 moves" (Data) | add: 7 takes; the complete take's last two moves were off-script, 70 plies scored |
| "[[Optional extra recordings ...]]" | the six deviation takes (Table 3) |
| Table 1 in 4.2 "(74 moves)" and its "/ 74" columns | 70 plies; use Table 2 above |
| Section 4.3 failure candidates (hands, nudges, shadows) | none happened on the scripted game; use the filter failure + noise + limit above |
| "Every predicted position was illegal" | still true (25/25 at every viewpoint) |

---

## 6. Where everything lives

- Numbers and their history: `results.md` (entries 2026-12-15 and 2026-12-16).
- Per-take outputs: `results/tracking/<take>/` (eval_summary.md, eval_moves.csv, check.txt, track JSONs).
- Photo study: `results/eval/`, `results/figures/`.
- Examples: `results/examples/` (made by `scripts/make_examples.py`).
- Report figures for the tracker: `results/figures/tracking/`.
- Citations with what each contributed: `docs/report/citations.md`.
- Struggles, for the reflection: `docs/report/notes.md`, "Struggles and how we handled them".

---

## 7. Poster plan (individual poster)

Story in four panels, left to right:
1. **Problem.** "Recording an over-the-board game without an electronic board." One photo of the
   setup (phone over the board) and the viewer screenshot.
2. **A recent method does not transfer.** `fig_paper_comparison.png` (left half) plus `ex6_model.jpg`:
   5.3% of squares wrong on its own set, 46–61% on ours, 0 of 136 boards right. One line: the
   paper's own Chesscog result shows the same drop (93.9% → 2.3%).
3. **Our idea: follow the game instead of recognising pieces.** `figT1_system.png` and
   `figT2_evidence.jpg` (castling row): only "which squares changed" and "empty/white/black",
   learned from the first frames; the rules of chess do the rest.
4. **Results.** Table 2 as a big number ("70/70 moves, 0 errors on its own"), `fig_examples.jpg`
   rows (castling, en passant, promotion), the caught mistake (`ex4_error_caught.jpg`), and one
   line each on delay (0.53 s) and speed (9.5× real time).
Footer: limitations (fixed camera, needs the start, one set/one game) and future work (use the
tracker to label video for training a recognition model on new sets).

