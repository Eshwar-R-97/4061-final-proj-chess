# Photo shoot protocol

Fill in before shooting:

| | |
|---|---|
| Date | |
| Phone model | |
| Chess set (board size, square size, piece style) | |
| Room and lighting (e.g. ceiling LEDs + window, time of day) | |
| Photographer(s) | |

## Before you start

1. Print `data/capture/setup_sheets.pdf` (31 pages) or keep it open on a second screen.
2. Put the board on a table with **rank 1 nearest you**. You always shoot from White's side.
3. Fix the lighting: same room, lamps on, curtains in one fixed state, **no flash**. Don't move
   lamps during the session.
4. Phone camera: default photo mode, **4:3**, **1× (no zoom)**, HDR left at its default,
   no filters, no portrait mode. Turn off "live photo"/motion if it saves extra files.
   iPhone: Settings → Camera → Formats → **Most Compatible** (JPEG). HEIC also works on a Mac,
   since the importer converts it, but JPEG avoids the step.
5. Mark the three camera spots with tape, and measure them once:

| angle | camera tilt from vertical | where the phone is |
|---|---|---|
| `overhead` | ~0° (pointing straight down) | ~50 cm above the board centre |
| `tilt` | ~35° | in front of rank 1 (White's side), raised, high enough that the whole board fits |
| `low` | ~65° | ~60 cm in front of the board's near edge, ~15 cm above the table: a player's-eye view over White's pieces |

   **All three are taken from White's side**, with the phone in line with the middle of the
   board (between the d- and e-files). Only the height and angle change:

   ```
            side view (Black's side of the board on the right)
                overhead
                   📱
                   |        tilt
                   |      📱 (~35°)
                   |     ↘
      low 📱 →  [ White ranks 1-2 ...... Black ranks 7-8 ]
       (~65°, 15 cm up)
   ```

   - **overhead:** the board looks square; neither side is closer.
   - **tilt:** White's side is closer and the board looks like a trapezoid. This is *not* a
     side-on view: never shoot from the a-file or h-file edge, and never from Black's side. The
     project fixes White's side so the three angles differ only in height and angle.
   - **low:** as if you were sitting behind White's pieces looking across the board. Pieces
     at the back hide each other a little; that is expected and is what this angle measures.

   A stack of books or a phone clamp makes the spots repeatable. Write the measured numbers here:
   overhead height ____ cm · tilt height/distance ____ / ____ cm · low height/distance ____ / ____ cm.

## For each position (P01 → P30, in order)

The positions are ordered from most pieces (26) to fewest (5), so between positions you mostly
take pieces off. Each sheet says which pieces to take off and put back compared with the page
before; then move the pieces to their squares. Our set is missing one White rook, one Black
rook and one Black pawn, and no position needs them.

1. Set up the board from the sheet. **Check it square by square** against the piece list.
2. Photograph the **sheet page** (the big ID must be readable). This marks where each position
   starts in the camera roll.
3. Photograph the board from **overhead**, then **tilt**, then **low**.
   - Whole board including its border in frame, roughly centred.
   - Your hands, shadow and phone strap out of the frame.
   - Tap to focus on the board centre.
4. Check the three photos on the phone. Re-shoot any that are blurred or have a piece hidden
   by your hand. If you re-shoot, **delete the bad photo** so there are exactly 4 shots per
   position.
5. Tick the boxes on the sheet.

That is 4 shots × 30 positions = 120 photos. Allow 1–2 hours.

## After the shoot

1. Copy all 120 photos off the phone **as originals** (AirDrop "All photos data" or USB;
   don't send through a messaging app, which recompresses and strips metadata) into one folder.
2. Upload the folder to the shared drive.
3. Run the import:

   ```bash
   python -m scripts.ingest_photos /path/to/folder
   ```

   It expects files in shooting order (sheet, overhead, tilt, low for P01, then P02, …),
   copies the board photos to `data/photos/{angle}/{position_id}.jpg` and reports anything
   missing. If the order got mixed up, write a map file
   (`original_filename,position_id,angle`, with `angle` = `sheet` for the sheet photos)
   and run `python -m scripts.ingest_photos /path/to/folder --map map.csv`.
