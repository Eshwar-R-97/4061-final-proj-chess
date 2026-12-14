# Vision half (Agent 1): notes

Photo → `RecognitionResult` with the authors' pretrained ChessResNeXt (Masouris & van Gemert,
VISAPP 2024). Nothing is trained or fine-tuned.

## Commands

| Step | Command |
|---|---|
| Download the checkpoint (1.06 GB, once) | `python -m scripts.download_weights` |
| One photo → JSON | `python -m scripts.recognize PHOTO [--crop L T R B] [--mode wrap\|plain]` |
| All shoot photos | `python -m scripts.batch_recognize [--angles overhead tilt low] [--force]` |
| Accuracy on the ChessReD sample, both modes | `python -m chessvision.vision.check_sample` |
| Pick crops by hand (only if needed) | `python -m chessvision.vision.crops --angles low` |
| Photo → best move | `python -m scripts.run_pipeline PHOTO --turn w --castling - --ep -` |

## Files

| File | Content |
|---|---|
| `chessvision/vision/model.py` | `ChessResNeXt` (ResNeXt-101 32x8d, `feature_extractor` + `classifier` 2048→832), `load_model()` (strict, CPU, cached; `CHESS_CKPT`) |
| `chessvision/vision/preprocess.py` | README 4.3 steps: EXIF upright, square crop, 1024 bilinear, uint8, wrap/plain, normalize |
| `chessvision/vision/recognize.py` | `recognize(image_path, *, crop_box=None, input_mode=None)` |
| `chessvision/vision/check_sample.py` | sample accuracy per mode (README 4.5 step 2) |
| `chessvision/vision/crops.py` | `data/crops.csv` read/write and a click-two-corners picker |

## Decisions and spec clarifications

1. **Input mode: `wrap` is the default.** On the 20 ChessReD sample images, wrap gets 94.1% of
   squares and 2/20 boards fully right; plain gets 65.4% and 0/20 (results.md). Wrap matches the
   paper (15.26% boards, ~3.4 wrong squares per board on their test split; we see 10% and 3.80 on
   20 images). On this machine (Apple M5, torch 2.15) torch's float→uint8 cast also wraps, so the
   authors' bug reproduces on Apple Silicon too; `preprocess.py` does the wrap explicitly, so the
   result does not depend on the platform. Override with `CHESS_INPUT_MODE=plain` or `--mode`.
2. **Square order is confirmed** by the same run: 94% of squares agree with ChessReD labels in
   our index order (a8 = 0 … h1 = 63), for photos taken from all sides of the board. The model
   outputs board coordinates, not image coordinates.
3. **`crop_box` is always filled in** with the box actually used (the centred square when none
   was given), in upright-image pixels. The contract allows `null`; recording the box is more
   useful and is what the README example shows.
4. **Resizing:** the checkpoint was trained on images the authors resized offline to 1024×1024
   (method unstated). We resize with PIL bilinear (with antialiasing) after the square crop.
5. **Checkpoint:** Google Drive id `1sEkIj5MrFncGnmHQt66o_huKjqoMkNQ3`, a full Lightning
   checkpoint (weights, optimizer state); keys load strictly with no prefix to strip.
6. **CPU only**, `torch.inference_mode()`, softmax in float64 so rows sum to 1 before rounding.
7. **`batch_recognize`** skips photos whose JSON already exists with the same mode and crop;
   `--force` redoes all. It prints CPU time per image (excluding the first, which loads the model).

## Timing

Apple M5 (arm64), torch 2.15.0, CPU: about **1.1 s per image** for the forward pass at
1024×1024; loading the checkpoint takes a few seconds once per process.
