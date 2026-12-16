"""Does a video follow the scripted test game? Report where it stops following it.

  python -m scripts.check_game data/game/videos/take1.mov [--start-ply N] [--start SEC] [--end SEC]
        [--no-hands] [--out results/tracking/<video>]

The tracker follows the video on its own (it is not told the script), then its moves are compared
with data/game/moves.csv:
  - how many plies match the script, and when the last matching one was played;
  - the first deviation: the move expected and the move seen, with the video time, and what was
    played after it (the tracker keeps following the actual game as long as the moves are legal);
  - an incomplete video: it ends before the script does;
  - moments where pieces changed but no legal move explained it (an illegal or half-made move, a
    knocked piece), and the squares that still disagree with the tracked board at the end.
Writes <out>/check.json and <out>/check.txt.
"""
import argparse
import json
import sys
from pathlib import Path

import chess

from chessvision.tracker import Settings, track
from chessvision.tracker.testgame import add_start_args, rows, start_from_args


def move_name(ply: int, san: str) -> str:
    return f"{(ply + 1) // 2}{'.' if ply % 2 else '...'} {san}"


def fmt_t(t: float | None) -> str:
    if t is None:
        return "?"
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


def unexplained_moments(res, after_t: float) -> list[dict]:
    """Runs of quiet moments where squares changed but nothing legal explained them."""
    runs, cur = [], None
    for e in res.events:
        bad = (not e.accepted) and e.n_changed > 0 and (e.residual > 0 or not e.decision) and e.t >= after_t
        if bad:
            if cur is None:
                cur = {"from": e.t, "to": e.t, "n": 0, "max_changed": 0}
            cur["to"], cur["n"] = e.t, cur["n"] + 1
            cur["max_changed"] = max(cur["max_changed"], e.n_changed)
        elif cur is not None:
            runs.append(cur)
            cur = None
    if cur is not None:
        runs.append(cur)
    return runs


def check(video: str, st: Settings, start_ply: int, start_fen: str, res=None) -> tuple[dict, list[str]]:
    """Compare a tracked video with the script. `res`: an existing (free-running) TrackResult."""
    script = rows()[start_ply:]
    res = res or track(video, st, start_fen=start_fen)
    seen = res.moves
    n_match = 0
    while n_match < min(len(seen), len(script)) and seen[n_match].uci == script[n_match]["uci"]:
        n_match += 1
    lines, report = [], {"video": video, "start_ply": start_ply, "script_plies": len(script),
                         "tracked_plies": len(seen), "matching_plies": n_match,
                         "start_mismatch": res.start_mismatch, "end_mismatch": res.end_mismatch}
    last = seen[n_match - 1] if n_match else None
    if res.start_mismatch and len(res.start_mismatch) > 2:
        lines.append(f"WARNING: at the start, {' '.join(res.start_mismatch)} did not look like the start "
                     f"position: check --start-ply/--start.")
    lines.append(f"Follows the script for {n_match} of {len(script)} plies"
                 + (f", up to {move_name(last.ply, last.san)} at {fmt_t(last.t)}." if last else "."))

    if n_match < len(seen):                              # a different move was seen
        dev = seen[n_match]
        exp = script[n_match]
        report["deviation"] = {"ply": dev.ply, "t": dev.t, "expected": exp["san"], "seen": dev.san,
                               "expected_uci": exp["uci"], "seen_uci": dev.uci,
                               "then": [m.san for m in seen[n_match + 1:]]}
        lines.append(f"FIRST DEVIATION at ply {dev.ply}, {fmt_t(dev.t)}: expected "
                     f"{move_name(dev.ply, exp['san'])}, saw {move_name(dev.ply, dev.san)}.")
        if dev.in_event_with > 1:
            lines.append("  (read together with another move at one quiet moment: check the video there)")
        after = seen[n_match + 1:]
        if after:
            lines.append(f"  After it the tracker followed {len(after)} more move(s): "
                         + " ".join(move_name(m.ply, m.san) for m in after[:12])
                         + (" ..." if len(after) > 12 else ""))
    runs = unexplained_moments(res, (last.t if last else 0.0))
    report["unexplained"] = runs
    if n_match == len(seen) and n_match < len(script):
        nxt = script[n_match]
        if runs and res.end_mismatch:                    # the board changed, but not by a legal move
            report["deviation"] = {"ply": int(nxt["ply"]), "t": runs[0]["from"], "expected": nxt["san"],
                                   "seen": None, "squares": res.end_mismatch}
            lines.append(f"FIRST DEVIATION at ply {nxt['ply']}, {fmt_t(runs[0]['from'])}: expected "
                         f"{move_name(int(nxt['ply']), nxt['san'])}, but the board changed in a way no legal "
                         f"move explains (squares {' '.join(res.end_mismatch)}).")
        else:
            report["incomplete"] = {"next_expected": nxt["san"], "next_ply": int(nxt["ply"])}
            lines.append(f"INCOMPLETE: the video ends (or nothing more was read) before ply {nxt['ply']}, "
                         f"{move_name(int(nxt['ply']), nxt['san'])}.")
    elif n_match == len(script):
        lines.append("The whole script was played.")

    for r in runs[:6]:
        lines.append(f"Unexplained change {fmt_t(r['from'])}–{fmt_t(r['to'])}: up to {r['max_changed']} "
                     f"square(s) changed but no legal move fits (illegal or unfinished move, "
                     f"knocked piece, or a hand/shadow).")
    if len(res.end_mismatch) > 0:
        lines.append(f"At the end ({fmt_t(res.end_t)}) {len(res.end_mismatch)} square(s) do not match "
                     f"the tracked position: {' '.join(res.end_mismatch)}.")
    board = chess.Board(start_fen)
    for m in seen:
        board.push_uci(m.uci)
    report["final_fen_tracked"] = board.fen()
    return report, lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--no-hands", action="store_true")
    ap.add_argument("--tilt", action="store_true")
    ap.add_argument("--out")
    add_start_args(ap, fen=False)
    args = ap.parse_args()
    st = Settings(use_hands=not args.no_hands)
    if args.tilt:
        st.roi_shift, st.roi_inner = 0.15, 0.55
    start_fen = start_from_args(args, st)
    report, lines = check(args.video, st, args.start_ply, start_fen)
    out = Path(args.out or f"results/tracking/{Path(args.video).stem}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "check.json").write_text(json.dumps(report, indent=1))
    (out / "check.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
