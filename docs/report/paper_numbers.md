# The paper's own numbers (for the comparison in the report and poster)

A. Masouris and J. van Gemert, "End-to-End Chess Recognition," VISAPP 2024; arXiv 2310.04086
(read: arXiv HTML v3, 14 Dec 2023, on 2026-12-16; the VISAPP camera-ready may differ slightly).

## Table 3 of the paper (verbatim)

Caption: "Performance evaluation for Chesscog's and our classification approach's (ResNeXt)
predictions on the corresponding test sets. ChessReD* represents the subset of the test images in
which Chesscog could detect the chessboard."

| Metric | Blender: Chesscog | Blender: ResNeXt | ChessReD: Chesscog | ChessReD: ResNeXt | ChessReD*: Chesscog | ChessReD*: ResNeXt |
|---|---|---|---|---|---|---|
| Mean incorrect squares per board | 0.15 | 1.19 | 42.87 | 3.40 | 12.96 | 3.35 |
| Boards with no mistakes (%) | 93.86% | 39.76% | 2.30% | 15.26% | 6.69% | 15.30% |
| Boards with ≤1 mistake (%) | 99.71% | 65.20% | 7.79% | 25.92% | 22.67% | 27.04% |
| Per-square error rate (%) | 0.23% | 1.86% | 73.64% | 5.31% | 39.57% | 5.24% |

- Metric definitions: "the same evaluation metrics as in Wölflein and Arandjelović" (Chesscog,
  2021); no formulas given. We compute: incorrect squares = squares whose predicted class (13
  classes) differs from the truth; per-square error = all incorrect / all scored squares.
- Headline: "successfully recognizing the chess pieces' configuration in 15.26% of ChessReD's
  test images", "≈7x better than the current state-of-the-art" (15.26 / 2.30).
- The text gives Chesscog's ChessReD per-square error as 73.65%; the table says 73.64% (cite the table).
- Chesscog found the board in only 34.38% (732) of ChessReD test images (100% on its own
  synthetic Blender set): ChessReD* is that subset.

## Other findings in the paper we can relate to

- **Transfer already failed once, in their own paper.** Chesscog: 93.86% boards perfect on its
  own (synthetic) data → 2.30% on ChessReD. The ResNeXt trained on ChessReD: 15.26% on ChessReD
  → 0% on our set (our photos and video). Same pattern, one generation later.
- Their model also did worse than Chesscog on Chesscog's synthetic set (39.76% vs 93.86%):
  each method is best on the data it was built for.
- Board-marking ablation (Sec. 5.2): on 30 test images the model had already recognised, with the
  board's markings removed by hand, 66.6% stayed correct (early game 100%, mid 60%, end 40%).
  So the model partly relies on the board's printed marks; our board has different marks.
- No per-angle, per-phone or per-lighting results are reported.
- Limitations they state (Sec. 6.1): a single chess set "impedes the development of solutions with
  broader applicability"; classification "cannot recognize labels absent from the dataset";
  suggested remedy: more varied data, or domain adaptation (Sec. 6.2).

## ChessReD facts (for "how their data differs from ours")

- 10,800 photos of 100 games, all on **one** chess set and board, 3 phones (iPhone 12, Huawei
  P40 pro, Samsung Galaxy S8), square images 3024² / 3072², viewpoints "from top-view to oblique
  angles", natural and artificial light. Split 60/20/20 by game: about 6,479 / 2,192 / 2,129 images.
- Model: ResNeXt-101 32×8d, 88.8M parameters, trained from scratch for 200 epochs (Adam, lr 1e-3
  → 1e-4 at epoch 100, batch 8), 64 squares × 13 classes. Input resolution and augmentation are
  not stated in the paper (we took the preprocessing from their code).
