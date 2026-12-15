# Following a Chess Game from Video, When Piece Recognition Fails

*Eshwar Rajasekar, Shaan Sidhu*

<!--
DRAFT, written 2026-12-15 before the game was recorded. Every [[...]] is a number or sentence to
fill in from results.md once scripts.eval_tracking has run on the real video. Word count of this
draft without the HTML comments: run `python -m scripts.wordcount docs/report/draft.md`.
Limit 3,000 words incl. captions; aim for about 2,700 after the placeholders are filled.
-->

## 1. System and contribution

Recording an over-the-board chess game normally means writing moves down by hand or buying an
electronic board. We built a system that does the same with a phone on a stand: it watches a game
from a fixed overhead camera, writes down the moves, and after each one shows Stockfish's best
reply. It is meant for club players who want to analyse their own games without extra hardware.

We did not start here. Our proposal was to read a position from a single photo using the recent
end-to-end chess recognition model of Masouris and van Gemert [1], and to study how camera angle
affects it. We reproduced their preprocessing and confirmed the model on their dataset, then ran
it on 90 photos of our own set. It failed almost completely (Section 4.1). That result changed
the project. Instead of recognising each piece in a single image, our system follows the game
from its start, so it only has to decide which squares changed and whether each now holds
nothing, a white piece or a black piece. The rules of chess supply the rest. The system needs no
training data, and it calibrates its square model from the first seconds of the same video.

Our contributions are (i) a per-square evidence model that learns itself from the starting
position, (ii) a move matcher that scores every legal move, every legal pair of moves and "no
move" against that evidence, with a consistency check that defers decisions while a hand or
shadow is still on the board, (iii) an evaluation that separates per-move accuracy from
error accumulation, and (iv) an evaluation of the recent model on our photos and video, used as
the baseline. External components are the recent model and its checkpoint [1], MediaPipe's hand
landmarker [3], python-chess [5] for the rules, Stockfish [4] for advice and OpenCV [6] for
geometry.

## 2. Data

All test data is our own. **Photos:** 30 positions from real 2025–26 tournament games
(Lichess broadcasts [8]), chosen so that our set, which is missing a white rook, a black rook and
a black pawn, could reproduce them. Each was photographed from three viewpoints (overhead, tilted
about 35°, low about 65° from White's side) with an iPhone, 90 photos in all; 5 positions were
used for development and 25 held out. **Video:** one complete tournament game (Peralta–Mareco,
Argentine Championship 2026, 37 moves) replayed from a printed move sheet in front of a phone on
an overhead stand at 1080p/30 fps with exposure and focus locked. We chose this game for coverage:
both sides castle, it contains an en passant capture, a promotion, 17 captures and 8 checks.
Small objects stand in for the missing pieces; the tracker only needs light versus dark, so
stand-ins are harmless to it, while the recent model of course cannot recognise them, so we
score it only on real pieces. [[Optional extra recordings: tilted camera, faster play, lighting
change; describe if recorded.]] Figure 1 shows representative frames. The only public data we
used were 20 test images of ChessReD [2], to check that we had reproduced the model's
preprocessing correctly.

The hard cases are predictable. A capture leaves its destination occupied, so occupancy alone
does not see it. En passant removes a pawn from a square that is not the destination. Castling
changes four squares. Hands linger on pieces, players nudge pieces they did not move, and
lighting drifts during a game.

*Figure 1. Our set from the three photo viewpoints and a frame of the game video.*

## 3. Method

Figure 2 shows the pipeline. The user clicks the four corners of the playing area once; a
homography maps every frame to a 512×512 top-down board. The video is sampled at 8 fps. A frame
is used only at a *quiet moment*: no motion and no hand over the board for half a second. Motion
is the 99th percentile of the absolute frame difference inside the board after subtracting the
median difference. This statistic ignores global exposure flicker, which changes every pixel a
little, but reacts to a hand, which changes a few hundred pixels a lot. A hand that rests still on
a piece passes this test, so MediaPipe's pretrained hand landmarker [3] vetoes such frames.

At each quiet moment, the central 60% of each square is summarised by seven features (mean Lab
colour, lightness spread, gradient energy, and the fractions of very dark and very bright pixels).
Two kinds of evidence follow. *State evidence*: Gaussian prototypes for empty, white-occupied and
black-occupied squares, kept separately for light and dark squares, give the probability of each
state. The prototypes are fitted on the first quiet frame, where the true state of every square
is known from the starting position, and are updated after every accepted move with the tracked
board, so they follow slow lighting changes. *Change evidence*: the colour difference of each
square from the reference frame (the last accepted board), converted to a probability of change
with a threshold set from the median and median absolute deviation of that frame's 64 differences.

The matcher scores every hypothesis by the log-likelihood of the evidence under the board it
predicts: "no move", every legal move, and, if no single move explains the changes, every legal
pair of moves. Castling, en passant and promotion need no special handling because each simply
predicts a different board. Colour evidence separates moves that occupancy cannot: in our game,
15...Ndxe5 and 15...Ncxe5 both end with a black knight on e5, but differ in which square empties.
A move is accepted only if it explains every changed square, or all but one by a clear margin.
Otherwise the system waits for the next quiet moment against the same reference, so a frame
caught mid-move or with a hand's shadow is not committed. After three inconsistent quiet moments
in a row the best reading is accepted anyway, so a nudged piece cannot stall the game.

We designed these rules with synthetic videos (a drawn board in perspective, a moving skin-
coloured blob as a hand, sensor noise and exposure flicker) before recording. These videos found
three faults that real video would also trigger: mean frame differences counted noise as motion;
a hand pausing over the board was read as a finished move and left a stale reference; and two
moves played without a pause that change only two squares (7.cxd5 exd5) did not trigger the pair
search. On synthetic video the final system reads 74 of 74 moves at normal pace and 73 of 74
when four pairs of moves are played without a pause. The one miss (16...f5 17.exf6 en passant
read as 16...f6 17.exf6) is unavoidable, because both pairs produce the same position. These
are checks of the code, not results.

*Figure 2. System. Blue: built in this project; grey: external pretrained components.*

**Baseline.** The recent method [1] is a ResNeXt-101 that classifies all 64 squares into 13
classes from one image. We use the authors' released checkpoint. Their training script applies
an unusual pixel transform (multiplying uint8 values by 255, which wraps around); reproducing it
gives 94.1% square accuracy on ChessReD test images against 65.4% without it, so the transform is
essential. We compare it in two ways: alone, on the same quiet frames (the single-image approach
we originally proposed), and as the source of per-square evidence inside our tracker in place of
our features, which isolates the evidence from the matching.

**Evaluation.** Each video is tracked twice. In *oracle* mode the tracker's board is reset to the
true one after each decision, so every move is scored independently (per-move accuracy). In
*free* mode it runs on its own, as a user would experience it, and we report how many moves it
gets right before its first error. We break per-move accuracy down by move type and compare
variants on the same plies with McNemar's test.

## 4. Results

### 4.1 The recent method on our photos

On ChessReD images the reproduced model recognised 94.1% of squares, matching the paper. On our
25 held-out positions it recognised 0 of 25 boards at every viewpoint (95% upper bound 13%), and
only 6.3%, 11.0% and 6.8% of occupied squares (overhead, tilt, low). Every predicted position was
illegal. Because the failure was so complete, we tested whether it was a preprocessing mismatch
on the five development positions. Zooming out, so the board fills the frame as it does in
ChessReD, raised overhead accuracy on occupied squares from 6.5% to 29.9%. Grayscale and
contrast boosts, and recolouring our brown squares and pieces to resemble ChessReD's set, did not
help and often hurt. The best variant still misread most pieces. We conclude that the model
learned the appearance of one chess set rather than chess pieces in general, and would need
labelled images of each new set. Figure 3 shows typical outputs.

*Figure 3. Our photos (top) and the recent model's predicted boards (bottom): it predicts
plausible-looking but wrong positions at every viewpoint.*

### 4.2 Tracking the game

[[Table 1 from results/tracking/<video>/eval_summary.md. Columns: variant; per-move accuracy
(oracle) with 95% CI; moves before first error (free); by move type.]]

| | per-move accuracy | correct before first error | captures | castling | en passant | promotion |
|---|---|---|---|---|---|---|
| Ours, motion + hand check | [[ ]] | [[ ]] / 74 | [[ ]] / 16 | [[ ]] / 2 | [[ ]] / 1 | [[ ]] / 1 |
| Ours, motion only | [[ ]] | [[ ]] | | | | |
| Tracker with the recent model's evidence | [[ ]] | [[ ]] | | | | |
| Recent model alone, per frame (boards exact) | [[ ]] | n/a | | | | |

*Table 1. Main comparison on our recorded game (74 moves).*

[[Two to three sentences: headline per-move accuracy of ours vs the baseline; whether the
hand check matters (McNemar p); free-run length.]]

[[Two sentences: why the model-evidence variant performs as it does: e.g. its per-square
probabilities are confidently wrong on our pieces, so even the legal-move constraint cannot
rescue it; or it does better than alone because the rules filter its errors.]]

Figure 4 shows how a move is found. [[Pick from figT2: castling shows four squares changing,
the en passant capture shows a pawn vanishing from a square other than the destination.]]

*Figure 4. For three moves: the reference board, the current quiet frame and the probability
that each square changed; orange outlines are the squares the chosen move changes.*

### 4.3 Where it fails

[[Describe the most informative real failure from eval_moves.csv and the track JSON: which
component caused it (quiet-moment detection, evidence, matching), with a figure. Candidates
expected: a hand resting long enough to pass the motion test without being detected; a piece
nudged on a neighbouring square; a shadow from the arm; a capture where the captured and the
capturing pieces are similar in colour to the square.]]

*Figure 5. Failure case.*

A demo clip of the tracker following the game, with Stockfish's suggestion after each move, is at
[[link]].

## 5. Relation to published work

Chess recognition from images has moved from multi-stage pipelines (board detection, square
crops, a piece classifier per square) to end-to-end models such as [1], which reported large
gains on the ChessReD dataset collected with one set. Our photo study shows the other side of that
result: the end-to-end model did not transfer to a different set. Our system instead follows the
approach of commercial electronic boards and of earlier hobby projects that track games from
video: it uses temporal continuity and the rules of the game, so it needs only a three-way
decision per square. We do not claim the idea is new; our contribution is a careful
implementation and a measured comparison with the recent learned method on the same data. The
techniques are standard course material: planar homography, frame differencing with robust
statistics, Lab colour features, Gaussian class models and maximum-likelihood decisions over a
constrained hypothesis space.

## 6. Reflection and limitations

The biggest change after our progress report was the project itself. We had planned an angle study
of single-photo recognition; when the recent method failed on our set, an angle study of a
failing model would have said little. [[Peer feedback received on Dec 10 and what we changed.]]
Building synthetic videos before recording was worth the time: each of the three faults they
exposed would have cost a recording session to find.

The system has clear limits. It must see the game from the start (or be told the position). In
free mode one undetected error persists until a later move becomes inconsistent with it. The
camera must not move. Promotions are assumed to be to a queen, because all promoted pieces look
the same to our features. It was tested on one chess set, one game and one room. A natural
extension combines the two approaches: use the tracker to label every frame of recorded games
automatically, then fine-tune a recognition model such as [1] on those labels, so it can start
from any position and recover from errors.

## References

[1] A. Masouris and J. van Gemert, "End-to-End Chess Recognition," in *Proc. VISIGRAPP 2024:
VISAPP*, pp. 393–403, 2024. Code and checkpoint: github.com/tmasouris/end-to-end-chess-recognition.
[2] A. Masouris and J. van Gemert, Chess Recognition Dataset (ChessReD), 4TU.ResearchData, 2023,
doi:10.4121/99b5c721-280b-450b-b058-b2900b69a90f.
[3] F. Zhang et al., "MediaPipe Hands: On-device Real-time Hand Tracking," CVPR Workshop on
Computer Vision for AR/VR, 2020; hand_landmarker.task model, Google MediaPipe.
[4] The Stockfish developers, Stockfish 19, stockfishchess.org.
[5] N. Fiekas, python-chess, github.com/niklasf/python-chess.
[6] OpenCV, opencv.org. PyTorch/torchvision, pytorch.org. NumPy, Matplotlib, SciPy.
[7] S. Xie et al., "Aggregated Residual Transformations for Deep Neural Networks," CVPR 2017.
[8] Lichess broadcasts, lichess.org/broadcast (CC0).
