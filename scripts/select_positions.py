"""Select the 30 test positions from real over-the-board games and write data/positions.csv.

Source: complete PGNs of finished Lichess tournament broadcasts (real OTB games, CC0),
cached in data/capture/source_games.pgn so the selection is reproducible offline.

Rules (README 5.3):
  - 10 crowded (>= 24 pieces), 10 mid (14-23), 10 sparse (<= 13)
  - valid, not checkmate/stalemate; playable with our physical set (no promoted extras, and
    none of the pieces our set is missing: --missing, default R r p = one white rook, one black
    rook and one black pawn)
  - >= 4 with castling rights, >= 2 with a legal en passant capture, >= 8 with Black to move
  - at most one position per game
  - 5 dev (one per density group + 2 random) and 25 test, in the `split` column
  - numbered in shooting order: most pieces first, so the shoot mostly removes pieces

Previously selected positions that still satisfy the rules are kept first (--keep FILE,
default the current data/positions.csv), and the rest are filled from the source games.

Usage: python -m scripts.select_positions [--seed 4061] [--missing R r p] [--keep FILE|none] [--refresh]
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
    # added when the set turned out to be missing R, r, p (fewer usable positions per game)
    "4TpVhDCO": "1st International Aral Chess",
    "la9Vs7Vy": "2026 Halifax Christmas Chess Festival",
    "0SiLdDhp": "Vienna Advent Open",
    "iSldnVU7": "2026 Turkish Championship",
    "034URIZZ": "7th Festival Internazionale Roma Citta Aperta",
    "FVTQYDEO": "92nd Brazilian Championship Final",
    "UBCejtKQ": "Campionato Italiano 2026",
    "F1ykJlgW": "101st Argentine Championship Final",
    "hCO31mDM": "Estonian Chess Championship 2026",
}
PGN_CACHE = Path("data/capture/source_games.pgn")
OUT = Path("data/positions.csv")

GROUPS = {"crowded": (24, 32), "mid": (14, 23), "sparse": (2, 13)}
PER_GROUP = 10
MIN_PLY = 16                   # skip the opening
FULL_SET = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1, chess.KING: 1}
# Pieces missing from the set we photograph (FEN symbols; repeat a symbol for two missing).
SET_MISSING = ["R", "r", "p"]


def set_limits(missing: list[str]) -> dict[tuple[bool, int], int]:
    limits = {(c, pt): n for c in chess.COLORS for pt, n in FULL_SET.items()}
    for sym in missing:
        piece = chess.Piece.from_symbol(sym)
        limits[(piece.color, piece.piece_type)] -= 1
    return limits


SET_LIMITS = set_limits(SET_MISSING)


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


def physical_ok(board: chess.Board, limits=None) -> bool:
    limits = limits or SET_LIMITS
    return all(len(board.pieces(pt, color)) <= lim for (color, pt), lim in limits.items())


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


def game_key(c: dict) -> str:
    return c["source"].split()[-1]                    # the game URL


def kept_positions(path: str) -> list[dict]:
    """Rows of an earlier positions.csv that still pass every rule with the current set."""
    if not path or path == "none" or not Path(path).exists():
        return []
    out = []
    for r in csv.DictReader(open(path)):
        state = GameState.parse(r["turn"], r["castling"], r["ep"])
        board, problems = build_board(r["placement"], state)
        if problems or not physical_ok(board):
            continue
        out.append({**{k: r[k] for k in ("placement", "turn", "castling", "ep", "source")},
                    "group": group_of(len(board.piece_map()))})
    return out


def pick(cands: list[dict], seed: int, keep: list[dict] = ()) -> list[dict] | None:
    rng = random.Random(seed)
    pool = cands[:]
    rng.shuffle(pool)
    chosen: list[dict] = []
    used_games: set[str] = set()
    need = Counter({g: PER_GROUP for g in GROUPS})
    for c in keep:
        if need[c["group"]] and game_key(c) not in used_games:
            chosen.append(c)
            used_games.add(game_key(c))
            need[c["group"]] -= 1

    def take(pred, k):
        for c in pool:
            if k <= 0:
                break
            if game_key(c) in used_games or need[c["group"]] == 0 or not pred(c):
                continue
            chosen.append(c)
            used_games.add(game_key(c))
            need[c["group"]] -= 1
            k -= 1
        return k <= 0

    ok = take(lambda c: c["ep"] != "-", 2 - sum(c["ep"] != "-" for c in chosen))
    ok &= take(lambda c: c["castling"] != "-" and c["ep"] == "-",
               4 - sum(c["castling"] != "-" for c in chosen))
    n_black = sum(c["turn"] == "b" for c in chosen)
    ok &= take(lambda c: c["turn"] == "b", max(0, 8 - n_black))
    ok &= take(lambda c: True, sum(need.values()))
    return chosen if ok and len(chosen) == 3 * PER_GROUP else None


def piece_counts(placement: str) -> Counter:
    return Counter(ch for ch in placement if ch.isalpha())


def to_add(prev: str | None, nxt: str) -> int:
    """Pieces that must be brought back to the board going from `prev` to `nxt`."""
    if prev is None:
        return 0
    return sum((piece_counts(nxt) - piece_counts(prev)).values())


def shooting_order(chosen: list[dict]) -> list[dict]:
    """Most pieces first, so the shoot mostly removes pieces; ties broken by fewest additions."""
    rest = sorted(chosen, key=lambda c: (-sum(piece_counts(c["placement"]).values()), c["placement"]))
    out: list[dict] = []
    while rest:
        n = sum(piece_counts(rest[0]["placement"]).values())
        tied = [c for c in rest if sum(piece_counts(c["placement"]).values()) == n]
        prev = out[-1]["placement"] if out else None
        best = min(tied, key=lambda c: to_add(prev, c["placement"]))
        out.append(best)
        rest.remove(best)
    return out


def assign_ids(chosen: list[dict], seed: int) -> list[dict]:
    """IDs follow the shooting order (P01 = most pieces). Dev = one per density group + 2 random,
    marked in the `split` column (they are spread through the shoot, not P01-P05)."""
    rng = random.Random(seed + 1)
    rest = chosen[:]
    rng.shuffle(rest)
    dev = []
    for g in GROUPS:
        c = next(c for c in rest if c["group"] == g)
        dev.append(c)
        rest.remove(c)
    dev += rest[:2]
    dev_ids = {id(c) for c in dev}
    rows = []
    for i, c in enumerate(shooting_order(chosen), start=1):
        rows.append({"position_id": f"P{i:02d}", "split": "dev" if id(c) in dev_ids else "test",
                     **{k: c[k] for k in ("placement", "turn", "castling", "ep", "source")}})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=4061)
    ap.add_argument("--refresh", action="store_true", help="re-download the source PGN")
    ap.add_argument("--missing", nargs="*", default=SET_MISSING,
                    help="FEN symbols of pieces missing from the physical set (default: R r p)")
    ap.add_argument("--keep", default=str(OUT),
                    help="earlier positions.csv whose still-valid rows are kept first, or 'none'")
    args = ap.parse_args()
    global SET_LIMITS
    SET_LIMITS = set_limits(args.missing)
    print(f"set is missing: {' '.join(args.missing) or 'nothing'}")
    keep = kept_positions(args.keep)
    print(f"keeping {len(keep)} earlier positions that the set can still show")

    cands = candidates(fetch_pgn(args.refresh))
    print(f"{len(cands)} candidate positions from {len({c['game'] for c in cands})} games")
    for attempt in range(50):
        chosen = pick(cands, args.seed + attempt, keep)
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
    adds = [to_add(rows[i - 1]["placement"] if i else None, r["placement"]) for i, r in enumerate(rows)]
    print(f"pieces to put back between consecutive positions: {sum(adds)} in total "
          f"(max {max(adds)} at once)")
    print(f"dev: {', '.join(r['position_id'] for r in rows if r['split'] == 'dev')}")
    print(f"wrote {OUT}: groups={dict(groups)}, black to move={sum(r['turn'] == 'b' for r in rows)}, "
          f"castling={sum(r['castling'] != '-' for r in rows)}, ep={sum(r['ep'] != '-' for r in rows)}")


if __name__ == "__main__":
    main()
