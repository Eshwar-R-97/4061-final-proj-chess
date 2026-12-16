# Report notes (collected while building)

The prose draft is `docs/report/draft.md`; these are the raw notes behind it. **Start from `docs/report/report_kit.md`**: verified numbers, ready tables, figures with captions, and what the draft must change.

Report: 2,000–3,000 words (hard limit, captions included), prose not bullets, every figure
referenced and captioned. Sections and points below follow the grading rubric.

## Story in one paragraph

We proposed to read a chess position from a single phone photo with the recent end-to-end model
of Masouris & van Gemert (VISAPP 2024) and to study how camera angle affects it. Reproducing
their preprocessing on ChessReD worked (94.1% of squares, matching the paper), but on our own
set (90 photos: 30 positions × overhead/tilt/low) the model failed: 0/25 boards and 6–11% of
occupied squares right, and no preprocessing fix (zoom-out, grayscale, brown→black recolouring)
helped. The model has learned its training set's pieces, not chess pieces. So we changed the
problem: instead of recognising pieces in one photo, we follow a game from video. Knowing the
starting position and the rules of chess, the system only needs to see which squares change
(empty / white / black, changed or not), which it learns from the first frame of the same video:
no training, any chess set. The recent method stays as the baseline on the same video.

## 4.1 System and contribution
- What: fixed-camera video of a game → move list (PGN) + Stockfish's best move after each move.
- Who for: players who want a record and analysis of an over-the-board game without an
  electronic board.
- Ours: the per-square evidence (self-calibrated from the start position), quiet-moment logic,
  legal-move matching incl. pairs, consistency check and reference refresh, evaluation protocol
  (oracle vs free), the photo study of the recent method on our set, the validity rules,
  the reimplementation of the authors' preprocessing (wrap mode).
- From others: the recent model and checkpoint, MediaPipe hands, python-chess, Stockfish, OpenCV.

## 4.2 Data
- Photos (2026-12-15): 30 positions from real games chosen for our incomplete set (missing one
  White rook, one Black rook, one Black pawn), ordered by piece count, × 3 angles (overhead,
  tilt ~35°, low ~65°), iPhone 24 MP HEIC → JPEG. Representative figure: contact sheet.
- Video: one real game (Peralta–Mareco, 37 moves, castling both sides, en passant, promotion,
  17 captures, 8 checks), replayed from a printed move sheet; overhead fixed phone, AE/AF lock;
  optional tilt / fast / lighting-change recordings for controlled comparisons.
- Stand-ins for the missing pieces (a dark object for the d7 pawn and a8 rook, a light one for
  the a1 rook and the promoted queen): harmless for the tracker, which only needs light vs dark.
- Public data: 20 ChessReD test images, only to verify the reimplementation.
- Hard cases expected: captures (destination stays occupied), en passant (captured pawn not on
  the destination), castling (4 squares), promotion, hands resting on pieces, nudged pieces.

## 4.3 Method
- Diagram: see docs/tracker.md pipeline; mark MediaPipe and the baseline model as external.
- Key choices: docs/tracker.md "Design decisions" 1–9.

## 4.4 Results (to fill in from results.md once the video is recorded)
- Main comparison table: ours+hands / ours (motion only) / tracker with the recent model's
  per-square evidence / recent model alone per frame; oracle per-move accuracy, free-run plies
  before first error, accuracy by move type.
- Photo study: 0/25 boards; fig2, fig5 heatmaps; the preprocessing experiments table.
- Success figure: a capture or castling correctly found (before/after warped boards, changed
  squares heat map, chosen move). Failure figure: the most informative error, with the component
  that caused it.
- Video clip: scripts/render_tracking.py output (link from the report).
- Synthetic validation (not evaluation): 74/74, 74/74, 73/74 (ambiguous f5+exf6 pair).

## 4.5 Relationship to published work
- Masouris & van Gemert: single image, learned 13-class per square, needs training data of the
  same set; ours: video + rules, 3-class + change, self-calibrated. Compare on the same frames.
- Earlier pipelines (board detection, square crops, piece classifiers) and commercial e-boards;
  move tracking from video in hobby projects: we do not claim novelty of the idea, we measure it.
- Course material: homography, image differencing / background subtraction, colour spaces (Lab),
  Gaussian classifiers, robust statistics (median/MAD).

## 4.6 Reflection, limitations, future work
- Changed after the progress demo: from single-photo recognition across angles to video
  tracking, because the recent method did not transfer to our set (evidence above). Record any
  peer feedback from Dec 10 here: ______
- Limitations: needs the game from the start; persistent errors; fixed camera; promotion piece.
- Why it works (evidence, results.md 2026-12-16): the absolute empty/white/black reading alone is
  wrong somewhere at ~half of the quiet moments on real video (systematically on g1), yet tracking
  was 70/70, because decisions rest on *change* + *legality*. The same evidence is why we did not
  add a "drift correction" that edits the position from the state reading: it would fire falsely.
- Future work: error recovery by re-searching the last few plies over legal histories when the
  board persistently disagrees (high bar; needs takes with known errors to tune).
- Future work: use a recognition model only to (re)initialise from a mid-game position, with
  the tracker's legality constraints; fine-tune the recognition model on frames the tracker
  labels automatically (self-labelling from video).

## Struggles and how we handled them (for 4.4 failures and 4.6 reflection)

Each entry: what went wrong, the evidence, what we did. "Open" = still to be measured on the
real recordings.

1. **The recent model does not transfer to our chess set.** 0/25 boards, 6–11% of occupied
   squares (results.md, 2026-12-15) against 94.1% of squares on ChessReD. Zoom-out, grayscale,
   contrast boosts and recolouring our brown pieces/board towards ChessReD's look did not fix it
   (best ~30% of occupied squares). → Changed the project from single-photo recognition to
   following a game from video; the model stays as the baseline.
2. **Our set is incomplete** (missing a White rook, a Black rook and a Black pawn, and no spare
   queen for the promotion). → Stand-ins. The 30 photo positions were chosen to be playable
   with the set. For the tracker a stand-in only has to be the right *colour*: a light stand-in
   for the dark d7 pawn would have broken the start position and the 7.cxd5 capture, so it was
   replaced by a dark one. The promotion uses any white piece (a knight) as the queen; changing
   the scripted move to a knight promotion would have *created* an error, because the tracker
   cannot tell promotion pieces apart and assumes a queen. The baseline model cannot recognise a
   bottle cap or coin as a rook, so stand-in squares are left out of its score.
3. **Synthetic testing found real bugs before any recording.** Mean frame difference counted
   sensor noise as motion (→ 99th percentile after removing the median). A hand pausing over the
   board was accepted as a finished move and left a stale reference (→ consistency check +
   reference refresh + the hand detector). Two moves without a pause that change only two
   squares (7.cxd5 exd5) were missed (→ pair search on ≥ 2 changed squares).
4. **Some move pairs are indistinguishable from the end states.** 16...f5 17.exf6 e.p. played
   without a pause looks exactly like 16...f6 17.exf6: same final position. No fix exists from end
   states alone; the board is right afterwards. Worth a sentence as a fundamental limit.
5. **Pale pieces on light squares.** Our cream pieces are close in colour to the light squares
   (noticed on the recordings). On synthetic boards with pale pieces, the change detector missed
   a pawn moving c2→c4 (light to light): the mean colour difference stayed under its threshold
   and the free run failed at move 2. → Change is now measured as the *fraction of pixels* that
   changed noticeably (after removing the board-wide brightness change), which does not depend
   on how dark the piece is: the moderate low-contrast video went from failing at move 2 to 40/40;
   normal videos unchanged. A contrast filter (CLAHE) for the empty/white/black decision is
   chosen automatically per video from the start position (leave-one-out separability: 3.6 →
   9.0 on the pale boards) but did not change tracking accuracy on synthetic video; whether it
   helps on real pieces is measured by the "no filter" ablation. Limit: when a piece differs
   from its square by less than camera noise (our two most extreme synthetic levels), moves
   between same-coloured squares are still missed. Open.
6. **Real recordings differ from the plan.** The phone recorded portrait HEVC .mov with the
   board sideways in the frame (a-file at the bottom, White on the right) and a chair leg in the
   lower half; the board shifted between takes. → .mov→.mp4 conversion script; calibration by
   corner order handles any rotation; per-video corners, found automatically by searching for
   the grid and refined by maximising edge strength along the predicted grid lines (checked
   visually for all 7 takes). A manual corner editor in the viewer for corrections.
7. **Takes can go wrong part-way.** → Resume from any position (--start-ply) and a script check
   that reports the first deviation, an incomplete take, or a change no legal move explains
   (tested on synthetic wrong/illegal/incomplete takes). Deliberately wrong takes were recorded
   (Short/long/longest_error_*) to measure this on real video. Open.
8. **Tall pieces lean in an overhead view.** Away from the image centre, piece tops fall into the
   neighbouring square (visible in the warped boards, especially ranks 1–2 and 7–8). Only the
   centre 60% of each square is used; whether this causes errors on the back ranks is open.
9. **A shiny stand-in.** The a1 stand-in is a gold coin; reflections could read as change. Open.
10. **Lighting/shadows**: pieces cast long shadows across neighbouring squares (side light). The
   change detector compares against the last accepted board, so a static shadow is harmless, but
   a moving arm's shadow is not; the hand detector does not see shadows. Open.

## Figures planned
1. Photo study: example photos (3 angles) + the model's wrong boards (fig1 from make_figures).
2. System diagram.
3. Tracker evidence for one move: before/after warp, P(changed) heat map, chosen move.
4. Main comparison bar chart (per-move accuracy by variant, with move-type breakdown).
5. Failure case.
