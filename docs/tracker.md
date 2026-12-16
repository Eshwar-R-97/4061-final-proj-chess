# Game tracker: method notes

Follow a chess game from a fixed-camera video and give Stockfish's advice after every move.
The tracker never recognises piece types. It watches the 64 squares, and asks two questions per
square: *is something on it (empty / white piece / black piece)?* and *does it look different
from the last accepted board?* The rules of chess (python-chess) and the known starting position
supply everything else.

## Pipeline

```
video (fixed phone, 30 fps)
  │ sample ~8 fps, downscale to 1280 px                       chessvision/tracker/video.py
  ▼
frame ──► motion: 99th pct of |Δgray| in the grown board area  track.py:motion_score
      └─► hand over board? MediaPipe hand landmarker (2020)      hands.py
  │ quiet moment = no motion and no hand for 0.5 s; evaluated once
  ▼
homography from 4 clicked corners → 512×512 top-down board     geometry.py
  │ per square, central 60%: Lab mean, L std, gradient, dark/bright fractions
  ▼
evidence per square                                             evidence.py
  ├─ state: empty / white / black: Gaussian prototypes per (state × square colour), fitted on
  │  the starting position (labels known), refreshed after every move with the tracked state
  └─ change: mean |ΔLab| vs the reference board → P(changed) with a robust per-frame threshold
  ▼
legal-move matching                                             matcher.py
  score(move) = Σ log P(state = expected after move) + Σ log P(changed | should change)
  candidates: "no move", every legal move, and every legal pair if something is unexplained
  ▼
consistency check → accept (update game, reference, prototypes) or wait   track.py
  ▼
moves (PGN) + Stockfish best move after each                    scripts/track_game.py
```

## Commands

| Step | Command |
|---|---|
| Calibrate (once per video) | `python -m scripts.calibrate_video VIDEO [--frame N]` (click a1, h1, h8, a8; `--corners "x,y x,y x,y x,y"` to type them instead, `--check FILE` to save the check image) |
| Track + Stockfish advice | `python -m scripts.track_game VIDEO [--no-hands] [--tilt] [--evidence model]` |
| Evaluate against `data/game/moves.csv` | `python -m scripts.eval_tracking VIDEO [--with-model] [--plies N]` |
| Demo video | `python -m scripts.render_tracking VIDEO [--start S --end S]` |
| Report figures | `python -m scripts.make_tracking_figures VIDEO` (figT1 system, figT2 evidence, figT3 comparison) |
| Watch videos back next to the tracked board (+ hands/moves timeline) | `python -m scripts.viewer [--calibrate] [--retrack]` → `results/viewer/index.html` |
| Board-view copies for watching (cropped, White at the bottom) | `python -m scripts.make_board_videos` → `<folder>/board/*.mp4` (viewer uses them automatically) |
| Convert iPhone .mov to .mp4 (H.264) | `python data/capture/convert_mov.py` (videos in `data/capture/videos/`) |
| Does a video follow the script? Where does it deviate? | `python -m scripts.check_game VIDEO` |
| Start mid-game / part of a video | add `--start-ply N` (or `--fen FEN` for track_game), `--start SEC`, `--end SEC` |
| Synthetic video (tests only) | `chessvision.tracker.synth.make_video(path, moves)` |

## Design decisions (and why)

1. **Squares, not pieces.** Piece recognition needs training on the chess set (the end-to-end
   model failed on ours: results.md, 2026-12-15). Occupancy and colour can be learned from the
   starting position of the same video, so nothing is trained beforehand.
2. **Colour as well as occupancy.** A capture leaves the destination occupied. Occupancy alone
   cannot tell 15...Ndxe5 (knight from d7) from Ncxe5 (knight from c6); the from-square's change
   and the destination's colour change can. Test: `test_matcher_ambiguous_capture_uses_colour`.
3. **No special cases for special moves.** Castling (4 squares), en passant (3 squares, one of
   them not the destination) and promotion follow from the board after the move.
4. **Quiet moments, not every frame.** A move is judged only when nothing moves and no hand is
   over the board for 0.5 s. Motion = 99th percentile of the frame difference after removing the
   median: hands change a few hundred pixels a lot, exposure flicker changes all pixels a little
   (on synthetic video: quiet ≤ 8, hand ≥ 60; threshold 20).
5. **Hand detector.** A hand resting still on a piece passes the motion test. MediaPipe's
   pretrained hand landmarker vetoes such frames. `--no-hands` gives the motion-only ablation.
6. **Consistency check.** A move is accepted only if it explains every changed square (or all
   but one with a clear margin). Leftover changes mean a hand, shadow or half-made move: wait for
   the next quiet moment against the same reference. After 3 inconsistent quiet moments in a row
   the best reading is accepted anyway, so a nudged piece cannot stall the game.
7. **Reference refresh.** If the only differences at a quiet moment are on the squares of the
   move just accepted, the reference frame was taken while the hand or piece was still settling:
   refresh it.
8. **Two moves at once.** If no single move explains the changes, every legal pair is scored
   (with a small prior against pairs).
9. **Oracle vs free running.** Evaluation runs each video twice: *oracle* (state reset to the true
   game after each accepted move: per-move accuracy) and *free* (the tracker's own state: how far
   it gets before its first error, as a user would experience).

## Found during synthetic testing (worth a sentence in the report)

| Problem | Symptom | Fix |
|---|---|---|
| Mean frame difference counted noise as motion | no quiet moment ever detected | 99th percentile after median removal |
| Hand pausing over the board mid-move | wrong move accepted, then a stale reference ruins later moves | consistency check + reference refresh (+ hand detector on real video) |
| Two moves without a pause, net change on 2 squares (7.cxd5 exd5: d5 ends black again) | pair search not triggered | trigger on ≥ 2 changed squares |
| 16...f5 17.exf6 e.p. without a pause | picks 16...f6 17.exf6: **same final board**, inherently ambiguous | none possible from end states; correct state afterwards |

Synthetic results (drawn board, fake hand; validation of the code, *not* evaluation): normal pace
74/74 plies, short pauses 74/74, two moves without a pause in 4 places 73/74 (the ambiguous pair).

10. **Starting from any position.** The prototypes are fitted on the first quiet frame using the
   position the user names (start of the game by default, or `--start-ply`/`--fen`), so a broken
   recording can be resumed in a new video. Late positions can lack examples of a class on one
   square colour (e.g. under 2 white pieces on dark squares); that prototype is borrowed from the
   other square colour (variance doubled) until one is seen. After fitting, squares whose most
   likely state disagrees with the named position are listed; more than 2 means the wrong
   position or time was given (tested: naming ply 18 for a ply-20 board flags exactly the 4
   squares that differ).

## Known limitations

- Needs to be told the position at the start of the video (the opening position by default);
  one undetected error persists in free-running mode until a later move becomes inconsistent.
- Promotion piece: all promotions look the same to occupancy and colour, so the tracker assumes a
  queen (right for 32.e8=Q in our game; an underpromotion would be read as a queen).
- Fixed camera: if the phone moves, recalibrate.
- Tilted views: pieces lean into the squares behind them; `--tilt` looks lower in each square.
