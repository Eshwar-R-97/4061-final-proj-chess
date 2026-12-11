"""Select the 30 test positions from real over-the-board games and write data/positions.csv.

Source: complete PGNs of finished Lichess tournament broadcasts (real OTB games, CC0),
cached in data/capture/source_games.pgn so the selection is reproducible offline.

Rules (README 5.3):
  - 10 crowded (>= 24 pieces), 10 mid (14-23), 10 sparse (<= 13)
  - valid, not checkmate/stalemate; playable with one physical set (no promoted extras)
  - >= 4 with castling rights, >= 2 with a legal en passant capture, >= 8 with Black to move
  - at most one position per game
  - P01-P05 dev (one per density group + 2 random), P06-P30 test

Usage: python -m scripts.select_positions [--seed 4061] [--refresh]
"""
import argparse
import csv
import io
import random
from collections import Counter
from pathlib import Path

import chess
import chess.pgn
import requests

from chessvision.contract import GameState
from chessvision.engine import build_board

# Finished classical tournaments (Lichess broadcast tour ids).
TOURNAMENTS = {
    "RK4Hpyz4": "Kazakhstan Chess Cup 2026 Finals (Open)",
    "SAeqyVMB": "8th Yerevan Open 2026",
}
PGN_CACHE = Path("data/capture/source_games.pgn")
OUT = Path("data/positions.csv")

GROUPS = {"crowded": (24, 32), "mid": (14, 23), "sparse": (2, 13)}
PER_GROUP = 10
MIN_PLY = 16                   # skip the opening
SET_LIMITS = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1, chess.KING: 1}


def fetch_pgn(refresh: bool) -> str:
    if PGN_CACHE.exists() and not refresh:
        return PGN_CACHE.read_text()
    parts = []
    for tid, name in TOURNAMENTS.items():
        print(f"downloading {name}")
        r = requests.get(f"https://lichess.org/api/broadcast/{tid}.pgn",
                         headers={"User-Agent": "chessvision-coursework"}, timeout=120)
        r.raise_for_status()
        parts.append(r.text.strip())
    text = "\n\n".join(parts) + "\n"
    PGN_CACHE.parent.mkdir(parents=True, exist_ok=True)
    PGN_CACHE.write_text(text)
    return text


def group_of(n_pieces: int) -> str:
    return next(g for g, (lo, hi) in GROUPS.items() if lo <= n_pieces <= hi)


def physical_ok(board: chess.Board) -> bool:
    return all(len(board.pieces(pt, color)) <= lim
               for color in chess.COLORS for pt, lim in SET_LIMITS.items())


def candidates(pgn_text: str) -> list[dict]:
    out = []
    stream = io.StringIO(pgn_text)
    gi = 0
    while (game := chess.pgn.read_game(stream)) is not None:
        h = game.headers
        if h.get("Variant", "Standard").lower() not in ("standard", "") or "FEN" in h:
            continue
        if h.get("Result", "*") == "*":
            continue                                  # unfinished game
        board = game.board()
        surname = lambda p: h.get(p, "?").split(",")[0].strip()
        name = (f"{h.get('BroadcastName', h.get('Event', '?'))} r{h.get('Round', '?')} "
                f"{surname('White')}-{surname('Black')}")
        url = h.get("GameURL", h.get("Site", ""))
        name = name.replace(",", "")
        for ply, move in enumerate(game.mainline_moves(), start=1):
            san = board.san(move)
            board.push(move)
            if ply < MIN_PLY:
                continue
            placement, turn, castling, ep = board.fen(en_passant="legal").split()[:4]
            state = GameState(turn, castling, ep)
            _, problems = build_board(placement, state)
            if problems or not physical_ok(board):
                continue
            move_no = (ply + 1) // 2
            out.append({
                "game": gi, "placement": placement, "turn": turn, "castling": castling, "ep": ep,
                "n": len(board.piece_map()), "group": group_of(len(board.piece_map())),
                "source": f"{name} after {move_no}{'.' if ply % 2 else '...'}{san} {url}",
            })
        gi += 1
    return out


def pick(cands: list[dict], seed: int) -> list[dict] | None:
    rng = random.Random(seed)
    pool = cands[:]
    rng.shuffle(pool)
    chosen: list[dict] = []
    used_games: set[int] = set()
    need = Counter({g: PER_GROUP for g in GROUPS})

    def take(pred, k):
        for c in pool:
            if k == 0:
                break
            if c["game"] in used_games or need[c["group"]] == 0 or not pred(c):
                continue
            chosen.append(c)
            used_games.add(c["game"])
            need[c["group"]] -= 1
            k -= 1
        return k == 0

    ok = take(lambda c: c["ep"] != "-", 2)
    ok &= take(lambda c: c["castling"] != "-" and c["ep"] == "-", 4)
    n_black = sum(c["turn"] == "b" for c in chosen)
    ok &= take(lambda c: c["turn"] == "b", max(0, 8 - n_black))
    ok &= take(lambda c: True, sum(need.values()))
    return chosen if ok and len(chosen) == 3 * PER_GROUP else None


def assign_ids(chosen: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed + 1)
    rest = chosen[:]
    rng.shuffle(rest)
    dev = []
    for g in GROUPS:                                  # one per density group
        c = next(c for c in rest if c["group"] == g)
        dev.append(c)
        rest.remove(c)
    dev += rest[:2]                                   # plus 2 random
    rest = rest[2:]
    rows = []
    for i, c in enumerate(dev + rest, start=1):
        rows.append({"position_id": f"P{i:02d}", "split": "dev" if i <= 5 else "test",
                     **{k: c[k] for k in ("placement", "turn", "castling", "ep", "source")}})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=4061)
    ap.add_argument("--refresh", action="store_true", help="re-download the source PGN")
    args = ap.parse_args()

    cands = candidates(fetch_pgn(args.refresh))
    print(f"{len(cands)} candidate positions from {len({c['game'] for c in cands})} games")
    for attempt in range(50):
        chosen = pick(cands, args.seed + attempt)
        if chosen:
            break
    else:
        raise SystemExit("could not satisfy the constraints; add more source games")

    rows = assign_ids(chosen, args.seed)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["position_id", "split", "placement", "turn", "castling", "ep", "source"])
        w.writeheader()
        w.writerows(rows)

    groups = Counter(group_of(len(chess.Board(r["placement"] + " w - - 0 1").piece_map())) for r in rows)
    print(f"wrote {OUT}: groups={dict(groups)}, black to move={sum(r['turn'] == 'b' for r in rows)}, "
          f"castling={sum(r['castling'] != '-' for r in rows)}, ep={sum(r['ep'] != '-' for r in rows)}")


if __name__ == "__main__":
    main()
