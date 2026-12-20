"""One-panel, phone-readable calibration card for social posts (4:5 portrait).

python -m kalshi_flb.linkedin --data data/markets.csv --results reports/live/results.json
"""
import argparse
import json

import matplotlib.pyplot as plt
import pandas as pd

from . import stats
from .analysis import prepare
from .config import DEFAULT
from .report import BLUE, ORANGE, TEXT, TEXT2, GRID

REPO = "github.com/Idkwhyididthisbuttobehonestidontknow/kalshi-favorite-longshot-bias"


def plot_card(df: pd.DataFrame, h1: dict, path: str) -> None:
    oos = df[df["oos"]]
    t = stats.calibration_table(oos["mid"], oos["y"])
    start, end = (pd.to_datetime(oos["anchor_time"]).agg(["min", "max"]).dt.strftime("%b %Y"))

    fig = plt.figure(figsize=(6, 7.5))  # 4:5, LinkedIn's tallest feed image
    ax = fig.add_axes((0.14, 0.20, 0.80, 0.58))

    fig.text(0.06, 0.955, "Kalshi's prices are already honest", fontsize=19,
             fontweight="bold", color=TEXT, va="top")
    fig.text(0.06, 0.895,
             f"{len(oos):,} resolved contracts, priced 24 hours before close.\n"
             "A contract trading at 70¢ wins about 70% of the time.",
             fontsize=11.5, color=TEXT2, va="top", linespacing=1.4)

    ax.axvspan(0.8, 1.0, color=ORANGE, alpha=0.08, lw=0)
    ax.plot([0, 1], [0, 1], color=TEXT2, lw=1.2, ls="--", zorder=1)
    ax.errorbar(t["mean_p"], t["freq"], yerr=[t["freq"] - t["lo"], t["hi"] - t["freq"]],
                fmt="o", color=BLUE, ms=8, mec="white", mew=1.5, elinewidth=2, zorder=3)

    ax.text(0.56, 0.49, "Perfect calibration", color=TEXT2, fontsize=10, rotation=45,
            rotation_mode="anchor", transform_rotates_text=True, ha="left", va="top")
    ax.text(0.9, 0.03, "Favorites\n≥ 80¢", color=ORANGE, fontsize=10, fontweight="bold",
            ha="center", va="bottom", linespacing=1.2)
    ax.text(0.03, 0.97,
            f"Favorites were off by only {abs(h1['mispricing_at_mid_pp']):.1f} pp.\n"
            f"Buying them still lost {abs(h1['mean_net_return']):.1%} per $1\n"
            "once you pay the spread and fees.",
            fontsize=10.5, color=TEXT, ha="left", va="top", linespacing=1.4)

    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xticks([0, .2, .4, .6, .8, 1], ["0¢", "20¢", "40¢", "60¢", "80¢", "$1"])
    ax.set_yticks([0, .2, .4, .6, .8, 1], ["0%", "20%", "40%", "60%", "80%", "100%"])
    ax.tick_params(labelsize=10.5)
    ax.set_xlabel("Market price of YES, 24 hours before close", fontsize=11)
    ax.set_ylabel("Share that resolved YES", fontsize=11)
    ax.set_aspect("equal", adjustable="box")
    for s in ax.spines.values():
        s.set_color(GRID)

    fig.text(0.06, 0.035,
             f"Out-of-sample: {start}–{end}. Dots: price buckets, bars: 95% CI.\n{REPO}",
             fontsize=8.5, color=TEXT2, va="bottom", linespacing=1.5)
    fig.savefig(path, dpi=240, facecolor="white")
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/markets.csv")
    ap.add_argument("--results", default="reports/live/results.json")
    ap.add_argument("--out", default="reports/live/linkedin_calibration.png")
    a = ap.parse_args(argv)
    df, _ = prepare(pd.read_csv(a.data), DEFAULT)
    plot_card(df, json.load(open(a.results))["h1_oos"], a.out)
    print(a.out)


if __name__ == "__main__":
    main()
