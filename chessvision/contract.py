"""Shared contract between the vision half (Agent 1) and the engine half (Agent 2).

Read-only for both agents. See README.md section 3. Changes need both humans to agree
and go in a separate PR that touches only this file and README.md.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Optional, Sequence

# ---------------------------------------------------------------- 3.1 classes
NUM_CLASSES = 13
EMPTY = 12
CLASS_SYMBOLS: list[Optional[str]] = ["P", "R", "N", "B", "Q", "K",
                                      "p", "r", "n", "b", "q", "k", None]
CLASS_NAMES = [
    "white-pawn", "white-rook", "white-knight", "white-bishop", "white-queen", "white-king",
    "black-pawn", "black-rook", "black-knight", "black-bishop", "black-queen", "black-king",
    "empty",
]
SYMBOL_TO_CLASS = {s: i for i, s in enumerate(CLASS_SYMBOLS) if s is not None}

STARTING_PLACEMENT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"

FILES = "abcdefgh"


# ---------------------------------------------------------------- 3.2 squares
def square_name(index: int) -> str:
    """0 -> 'a8', 7 -> 'h8', 56 -> 'a1', 63 -> 'h1'."""
    if not 0 <= index < 64:
        raise ValueError(f"square index out of range: {index}")
    row, col = divmod(index, 8)
    return f"{FILES[col]}{8 - row}"


def square_index(name: str) -> int:
    """'a8' -> 0, 'h1' -> 63."""
    if len(name) != 2 or name[0] not in FILES or name[1] not in "12345678":
        raise ValueError(f"bad square name: {name!r}")
    return 8 * (8 - int(name[1])) + FILES.index(name[0])


# ---------------------------------------------------------------- 3.3 / 3.4 placement
def validate_placement(placement: str) -> None:
    """Raise ValueError unless `placement` is a well-formed FEN piece-placement field."""
    if not isinstance(placement, str) or " " in placement:
        raise ValueError(f"placement must be a single FEN field: {placement!r}")
    ranks = placement.split("/")
    if len(ranks) != 8:
        raise ValueError(f"placement needs 8 ranks, got {len(ranks)}: {placement!r}")
    for r, rank in enumerate(ranks):
        width, prev_digit = 0, False
        for ch in rank:
            if ch in "12345678":
                if prev_digit:
                    raise ValueError(f"consecutive digits in rank {8 - r}: {rank!r}")
                width += int(ch)
                prev_digit = True
            elif ch in SYMBOL_TO_CLASS:
                width += 1
                prev_digit = False
            else:
                raise ValueError(f"bad character {ch!r} in rank {8 - r}")
        if width != 8:
            raise ValueError(f"rank {8 - r} covers {width} squares, not 8: {rank!r}")


def placement_to_classes(placement: str) -> list[int]:
    """Placement string -> 64 class ids in square-index order (a8 .. h1)."""
    validate_placement(placement)
    out: list[int] = []
    for ch in placement.replace("/", ""):
        if ch.isdigit():
            out.extend([EMPTY] * int(ch))
        else:
            out.append(SYMBOL_TO_CLASS[ch])
    return out


def classes_to_placement(classes: Sequence[int]) -> str:
    """64 class ids in square-index order -> placement string."""
    classes = [int(c) for c in classes]
    if len(classes) != 64:
        raise ValueError(f"need 64 classes, got {len(classes)}")
    ranks = []
    for row in range(8):
        s, run = "", 0
        for c in classes[8 * row: 8 * row + 8]:
            if not 0 <= c < NUM_CLASSES:
                raise ValueError(f"bad class id {c}")
            if c == EMPTY:
                run += 1
                continue
            if run:
                s, run = s + str(run), 0
            s += CLASS_SYMBOLS[c]
        if run:
            s += str(run)
        ranks.append(s)
    return "/".join(ranks)


# ---------------------------------------------------------------- 3.5 game state
@dataclass(frozen=True)
class GameState:
    turn: str = "w"
    castling: str = "-"
    ep: str = "-"

    def __post_init__(self) -> None:
        if self.turn not in ("w", "b"):
            raise ValueError(f"turn must be 'w' or 'b', got {self.turn!r}")
        if self.castling != "-":
            if not self.castling or any(c not in "KQkq" for c in self.castling) \
                    or "".join(c for c in "KQkq" if c in self.castling) != self.castling:
                raise ValueError(f"castling must be '-' or a subset of KQkq in order, got {self.castling!r}")
        if self.ep != "-":
            if len(self.ep) != 2 or self.ep[0] not in FILES or self.ep[1] not in "36":
                raise ValueError(f"ep must be '-' or a rank-3/6 square, got {self.ep!r}")

    @classmethod
    def parse(cls, turn: str, castling: str = "-", ep: str = "-") -> "GameState":
        turn = (turn or "").strip().lower()
        turn = {"white": "w", "black": "b"}.get(turn, turn)
        castling = (castling or "-").strip() or "-"
        if castling != "-":
            castling = "".join(c for c in "KQkq" if c in castling) if set(castling) <= set("KQkq") else castling
        ep = (ep or "-").strip().lower() or "-"
        return cls(turn, castling, ep)


# ---------------------------------------------------------------- 3.6 / 3.7 results
@dataclass
class RecognitionResult:
    image: str
    placement: str
    probs: list[list[float]]
    crop_box: Optional[list[int]] = None
    input_mode: str = "wrap"
    checkpoint: str = ""
    schema: str = "recognition/v1"

    def __post_init__(self) -> None:
        validate_placement(self.placement)
        if len(self.probs) != 64 or any(len(row) != NUM_CLASSES for row in self.probs):
            raise ValueError("probs must be 64 rows of 13 floats")

    def to_json(self) -> str:
        d = asdict(self)
        d["probs"] = [[round(float(p), 6) for p in row] for row in self.probs]
        return json.dumps(d)

    @classmethod
    def from_json(cls, s: str) -> "RecognitionResult":
        d = json.loads(s)
        if d.get("schema") != "recognition/v1":
            raise ValueError(f"unexpected schema {d.get('schema')!r}")
        return cls(**d)


@dataclass
class AnalysisResult:
    fen: str
    valid: bool
    problems: list[str] = field(default_factory=list)
    best_move_uci: Optional[str] = None
    best_move_san: Optional[str] = None
    score: Optional[dict] = None
    depth: int = 0
    engine: str = ""
    schema: str = "analysis/v1"

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, s: str) -> "AnalysisResult":
        d = json.loads(s)
        if d.get("schema") != "analysis/v1":
            raise ValueError(f"unexpected schema {d.get('schema')!r}")
        return cls(**d)
