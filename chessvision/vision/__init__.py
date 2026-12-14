"""Vision half (Agent 1): photo -> RecognitionResult with the authors' pretrained ResNeXt."""
from .model import load_model
from .recognize import recognize

__all__ = ["load_model", "recognize"]
