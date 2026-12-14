"""The authors' ChessResNeXt: ResNeXt-101 32x8d with a 64x13 linear head (README 4.2)."""
from __future__ import annotations

import os

import torch
from torch import nn
from torchvision import models

from chessvision.contract import NUM_CLASSES

DEFAULT_CKPT = "weights/chessresnext.ckpt"


def checkpoint_path(checkpoint: str | None = None) -> str:
    return checkpoint or os.environ.get("CHESS_CKPT") or DEFAULT_CKPT


class ChessResNeXt(nn.Module):
    """Same attribute names as the authors' LightningModule so the checkpoint loads by key."""

    def __init__(self) -> None:
        super().__init__()
        backbone = models.resnext101_32x8d(weights=None)
        self.feature_extractor = nn.Sequential(*list(backbone.children())[:-1])
        self.classifier = nn.Linear(backbone.fc.in_features, 64 * NUM_CLASSES)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """(N, 3, H, W) normalized images -> (N, 64, 13) logits."""
        return self.classifier(self.feature_extractor(x).flatten(1)).reshape(-1, 64, NUM_CLASSES)


def clean_state_dict(state: dict) -> dict:
    """Strip any prefix before `feature_extractor.` / `classifier.` (e.g. `model.`)."""
    out = {}
    for key, value in state.items():
        for name in ("feature_extractor.", "classifier."):
            i = key.find(name)
            if i >= 0:
                out[key[i:]] = value
                break
    return out


_CACHE: dict[str, ChessResNeXt] = {}


def load_model(checkpoint: str | None = None) -> ChessResNeXt:
    """Load the checkpoint strictly onto CPU, in eval mode. Cached per path."""
    path = checkpoint_path(checkpoint)
    if path not in _CACHE:
        if not os.path.exists(path):
            raise FileNotFoundError(f"checkpoint {path} not found: run python -m scripts.download_weights")
        ckpt = torch.load(path, map_location="cpu", weights_only=False)
        state = ckpt.get("state_dict", ckpt) if isinstance(ckpt, dict) else ckpt
        model = ChessResNeXt()
        model.load_state_dict(clean_state_dict(state), strict=True)
        model.eval()
        _CACHE[path] = model
    return _CACHE[path]
