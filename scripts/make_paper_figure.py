"""Figure: our results next to the paper's, in the paper's metrics (reads results/paper_comparison/summary.md).

  python -m scripts.make_paper_figure [--out results/figures/fig_paper_comparison.png]

Left: per-square error rate. Right: boards with no mistakes. Green = numbers reported in the paper;
orange = the paper's model run by us on our data; blue = our tracker.
"""
import argparse
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = Path("results/paper_comparison/summary.md")
ROWS = [  # (label in the figure, start of the row label in summary.md, group)
    ("Paper: ResNeXt on ChessReD\n(its own set, 2,129 images)", "*Paper: ResNeXt [1] on ChessReD (its", "paper"),
    ("Paper: Chesscog on ChessReD\n(previous method, new set)", "*Paper: Chesscog on ChessReD*", "paper"),
    ("ResNeXt, our rerun on\n20 ChessReD images", "ResNeXt [1], our reproduction", "rerun"),
    ("ResNeXt on our photos\n(75: 3 viewpoints)", "ResNeXt [1] on our photos, all", "ours_data"),
    ("ResNeXt on our video\n(61 still frames)", "ResNeXt [1] on our video", "ours_data"),
    ("Our tracker on the\nsame 61 frames", "**Our tracker", "tracker"),
]
COLOUR = {"paper": "#00b894", "rerun": "#00b894", "ours_data": "#f47230", "tracker": "#257de0"}
TEXT, MUTED = "#191919", "#666666"


def parse() -> dict:
    out = {}
    for line in SRC.read_text().splitlines():
        if not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        for _, key, _ in ROWS:
            if cells[0].startswith(key) and key not in out:     # first match: "ChessReD" before "ChessReD*"
                pct = lambda s: float(re.match(r"[\d.]+", s).group())
                out[key] = {"per_square_error": pct(cells[5]), "no_mistakes": pct(cells[3])}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="results/figures/fig_paper_comparison.png")
    args = ap.parse_args()
    data = parse()
    missing = [k for _, k, _ in ROWS if k not in data]
    if missing:
        raise SystemExit(f"rows missing in {SRC}: {missing}")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    y = list(range(len(ROWS)))[::-1]
    for ax, metric, title, fmt in (
            (axes[0], "per_square_error", "Squares wrong (per-square error rate), %", "{:.1f}%"),
            (axes[1], "no_mistakes", "Boards with no mistakes, %", "{:.1f}%")):
        vals = [data[k][metric] for _, k, _ in ROWS]
        cols = [COLOUR[g] for _, _, g in ROWS]
        ax.barh(y, vals, color=cols, height=0.62)
        for yi, v in zip(y, vals):
            ax.text(v + 1.2, yi, fmt.format(v), va="center", fontsize=8.5, color=TEXT)
        ax.set_xlim(0, 112)
        ax.set_xticks(range(0, 101, 25))
        ax.set_title(title, fontsize=10, loc="left", color=TEXT)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=8)
        ax.grid(axis="x", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
    axes[0].set_yticks(y, [r[0] for r in ROWS], fontsize=8.5, color=TEXT)
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=COLOUR["paper"], label="reported in the paper / our rerun on its data"),
                        Patch(color=COLOUR["ours_data"], label="the paper's model on our chess set"),
                        Patch(color=COLOUR["tracker"], label="our tracker")],
               loc="lower center", ncol=3, frameon=False, fontsize=8.5, bbox_to_anchor=(0.55, -0.01))
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, dpi=180)
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
