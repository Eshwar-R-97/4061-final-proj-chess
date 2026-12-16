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

--serve runs it as a local web page (http://localhost:8765) instead of a file. Then the page can
also *edit the corners*: press "Edit corners", drag a1/h1/h8/a8 onto the outer corners of the
8×8 grid (the drawn grid follows), optionally "Snap to grid" (automatic refinement), then
"Save & retrack" (writes <video>.corners.json and tracks that video again).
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
from chessvision.tracker.geometry import corners_path, load_corners, refine_corners, save_corners
from chessvision.tracker.testgame import fen_after, rows
from chessvision.tracker.video import read_frame, video_info
from scripts.check_game import check

OUT = Path("results/viewer/index.html")
ADVICE_CACHE = Path("results/viewer/advice_cache.json")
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
    from scripts.make_board_videos import display_path
    disp = display_path(video)
    use_disp = disp.exists() and disp.stat().st_mtime > corners_path(str(video)).stat().st_mtime
    rel = lambda p: os.path.relpath(Path(p).resolve(), OUT.parent.resolve())
    return {"name": video.name, "src": rel(disp if use_disp else video), "src_orig": rel(video),
            "board_view": use_disp,
            "duration": info["frames"] / info["fps"] if info["fps"] else 0, "size": f"{info['width']}x{info['height']}",
            "start_ply": start_ply, "start_t": tr.get("start_t"), "moves": moves, "positions": positions,
            "timeline": tr.get("timeline", []),
            "events": [{"t": e["t"], "accepted": e["accepted"], "residual": e["residual"],
                        "n_changed": e["n_changed"], "decision": e["decision"]} for e in tr["events"]],
            "check_lines": saved["check_lines"], "end_mismatch": tr.get("end_mismatch", []),
            "path": str(video), "corners": load_corners(str(video)).tolist(),
            "frame_w": info["width"], "frame_h": info["height"], "fps": info["fps"],
            "enhance": tr.get("enhance"), "enhance_scores": tr.get("enhance_scores", {}),
            "start_mismatch": tr.get("start_mismatch", [])}


def build(videos: list[Path], args, hands, cache: dict, retrack: set[str] = frozenset()) -> int:
    entries = []
    for v in videos:
        print(f"{v.name}", flush=True)
        a = argparse.Namespace(**{**vars(args), "retrack": args.retrack or v.name in retrack})
        entries.append(video_entry(v, a, hands, cache))
    ADVICE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    ADVICE_CACHE.write_text(json.dumps(cache))
    script = [{"ply": int(r["ply"]), "san": r["san"], "uci": r["uci"], "fen": r["fen_after"]} for r in rows()]
    data = {"videos": entries, "script": script, "script_start_fen": chess.STARTING_FEN}
    html = TEMPLATE.read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html)
    print(f"wrote {OUT} ({len(entries)} video(s))")
    return len(entries)


def serve(videos: list[Path], args, hands, cache: dict) -> None:
    """Serve the repository folder (so the page's relative video paths work), with HTTP range
    requests (browsers need them to seek in video) and two endpoints for the corner editor."""
    import http.server
    import re
    import threading
    import numpy as np

    root = Path.cwd().resolve()
    lock = threading.Lock()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(root), **k)

        def log_message(self, *a):
            pass

        def send_head(self):                                   # add Range support
            rng = self.headers.get("Range")
            path = Path(self.translate_path(self.path))
            if not rng or not path.is_file():
                return super().send_head()
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            size = path.stat().st_size
            start = int(m.group(1)) if m and m.group(1) else 0
            end = int(m.group(2)) if m and m.group(2) else size - 1
            end = min(end, size - 1)
            f = open(path, "rb")
            f.seek(start)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(str(path)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            self._range_left = end - start + 1
            return f

        def copyfile(self, source, outputfile):
            left = getattr(self, "_range_left", None)
            if left is None:
                return super().copyfile(source, outputfile)
            while left > 0:
                buf = source.read(min(1 << 16, left))
                if not buf:
                    break
                try:
                    outputfile.write(buf)
                except (BrokenPipeError, ConnectionResetError):
                    break
                left -= len(buf)

        def _json(self, code: int, obj) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            video = next((v for v in videos if v.name == req.get("video")), None)
            if video is None:
                return self._json(404, {"error": "unknown video"})
            corners = np.array(req.get("corners", []), dtype=np.float32).reshape(-1, 2)
            frame = int(req.get("frame", 0))
            try:
                if self.path == "/api/snap":
                    img = read_frame(str(video), frame)
                    return self._json(200, {"corners": refine_corners(img, corners).tolist()})
                if self.path == "/api/save":
                    with lock:
                        save_corners(str(video), corners, frame)
                        print(f"saved corners for {video.name}; retracking ...", flush=True)
                        from scripts.make_board_videos import make
                        print(make(str(video), 720, 0.07), flush=True)     # cropped/turned copy
                        build(videos, args, hands, cache, retrack={video.name})
                    return self._json(200, {"ok": True})
            except Exception as e:                             # report to the page, keep serving
                return self._json(500, {"error": f"{type(e).__name__}: {e}"})
            return self._json(404, {"error": "unknown endpoint"})

    url = f"http://localhost:{args.port}/{OUT.as_posix()}"
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"serving {url}  (Ctrl-C to stop)", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", nargs="+", default=["data/capture/videos", "data/game/videos"])
    ap.add_argument("--retrack", action="store_true", help="track again even if cached")
    ap.add_argument("--depth", type=int, default=10, help="Stockfish depth per position")
    ap.add_argument("--calibrate", action="store_true", help="click corners for videos that have none")
    ap.add_argument("--serve", action="store_true", help="serve on localhost (enables the corner editor)")
    ap.add_argument("--port", type=int, default=8765)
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
    hands = HandDetector()
    cache = json.loads(ADVICE_CACHE.read_text()) if ADVICE_CACHE.exists() else {}
    build(ready, args, hands, cache)
    if args.serve:
        serve(ready, args, hands, cache)
    elif not args.no_open:
        webbrowser.open(OUT.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
