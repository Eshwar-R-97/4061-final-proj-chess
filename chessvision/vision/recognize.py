"""recognize(): photo -> RecognitionResult (README 4.2)."""
from __future__ import annotations

import os
from pathlib import Path

import torch

from chessvision.contract import RecognitionResult, classes_to_placement

from .model import checkpoint_path, load_model
from .preprocess import load_upright, to_tensor, to_uint8

# Chosen empirically on the ChessReD sample (docs/vision.md, results.md). Override with
# CHESS_INPUT_MODE or the input_mode argument.
DEFAULT_MODE = "wrap"


def default_mode() -> str:
    return os.environ.get("CHESS_INPUT_MODE") or DEFAULT_MODE


def relative(path: str) -> str:
    """Path relative to the repo root (cwd) when possible, as the contract asks."""
    p = Path(path).resolve()
    try:
        return p.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.as_posix()


@torch.inference_mode()
def predict_probs(pixels, mode: str, checkpoint: str | None = None) -> torch.Tensor:
    """uint8 1024×1024×3 array -> 64×13 softmax probabilities."""
    logits = load_model(checkpoint)(to_tensor(pixels, mode))[0]
    return torch.softmax(logits.double(), dim=1)


def recognize(image_path: str, *, crop_box=None, input_mode: str | None = None,
              checkpoint: str | None = None) -> RecognitionResult:
    mode = input_mode or default_mode()
    pixels, box = to_uint8(load_upright(image_path), crop_box)
    probs = predict_probs(pixels, mode, checkpoint)
    classes = probs.argmax(dim=1).tolist()
    return RecognitionResult(
        image=relative(image_path),
        placement=classes_to_placement(classes),
        probs=probs.tolist(),
        crop_box=box,
        input_mode=mode,
        checkpoint=checkpoint_path(checkpoint),
    )
