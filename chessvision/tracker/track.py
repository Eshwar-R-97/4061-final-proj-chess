"""Follow a game from a fixed-camera video.

Loop over frames (sampled at ~8 fps):
  1. warp the board region; measure motion (frame-to-frame change inside the grown board area)
     and, optionally, whether a hand is over the board (MediaPipe);
  2. a *quiet moment* = no motion and no hand for `quiet_sec`; evaluate each quiet moment once;
  3. at a quiet moment, compare the board with the last accepted board (the reference), score
     every legal move (matcher.decide), and either accept a move (update the game, the reference
     and the occupancy prototypes) or keep waiting (no move / half-finished move).
The first quiet moment is the starting position: it fits the prototypes and becomes the
reference. Nothing is trained beforehand.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import chess
import chess.pgn
import cv2
import numpy as np

from .evidence import ENHANCEMENTS, separability, SquareFeatures, StateModel, change_probs, change_scores, states_of
from .geometry import WARP, board_polygon, homography, load_corners, warp
from .matcher import decide
from .video import frames, scale_for


@dataclass
class Settings:
    sample_fps: float = 8.0
    quiet_sec: float = 0.5
    motion_thresh: float = 20.0    # 99th percentile of |Δgray| (0–255) in the grown board area
    use_hands: bool = True
    evidence: str = "squares"      # "squares" (ours) or "model" (Masouris & van Gemert per-square probs)
    roi_inner: float = 0.6
    roi_shift: float = 0.0         # >0 for tilted cameras (look higher up the square)
    min_gain: float = 4.0
    two_ply: bool = True
    patience: int = 3              # quiet moments to wait for a consistent reading before accepting
    max_side: int = 1280
    start_sec: float = 0.0         # skip the video before this time (e.g. restart mid-game)
    end_sec: float = 0.0           # stop here (0 = end of video)
    hands_every_frame: bool = False  # run the hand detector on moving frames too (for the timeline)
    enhance: str = "auto"          # contrast filter for the state features: auto | none | clahe | clahe_strong


@dataclass
class MoveRecord:
    ply: int
    uci: str
    san: str
    t: float
    frame: int
    gain: float
    margin: float
    in_event_with: int = 1          # moves accepted at the same quiet moment
    truth_uci: str | None = None
    correct: bool | None = None


@dataclass
class Event:
    t: float
    frame: int
    decision: list[str]
    gain: float
    margin: float
    max_change: float
    n_changed: int
    residual: int = 0
    accepted: bool = False


@dataclass
class TrackResult:
    video: str
    settings: dict
    moves: list[MoveRecord] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    final_fen: str = ""
    start_t: float | None = None
    start_fen: str = chess.STARTING_FEN
    start_mismatch: list[str] = field(default_factory=list)   # squares unlike the start position
    end_mismatch: list[str] = field(default_factory=list)     # squares unlike the tracked board at the end
    end_t: float | None = None
    timeline: list = field(default_factory=list, repr=False)  # per sampled frame, see track()
    enhance: str = "none"                                      # contrast filter used
    enhance_scores: dict = field(default_factory=dict)         # separability per filter (auto)
    evidence: list = field(default_factory=list, repr=False)

    def pgn(self) -> str:
        board = chess.Board(self.start_fen)
        g = chess.pgn.Game()
        if self.start_fen != chess.STARTING_FEN:
            g.setup(board)
        g.headers["Event"] = f"Tracked from {Path(self.video).name}"
        node = g
        for m in self.moves:
            mv = chess.Move.from_uci(m.uci)
            if mv not in board.legal_moves:
                break
            node = node.add_variation(mv)
            board.push(mv)
        return str(g)

    def to_json(self) -> str:
        return json.dumps({"video": self.video, "settings": self.settings, "start_t": self.start_t,
                           "start_fen": self.start_fen, "start_mismatch": self.start_mismatch,
                           "enhance": self.enhance, "enhance_scores": self.enhance_scores,
                           "end_mismatch": self.end_mismatch, "end_t": self.end_t,
                           "timeline_fields": ["t", "motion", "hands_in_view", "hand_over_board", "still"],
                           "timeline": self.timeline,
                           "final_fen": self.final_fen, "moves": [asdict(m) for m in self.moves],
                           "events": [asdict(e) for e in self.events]}, indent=1,
                          default=lambda o: o.item() if hasattr(o, "item") else str(o))


class ModelEvidence:
    """Per-square evidence from the authors' end-to-end model, for the comparison: 13-class
    probabilities summed into empty / white / black, and change = L1 distance between the
    probability vectors of the reference and current frames."""

    def __init__(self, corners_frame: np.ndarray):
        from chessvision.vision.recognize import predict_probs
        self.predict = predict_probs
        x0, y0 = corners_frame.min(0)
        x1, y1 = corners_frame.max(0)
        side = max(x1 - x0, y1 - y0) * 1.6          # ChessReD-like framing: board ~60% of the image
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.box = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)

    def probs(self, frame_bgr: np.ndarray) -> np.ndarray:
        from PIL import Image
        h, w = frame_bgr.shape[:2]
        x0, y0, x1, y1 = self.box
        pad = int(max(0, -x0, -y0, x1 - w, y1 - h)) + 1
        img = cv2.copyMakeBorder(frame_bgr, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        crop = img[int(y0) + pad:int(y1) + pad, int(x0) + pad:int(x1) + pad]
        rgb = cv2.cvtColor(cv2.resize(crop, (1024, 1024), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        return self.predict(np.asarray(Image.fromarray(rgb)), "wrap").numpy()     # (64, 13)

    @staticmethod
    def log_states(p13: np.ndarray) -> np.ndarray:
        p = np.stack([p13[:, 12], p13[:, 0:6].sum(1), p13[:, 6:12].sum(1)], axis=1)
        return np.log(np.clip(p, 1e-4, 1))

    @staticmethod
    def change(p_now: np.ndarray, p_ref: np.ndarray) -> np.ndarray:
        return np.clip(np.abs(p_now - p_ref).sum(1) / 1.5, 0, 1)


def motion_score(now: np.ndarray, before: np.ndarray) -> float:
    """99th percentile of the frame difference after removing the global brightness change:
    a hand or a moving piece changes a few hundred pixels a lot; sensor noise and exposure
    flicker change every pixel a little."""
    d = cv2.GaussianBlur(now - before, (3, 3), 0)
    return float(np.percentile(np.abs(d - np.median(d)), 99))


def track(video: str, settings: Settings | None = None, *, truth: list[str] | None = None,
          corners: np.ndarray | None = None, start_fen: str = chess.STARTING_FEN,
          hand_detector=None, progress: bool = False, keep_evidence: bool = False) -> TrackResult:
    """Track a game. With `truth` (UCI moves), run in *oracle* mode: every accepted move is
    scored against the true next move(s) and the game state is reset to the truth, so one
    error does not cause all later ones (per-move accuracy). With `keep_evidence`, the reference
    and current warped boards and the per-square evidence of every accepted move are kept in
    `result.evidence` (for figures)."""
    st = settings or Settings()
    corners = load_corners(video) if corners is None else np.asarray(corners, dtype=np.float32)
    corners = corners * scale_for(video, st.max_side)
    H = homography(corners)
    grown = board_polygon(corners, grow=0.15)
    H_motion = homography(grown, 128)
    poly = board_polygon(corners, grow=0.08)
    hands = None
    if st.use_hands:
        if hand_detector is None:
            from .hands import HandDetector
            hand_detector = HandDetector()
        hands = hand_detector
    feats_fn = SquareFeatures(st.roi_inner, st.roi_shift)
    model = StateModel()
    mev = ModelEvidence(corners) if st.evidence == "model" else None

    board = chess.Board(start_fen)
    truth_board = chess.Board(start_fen)
    ply0 = 2 * (board.fullmove_number - 1) + (0 if board.turn == chess.WHITE else 1)   # plies before start
    res = TrackResult(video=str(video), settings=asdict(st), start_fen=start_fen)
    prev_small = None
    quiet_needed = max(1, round(st.quiet_sec * st.sample_fps))
    quiet_run, evaluated = 0, False
    recent: list[np.ndarray] = []
    ref_patches = ref_probs = ref_warp = None
    last_seen, last_seen_t = None, None
    t_ply = 0
    waited = 0
    last_squares: set[int] = set()

    for fr in frames(video, st.sample_fps, st.max_side, st.start_sec):
        if st.end_sec and fr.t > st.end_sec:
            break
        small = cv2.cvtColor(warp(fr.image, H_motion, 128), cv2.COLOR_BGR2GRAY).astype(np.float32)
        motion = motion_score(small, prev_small) if prev_small is not None else 0.0
        prev_small = small
        hand, n_hands = False, -1                               # -1: hand detector not run
        if hands is not None and (motion < st.motion_thresh or st.hands_every_frame):
            n_hands, hand = hands.check(fr.image, poly)
        still = motion < st.motion_thresh and not hand
        # timeline: time, motion, hands in view (-1 not checked), hand over board, still
        res.timeline.append((round(fr.t, 3), round(motion, 1), n_hands, bool(hand), bool(still)))
        if not still:
            quiet_run, evaluated, recent = 0, False, []
            continue
        quiet_run += 1
        recent = (recent + [fr.image])[-3:]
        if quiet_run < quiet_needed or evaluated:
            continue
        evaluated = True

        img = np.mean(recent, axis=0).astype(np.uint8)          # average the last quiet frames
        wb = warp(img, H)
        feats, patches = feats_fn(wb)
        p13 = mev.probs(img) if mev is not None else None

        if ref_patches is None:                                 # starting position
            start_states = states_of(board)
            if st.enhance == "auto":
                # Pick the contrast filter that best separates empty / white / black on this
                # video's start position (labels known), e.g. light pieces on light squares.
                # Only the start frame is used, never the moves being evaluated.
                for kind in ENHANCEMENTS:
                    f = SquareFeatures(st.roi_inner, st.roi_shift, kind)(wb)[0]
                    res.enhance_scores[kind] = round(separability(f, start_states), 2)
                best = max(res.enhance_scores, key=res.enhance_scores.get)
                # a filter must beat no filter clearly to be used
                res.enhance = best if res.enhance_scores[best] >= res.enhance_scores["none"] + 0.5 else "none"
            else:
                res.enhance = st.enhance
            if res.enhance != "none":
                feats_fn = SquareFeatures(st.roi_inner, st.roi_shift, res.enhance)
                feats, patches = feats_fn(wb)
            model.fit(feats, start_states)
            ref_patches, ref_probs, ref_warp = patches, p13, wb
            res.start_t = fr.t
            # Squares that do not look like the position we were told is on the board: a wrong
            # --start-ply/--fen, a wrong --start time, or a piece still in a hand.
            seen = model.log_probs(feats).argmax(1)
            res.start_mismatch = [chess.square_name(chess.square(i % 8, 7 - i // 8))
                                  for i in np.flatnonzero(seen != start_states)]
            if progress:
                filt = f", contrast filter {res.enhance}" + (f" (separability {res.enhance_scores})"
                                                             if res.enhance_scores else "")
                print(f"{fr.t:7.1f}s  start position fitted{filt}", flush=True)
                if len(res.start_mismatch) > 2:
                    print(f"  WARNING: {len(res.start_mismatch)} squares do not look like the start position "
                          f"({' '.join(res.start_mismatch)}). Check --start-ply/--fen and --start.", flush=True)
            continue

        if mev is not None:
            log_state, p_change = ModelEvidence.log_states(p13), ModelEvidence.change(p13, ref_probs)
        else:
            d = change_scores(patches, ref_patches)
            log_state, p_change = model.log_probs(feats), change_probs(d)
        dec = decide(board, log_state, p_change, min_gain=st.min_gain, two_ply=st.two_ply)
        last_seen, last_seen_t = log_state.argmax(1), fr.t
        # Consistency check: a move is accepted only if it explains every changed square (a hand
        # or shadow resting on the board leaves changes no legal move explains). After
        # `patience` inconsistent quiet moments in a row, accept the best reading anyway
        # (a nudged piece should not stall the game).
        consistent = bool(dec.residual == 0 or (dec.residual == 1 and dec.margin >= 10))
        waited = waited + 1 if dec.moves and not consistent else 0
        accept = bool(dec.moves) and (consistent or waited >= st.patience)
        res.events.append(Event(fr.t, fr.index, [m.uci() for m in dec.moves], round(float(dec.gain), 2),
                                round(float(dec.margin), 2), round(float(p_change.max()), 3),
                                int((p_change > 0.5).sum()), int(dec.residual), bool(accept)))
        if not accept:
            if dec.moves:
                continue                                        # wait for a cleaner quiet moment
            changed = set(np.flatnonzero(p_change > 0.5).tolist())
            if p_change.max() < 0.2 or (changed and changed <= last_squares):
                # Nothing happened (absorb slow lighting drift), or the only differences are on
                # the squares of the move just accepted: that reference frame was taken while a
                # hand or a settling piece was still there. Refresh the reference.
                ref_patches, ref_probs, ref_warp = patches, p13, wb
                if changed:
                    model.update(feats, states_of(board))
            continue

        before_states = states_of(board)
        if keep_evidence:
            res.evidence.append({"ply": ply0 + len(res.moves) + 1, "t": fr.t, "moves": [m.uci() for m in dec.moves],
                                 "fen_before": board.fen(), "reference": ref_warp, "current": wb,
                                 "p_change": p_change.copy(), "p_state": np.exp(log_state),
                                 "second": [m.uci() for m in dec.second], "margin": float(dec.margin)})
        for k, mv in enumerate(dec.moves):
            rec = MoveRecord(ply0 + len(res.moves) + 1, mv.uci(), board.san(mv), fr.t, fr.index,
                             round(float(dec.gain), 2), round(float(dec.margin), 2), len(dec.moves))
            if truth is not None:
                rec.truth_uci = truth[t_ply] if t_ply < len(truth) else None
                rec.correct = rec.truth_uci == rec.uci
            board.push(mv)
            if truth is not None:
                if t_ply < len(truth):
                    truth_board.push(chess.Move.from_uci(truth[t_ply]))
                t_ply += 1
            res.moves.append(rec)
            if progress:
                flag = "" if rec.correct in (None, True) else f"   ✗ truth {rec.truth_uci}"
                num = f"{(rec.ply + 1) // 2}{'.' if rec.ply % 2 else '...'}"
                print(f"{fr.t:7.1f}s  {num:>5} {rec.san:8s} gain {dec.gain:6.1f} margin {dec.margin:6.1f}{flag}",
                      flush=True)
        if truth is not None:
            board = truth_board.copy()                          # oracle: continue from the truth
        last_squares = set(np.flatnonzero(states_of(board) != before_states).tolist())
        ref_patches, ref_probs, ref_warp = patches, p13, wb
        model.update(feats, states_of(board))
    res.final_fen = board.fen()
    if last_seen is not None:
        # Squares whose state at the last quiet moment disagrees with the tracked board: something
        # no legal move explained (an illegal placement, a knocked piece, a half-made move).
        res.end_mismatch = [chess.square_name(chess.square(i % 8, 7 - i // 8))
                            for i in np.flatnonzero(last_seen != states_of(board))]
        res.end_t = last_seen_t
    return res
