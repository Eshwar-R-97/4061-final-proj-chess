# Citations: every external model, dataset, repository and library, and what it contributed

| What | Reference | What it contributed |
|---|---|---|
| End-to-end chess recognition (the recent method) | A. Masouris and J. van Gemert, "End-to-End Chess Recognition," VISAPP 2024 (VISIGRAPP), pp. 393–403, doi:10.5220/0012370200003660 | Baseline: pretrained ResNeXt-101 that classifies all 64 squares from one image; run on our 90 photos and on our game video frames |
| Authors' code and checkpoint | github.com/tmasouris/end-to-end-chess-recognition (MIT licence) | Model definition and the released checkpoint (preprocessing reproduced from their train.py) |
| ChessReD dataset | Masouris & van Gemert, 4TU.ResearchData, doi:10.4121/99b5c721-280b-450b-b058-b2900b69a90f (CC BY-NC-SA 4.0) | 20 test-split images to verify our reimplementation of the preprocessing (94.1% of squares) |
| ResNeXt | S. Xie et al., "Aggregated Residual Transformations for Deep Neural Networks," CVPR 2017 | Backbone of the authors' model |
| MediaPipe Hands | F. Zhang et al., "MediaPipe Hands: On-device Real-time Hand Tracking," CVPR Workshop on Computer Vision for AR/VR, 2020; model hand_landmarker.task (Google, Apache 2.0) | Pretrained hand landmarker used to veto frames with a hand over the board |
| Stockfish 19 | The Stockfish developers, stockfishchess.org (GPL-3.0) | Best move and evaluation after each position |
| python-chess | N. Fiekas, github.com/niklasf/python-chess (GPL-3.0) | Legal move generation, board validity, SAN/FEN/PGN |
| OpenCV | opencv.org | Video decoding, homography, warping, colour conversion |
| PyTorch / torchvision | pytorch.org | Running the authors' model |
| NumPy, Matplotlib, SciPy, Pillow | numpy.org, matplotlib.org, scipy.org, python-pillow.org | Arrays, figures, Wilson/McNemar statistics, image I/O |
| Lichess broadcasts (game sources) | lichess.org/broadcast (CC0) | Real tournament games: the 30 test positions and the recorded test game (Peralta–Mareco, 101st Argentine Ch. 2026, round 11) |
