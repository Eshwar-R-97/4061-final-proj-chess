"""Game tracker: follow a chess game from a fixed-camera video by watching which squares change
and choosing the legal move that explains them (no piece recognition, no training)."""
from .track import Settings, TrackResult, track

__all__ = ["Settings", "TrackResult", "track"]
