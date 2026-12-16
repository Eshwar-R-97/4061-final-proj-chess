"""Report figures from results/eval (README 5.8).

Writes to results/figures/: fig1_examples.png, fig2_all_correct_by_angle.png,
fig3_errors_per_board.png, fig4_confusion.png, fig5_error_heatmap.png, table1_summary.md.
If the evaluation came from simulated recognition results (SIMULATED marker), every figure
and the table say so.

Usage: python -m scripts.make_figures [--eval-dir results/eval] [--recognition-dir results/recognition]
                                      [--out results/figures]
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from chessvision.contract import CLASS_SYMBOLS, RecognitionResult, placement_to_classes  # noqa: E402
from chessvision.engine.draw import draw_board  # noqa: E402

ANGLES = ["overhead", "tilt", "low"]
# Categorical slots 1-3 of the validated reference palette (all-pairs safe), fixed per angle.
COLOR = {"overhead": "#257de0", "tilt": "#f47230", "low": "#00b894"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#f5f9fe", "#9cc3ef", "#257de0", "#0c3f7f"])
CLASS_LABELS = [f"{'w' if s.isupper() else 'b'}{s.upper()}" if s else "empty" for s in CLASS_SYMBOLS]

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": "#999999", "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150,
    "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(open(path)))


def truthy(v: str) -> bool:
    return str(v).lower() in ("true", "1")


def stamp(fig, simulated: bool) -> None:
    if simulated:
        fig.text(0.5, 1.0, "SIMULATED DATA: synthetic recognition results, not real measurements",
                 ha="center", va="bottom", fontsize=10, weight="bold", color=TEXT,
                 bbox=dict(boxstyle="round,pad=0.4", facecolor="#fff3cd", edgecolor="#c9a227"))


def style_axis(ax) -> None:
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- fig 1
def load_photo(path: Path, crop_box) -> np.ndarray | None:
    if not path.exists():
        return None
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if crop_box:
        im = im.crop(tuple(crop_box))
    im.thumbnail((900, 900))
    return np.asarray(im)


def first_problem(problems: str, width: int = 34) -> str:
    """First problem only, shortened, so panel titles don't run into each other."""
    first = problems.split("; ")[0]
    more = problems.count("; ")
    first = first if len(first) <= width else first[:width - 1] + "…"
    return first + (f" (+{more} more)" if more else "")


def fig1(per_photo, positions, rec_dir: Path, out: Path, simulated: bool) -> None:
    def score(r):
        return (int(r["n_wrong_squares"]), not truthy(r["move_agrees"]))

    picks = []
    for angle in ANGLES:
        rows = [r for r in per_photo if r["angle"] == angle and r["pred_problems"] != "missing recognition result"]
        if rows:
            best = min(rows, key=score)
            picks.append((f"{angle}: best case", best))
    failures = [r for r in per_photo if r["pred_problems"] != "missing recognition result"]
    if failures:
        worst = max(failures, key=lambda r: (not truthy(r["pred_valid"]), int(r["n_wrong_squares"])))
        picks.append((f"{worst['angle']}: failure", worst))
    if not picks:
        return

    fig, axes = plt.subplots(len(picks), 3, figsize=(10, 3.4 * len(picks)))
    axes = np.atleast_2d(axes)
    for row_axes, (label, r) in zip(axes, picks):
        pos = positions[r["position_id"]]
        rec = RecognitionResult.from_json((rec_dir / r["angle"] / f"{r['position_id']}.json").read_text())
        ax = row_axes[0]
        img = load_photo(Path(rec.image), rec.crop_box)
        if img is None:
            ax.text(0.5, 0.5, "photo not available", ha="center", va="center", color=TEXT2)
            ax.set_facecolor("#f2f2f2")
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            ax.imshow(img)
            ax.axis("off")
        ax.set_title(f"{r['position_id']} · {label}", fontsize=10, loc="left")

        wrong = [i for i, (a, b) in enumerate(zip(placement_to_classes(pos["placement"]),
                                                   placement_to_classes(rec.placement))) if a != b]
        verdict = (f"{r['n_wrong_squares']} wrong square(s); "
                   + (f"move {r['pred_move']} ({'matches' if truthy(r['move_agrees']) else 'differs'})"
                      if truthy(r["pred_valid"]) else "INVALID: " + first_problem(r["pred_problems"])))
        draw_board(row_axes[1], rec.placement, outline=wrong,
                   arrow=r["pred_move"] if truthy(r["pred_valid"]) and r["pred_move"] else None)
        row_axes[1].set_title(f"Predicted (wrong squares outlined)\n{verdict}", fontsize=8.5)
        draw_board(row_axes[2], pos["placement"], arrow=r["ref_move"] or None)
        row_axes[2].set_title(f"Reference, best move {r['ref_move']}", fontsize=8.5)
    fig.tight_layout()
    stamp(fig, simulated)
    fig.savefig(out / "fig1_examples.png")
    plt.close(fig)


# ---------------------------------------------------------------- fig 2
def fig2(summary, out: Path, simulated: bool) -> None:
    n = int(summary[0]["n_positions"])
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6), sharey=True)
    for ax, (key, title) in zip(axes, [("all_correct", "All 64 squares correct"),
                                       ("move_agree", "Best move matches reference")]):
        x = np.arange(len(summary))
        vals = [int(s[key]) for s in summary]
        lo = [v - float(s[f"{key}_ci_low"]) for v, s in zip(vals, summary)]
        hi = [float(s[f"{key}_ci_high"]) - v for v, s in zip(vals, summary)]
        ax.bar(x, vals, width=0.55, color=[COLOR[s["angle"]] for s in summary], zorder=2)
        ax.errorbar(x, vals, yerr=[lo, hi], fmt="none", ecolor="#444444", elinewidth=1.2, capsize=4, zorder=3)
        for xi, v in zip(x, vals):
            ax.text(xi + 0.08, v + 0.4, f"{v}/{n}", ha="left", va="bottom", fontsize=9, color=TEXT)
        ax.set_xticks(x, [s["angle"] for s in summary])
        ax.set_title(title, fontsize=11, loc="left")
        ax.set_ylim(0, n)
        style_axis(ax)
    axes[0].set_ylabel(f"positions (of {n})")
    fig.text(0.01, -0.02, "Error bars: 95% Wilson intervals. Invalid reconstructions count as failures.",
             fontsize=8, color=TEXT2)
    fig.tight_layout()
    stamp(fig, simulated)
    fig.savefig(out / "fig2_all_correct_by_angle.png")
    plt.close(fig)


# ---------------------------------------------------------------- fig 3
def fig3(per_photo, out: Path, simulated: bool) -> None:
    bins = ["0", "1", "2", "3+"]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    width = 0.26
    for k, angle in enumerate(ANGLES):
        rows = [r for r in per_photo if r["angle"] == angle]
        counts = [0, 0, 0, 0]
        for r in rows:
            counts[min(int(r["n_wrong_squares"]), 3)] += 1
        ax.bar(np.arange(4) + (k - 1) * (width + 0.02), counts, width=width, color=COLOR[angle],
               label=angle, zorder=2)
    ax.set_xticks(np.arange(4), bins)
    ax.set_xlabel("wrong squares per board")
    ax.set_ylabel("photos")
    ax.legend(frameon=False, ncols=3, loc="upper right")
    style_axis(ax)
    ax.set_title("Errors per board, by camera angle", fontsize=11, loc="left")
    fig.tight_layout()
    stamp(fig, simulated)
    fig.savefig(out / "fig3_errors_per_board.png")
    plt.close(fig)


# ---------------------------------------------------------------- fig 4
def read_matrix(path: Path) -> np.ndarray:
    rows = list(csv.reader(open(path)))[1:]
    return np.array([[int(v) for v in r[1:]] for r in rows])


def fig4(eval_dir: Path, out: Path, simulated: bool) -> None:
    m = read_matrix(eval_dir / "confusion.csv")
    with np.errstate(invalid="ignore", divide="ignore"):
        norm = np.nan_to_num(m / m.sum(axis=1, keepdims=True))
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    im = ax.imshow(norm, cmap=SEQ, vmin=0, vmax=1)
    for i in range(13):
        for j in range(13):
            if m[i, j]:
                ax.text(j, i, str(m[i, j]), ha="center", va="center", fontsize=7,
                        color="white" if norm[i, j] > 0.55 else TEXT)
    ax.set_xticks(range(13), CLASS_LABELS, rotation=45, ha="right")
    ax.set_yticks(range(13), CLASS_LABELS)
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    ax.spines[:].set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("share of true class (row-normalized)")
    ax.set_title("Square confusion matrix, all angles (cell text = count)", fontsize=11, loc="left")
    fig.tight_layout()
    stamp(fig, simulated)
    fig.savefig(out / "fig4_confusion.png")
    plt.close(fig)


# ---------------------------------------------------------------- fig 5
def fig5(eval_dir: Path, out: Path, simulated: bool) -> None:
    rows = read_csv(eval_dir / "square_errors.csv")
    grids = {}
    for a in ANGLES:
        g = np.zeros((8, 8))
        for r in rows:
            if r["angle"] == a and int(r["n_photos"]):
                i = int(r["square_index"])
                g[i // 8, i % 8] = int(r["n_wrong"]) / int(r["n_photos"])
        grids[a] = g
    vmax = max(0.05, max(g.max() for g in grids.values()))
    fig, axes = plt.subplots(1, 3, figsize=(11, 4))
    for ax, a in zip(axes, ANGLES):
        im = ax.imshow(grids[a], cmap=SEQ, vmin=0, vmax=vmax)
        ax.set_xticks(range(8), list("abcdefgh"))
        ax.set_yticks(range(8), [str(8 - k) for k in range(8)])
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
        ax.set_title(f"{a}", fontsize=11, loc="left")
    cb = fig.colorbar(im, ax=axes, fraction=0.02, pad=0.02)
    cb.set_label("error rate per square")
    fig.suptitle("Error rate by square (rank 1, nearest the camera, at the bottom)", x=0.06, ha="left",
                 fontsize=11)
    stamp(fig, simulated)
    fig.savefig(out / "fig5_error_heatmap.png")
    plt.close(fig)


# ---------------------------------------------------------------- table 1
def table1(summary, eval_dir: Path, out: Path, simulated: bool) -> None:
    lines = []
    if simulated:
        lines += ["> **SIMULATED DATA**: synthetic recognition results, not real measurements.", ""]
    lines += ["| Angle | All 64 correct | 95% CI | Occupied acc. | Empty acc. | Invalid | Move agrees | 95% CI |",
              "|---|---|---|---|---|---|---|---|"]
    for s in summary:
        n = int(s["n_positions"])
        lines.append(
            f"| {s['angle']} | {s['all_correct']}/{n} | {float(s['all_correct_ci_low']) / n:.0%}–"
            f"{float(s['all_correct_ci_high']) / n:.0%} | {float(s['occupied_acc']):.1%} | {float(s['empty_acc']):.1%} | "
            f"{s['n_invalid']} | {s['move_agree']}/{n} | {float(s['move_agree_ci_low']) / n:.0%}–"
            f"{float(s['move_agree_ci_high']) / n:.0%} |")
    mc = read_csv(eval_dir / "mcnemar.csv")
    lines += ["", "Paired comparisons (exact McNemar; b = first angle right and second wrong, c = reverse):", "",
              "| Angles | Metric | b | c | p |", "|---|---|---|---|---|"]
    for r in mc:
        lines.append(f"| {r['angle_a']} vs {r['angle_b']} | {r['metric']} | {r['b']} | {r['c']} | {r['p_value']} |")
    (out / "table1_summary.md").write_text("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eval-dir", type=Path, default=Path("results/eval"))
    ap.add_argument("--recognition-dir", type=Path, default=Path("results/recognition"))
    ap.add_argument("--positions", default="data/positions.csv")
    ap.add_argument("--out", type=Path, default=Path("results/figures"))
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    simulated = (args.eval_dir / "SIMULATED").exists()
    per_photo = read_csv(args.eval_dir / "per_photo.csv")
    summary = read_csv(args.eval_dir / "summary.csv")
    positions = {r["position_id"]: r for r in read_csv(args.positions)}

    fig1(per_photo, positions, args.recognition_dir, args.out, simulated)
    fig2(summary, args.out, simulated)
    fig3(per_photo, args.out, simulated)
    fig4(args.eval_dir, args.out, simulated)
    fig5(args.eval_dir, args.out, simulated)
    table1(summary, args.eval_dir, args.out, simulated)
    print(f"wrote figures to {args.out}/" + (" (SIMULATED)" if simulated else ""))


if __name__ == "__main__":
    main()
