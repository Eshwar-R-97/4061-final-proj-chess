# Recording the test game

One real game, played move by move from `move_sheet.pdf` (Peralta vs Mareco, Argentine
Championship 2026, round 11; 37 moves = 74 plies; full list in `moves.csv`, PGN in `game1.pgn`).
It contains both kinds of "hard" move the tracker must handle: castling for both sides
(5...O-O, 11.O-O), en passant (17.exf6), a promotion (32.e8=Q+), 17 captures and 8 checks.

## Set-up (once)

1. **Phone on a fixed stand, pointing straight down** at the board (overhead), about 50–60 cm
   above it. A tripod, a phone clamp on a shelf, or a stack of books with the phone lying across
   the gap all work. **The phone must not move during the recording.**
2. Whole board in frame with a little margin; White's side (rank 1) at the bottom of the picture.
3. Camera app → **Video**, **1080p at 30 fps** (Settings → Camera → Record Video). 4K is not
   needed and makes huge files. In the same menu turn **HDR Video off** and **Auto FPS off**
   (HDR changes colours between scenes; Auto FPS varies the frame rate in dim light).
   Print `data/game/playbook.pdf`: setup page, then the board after every move to check against.
4. Before pressing record, **press and hold on the board** until "AE/AF LOCK" appears. This stops
   the brightness and focus from changing when your hand comes in. Don't use zoom.
5. Even lighting, no flash, and keep your body's shadow off the board where you can.
6. Set up the starting position. Our set is missing three pieces, so use **stand-ins** (any small
   object of the right colour: a coin, bottle cap, eraser; the tracker only needs "something dark"
   or "something light" on the square):
   - **dark stand-in on d7** (Black's d-pawn). It moves 3...d5 and is captured on move 7.
   - **dark stand-in on a8** (Black's a-rook). It goes to c8 on move 12 and is captured on move 21.
   - **light stand-in on a1** (White's a-rook). It goes to c1 on move 8, captures on c8 on move 21
     and is captured straight away.
   - Move 32 (e8=Q+) needs a **second White queen**: replace the pawn with a light stand-in. It is
     captured on the very next move.

## Recording

- Start recording with the board in the starting position and **no hands in view for ~3 seconds**.
- Play the moves in order. For each move:
  1. Reach in, make the whole move (for a capture: take the captured piece off and put your piece
     there; for castling: king and rook; for en passant: also remove the captured pawn on f5).
  2. **Take your hand completely out of the picture** and leave the board alone for **~2 seconds**.
  That pause is how the tracker knows the move is finished. It tolerates doing a move in two
  goes (e.g. king, pause, rook), but one go is cleaner.
- Place pieces roughly in the middle of their squares. Small nudges are fine.
- After 37...Kg7, wait ~3 seconds with hands out, then stop recording.
- The game takes about 6–10 minutes. If you make a mistake, put the pieces back to the position
  before the mistake, take your hand out, pause, and continue: the tracker should simply see the
  correct move then. Note the time in the video so we can check it.

## If the recording stops part-way (phone, battery, a knocked board)

You do not have to replay from move 1. Note the last move made (the move sheet's ply numbers),
set that position up, and start a **new video** from there with the same setup. Each part is
tracked and scored on its own:

```bash
# part 1 stopped after ply 20 (10...Bb7); part 2 starts with that position on the board
python -m scripts.track_game    data/game/videos/part1.mov
python -m scripts.eval_tracking data/game/videos/part1.mov --plies 20
python -m scripts.track_game    data/game/videos/part2.mov --start-ply 20
python -m scripts.eval_tracking data/game/videos/part2.mov --start-ply 20
```

Each video needs its own corner clicks (`calibrate_video`) if the phone moved. The new video must
start with the board still and no hand in view for a second: the tracker learns what empty, white
and black squares look like from that first quiet moment. If the position on the board is not the
one you named, it warns (`WARNING: N squares do not look like the start position`), listing them.
`--start SEC` / `--end SEC` restrict any command to part of a video, e.g. to skip a false start.

## Checking a recording against the script

```bash
python -m scripts.check_game data/game/videos/take1.mov
```

prints how many moves of the script the video follows, the **first deviation** (expected move,
move seen, video time, and what was played after it), whether the video simply **stops early**,
and moments where pieces changed but **no legal move** explains it (an illegal or half-made move,
a knocked piece), with the squares that disagree at the end. Use it on deliberately wrong or
incomplete takes, and on every real take before evaluating it.

## Optional extra recordings (for the report's comparisons, if you have time)

| Recording | What it tests |
|---|---|
| Same game, phone **tilted** ~35° from White's side | does tracking still work off-overhead? |
| Same game, **fast**: ~0.5 s pauses, hands linger near the board | quiet-moment detection, hand detector |
| First 20 moves with the lights changed half-way (lamp on/off) | robustness to lighting change |

## After recording

AirDrop the video(s) to the Mac **as originals** and put them in `data/game/videos/`
(gitignored), named for example `overhead.mov`, `tilt.mov`, `fast.mov`. Then:

```bash
python -m scripts.calibrate_video data/game/videos/overhead.mov   # click the 4 board corners once
python -m scripts.track_game data/game/videos/overhead.mov        # moves + Stockfish advice
python -m scripts.eval_tracking data/game/videos/overhead.mov     # compare with moves.csv
```
