"""Watch recordings back next to the board the tracker thinks is on the table.

  python -m scripts.viewer [--videos data/capture/videos data/game/videos] [--retrack]
        [--depth 10] [--calibrate] [--no-open]

For every video (an .mp4 is preferred over a .mov of the same name) it tracks the game once
(cached in results/tracking/<video>/viewer_track.json; --retrack to redo), asks Stockfish about
every position, compares the moves with the scripted game, and writes one page,
results/viewer/index.html, which opens in the browser:
  - the video, and next to it a drawn board with the tracked position at the current time
    (last move highlighted, Stockfish's best move as an arrow, squares that differ from the
    script outlined in red, optionally the script's board beside it);
  - a timeline under the video: when a hand is in view / over the board, when things move, when
    the board is still, every move read (green = as scripted, red = not) and moments where
    something changed that no legal move explains;
  - the move list (click a move to jump to it) and the script check (scripts/check_game.py).
Keys: space play/pause, ← → previous/next move, [ ] slower/faster.

Videos without corners are skipped (listed); --calibrate opens the corner-clicking window for each.
A video that starts mid-game needs a sidecar <video>.start.json: {"start_ply": 20, "start": 0}.
"""
import argparse
import json
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

import chess

from chessvision.contract import GameState
from chessvision.engine import analyze
from chessvision.tracker import Settings, track
from chessvision.tracker.geometry import corners_path
from chessvision.tracker.testgame import fen_after, rows
from chessvision.tracker.video import video_info
from scripts.check_game import check

OUT = Path("results/viewer/index.html")
TEMPLATE = Path(__file__).with_name("viewer_template.html")


def find_videos(dirs: list[str]) -> list[Path]:
    found = {}
    for d in dirs:
        p = Path(d)
        if not p.is_dir():
            continue
        for v in sorted(p.iterdir()):
            if v.suffix.lower() in (".mp4", ".mov", ".m4v"):
                key = (v.parent, v.stem)
                if key not in found or v.suffix.lower() == ".mp4":
                    found[key] = v
    return sorted(found.values())


def white_pov(score: dict | None, white_to_move: bool) -> str:
    if not score:
        return ""
    sign = 1 if white_to_move else -1
    if "mate" in score:
        return f"#{sign * score['mate']}"
    return f"{sign * score['cp'] / 100:+.2f}"


def advice(fen: str, depth: int, cache: dict) -> dict:
    if fen in cache:
        return cache[fen]
    b = chess.Board(fen)
    ep = chess.square_name(b.ep_square) if b.has_legal_en_passant() else "-"
    a = analyze(b.board_fen(), GameState("w" if b.turn else "b", b.castling_xfen(), ep), depth=depth)
    out = ({"best_uci": a.best_move_uci, "best_san": a.best_move_san, "score": white_pov(a.score, b.turn)}
           if a.valid else {"best_uci": None, "best_san": None,
                            "score": "game over" if b.is_game_over() else "; ".join(a.problems)})
    cache[fen] = out
    return out


def video_entry(video: Path, args, hands, cache: dict) -> dict:
    side = video.with_suffix(".start.json")
    start = json.loads(side.read_text()) if side.exists() else {}
    start_ply, start_sec = int(start.get("start_ply", 0)), float(start.get("start", 0))
    start_fen = fen_after(start_ply)
    st = Settings(use_hands=True, hands_every_frame=True, start_sec=start_sec)
    cache_file = Path(f"results/tracking/{video.stem}/viewer_track.json")
    if cache_file.exists() and not args.retrack:
        saved = json.loads(cache_file.read_text())
    else:
        print(f"  tracking {video.name} ...", flush=True)
        res = track(str(video), st, start_fen=start_fen, hand_detector=hands)
        report, lines = check(str(video), st, start_ply, start_fen, res=res)
        saved = {"track": json.loads(res.to_json()), "check": report, "check_lines": lines}
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(saved))
    tr = saved["track"]
    script = rows()
    board = chess.Board(start_fen)
    positions = [{"fen": board.fen(), **advice(board.fen(), args.depth, cache)}]
    moves = []
    for m in tr["moves"]:
        exp = script[m["ply"] - 1] if m["ply"] - 1 < len(script) else None
        board.push_uci(m["uci"])
        moves.append({"ply": m["ply"], "san": m["san"], "uci": m["uci"], "t": m["t"],
                      "script_san": exp["san"] if exp else None,
                      "match": (exp["uci"] == m["uci"]) if exp else None})
        positions.append({"fen": board.fen(), **advice(board.fen(), args.depth, cache)})
    info = video_info(str(video))
    return {"name": video.name, "src": os.path.relpath(video.resolve(), OUT.parent.resolve()),
            "duration": info["frames"] / info["fps"] if info["fps"] else 0, "size": f"{info['width']}x{info['height']}",
            "start_ply": start_ply, "start_t": tr.get("start_t"), "moves": moves, "positions": positions,
            "timeline": tr.get("timeline", []),
            "events": [{"t": e["t"], "accepted": e["accepted"], "residual": e["residual"],
                        "n_changed": e["n_changed"], "decision": e["decision"]} for e in tr["events"]],
            "check_lines": saved["check_lines"], "end_mismatch": tr.get("end_mismatch", []),
            "start_mismatch": tr.get("start_mismatch", [])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", nargs="+", default=["data/capture/videos", "data/game/videos"])
    ap.add_argument("--retrack", action="store_true", help="track again even if cached")
    ap.add_argument("--depth", type=int, default=10, help="Stockfish depth per position")
    ap.add_argument("--calibrate", action="store_true", help="click corners for videos that have none")
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = ap.parse_args()

    videos = find_videos(args.videos)
    if not videos:
        print(f"no videos in {' '.join(args.videos)}")
        return 1
    ready, missing = [], []
    for v in videos:
        if not corners_path(str(v)).exists() and args.calibrate:
            print(f"calibrate {v.name}: click a1, h1, h8, a8, then close the check window")
            subprocess.run([sys.executable, "-m", "scripts.calibrate_video", str(v)], check=False)
        (ready if corners_path(str(v)).exists() else missing).append(v)
    if missing:
        print("no corners yet (run with --calibrate, or python -m scripts.calibrate_video VIDEO):")
        for v in missing:
            print(f"  {v}")
    if not ready:
        return 1

    from chessvision.tracker.hands import HandDetector
    hands, cache, entries = HandDetector(), {}, []
    for v in ready:
        print(f"{v.name}", flush=True)
        entries.append(video_entry(v, args, hands, cache))

    script = [{"ply": int(r["ply"]), "san": r["san"], "uci": r["uci"], "fen": r["fen_after"]} for r in rows()]
    data = {"videos": entries, "script": script, "script_start_fen": chess.STARTING_FEN}
    html = TEMPLATE.read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html)
    print(f"wrote {OUT} ({len(entries)} video(s))")
    if not args.no_open:
        webbrowser.open(OUT.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
