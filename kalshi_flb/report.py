"""Charts (static PNG) and a markdown summary."""
from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from . import stats

# Reference palette (light mode): series slots 1-2, text inks, recessive grid.
BLUE, ORANGE = "#257de0", "#f47230"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlecolor": TEXT, "axes.titlesize": 11, "axes.titleweight": "bold",
    "legend.frameon": False, "figure.dpi": 100,
})


def _finish(fig, path, synthetic: bool):
    fig.tight_layout(rect=(0, 0.035 if synthetic else 0, 1, 1))
    _stamp(fig, synthetic)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def _stamp(fig, synthetic: bool):
    if synthetic:
        fig.text(0.99, 0.01, "SYNTHETIC DATA — pipeline demo, not a result",
                 ha="right", va="bottom", color=ORANGE, fontsize=9, fontweight="bold")


def plot_calibration(df, path, synthetic=False):
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(7, 7.5), height_ratios=[3, 1.6], sharex=True)
    ax.plot([0, 1], [0, 1], color=TEXT2, lw=1, ls="--", label="Perfect calibration")
    for oos, color, name in [(False, BLUE, "In-sample"), (True, ORANGE, "Out-of-sample")]:
        s = df[df["oos"] == oos]
        if s.empty:
            continue
        t = stats.calibration_table(s["mid"], s["y"])
        ax.errorbar(t["mean_p"], t["freq"], yerr=[t["freq"] - t["lo"], t["hi"] - t["freq"]],
                    fmt="o-", color=color, lw=2, ms=6, capsize=0, label=f"{name} (n={len(s):,})",
                    mec="white", mew=1.5)
        ax2.errorbar(t["mean_p"], t["gap"] * 100,
                     yerr=[(t["freq"] - t["lo"]) * 100, (t["hi"] - t["freq"]) * 100],
                     fmt="o-", color=color, lw=2, ms=6, mec="white", mew=1.5)
    ax.set_ylabel("Share that resolved YES")
    ax.set_title("Kalshi calibration at T−24h: market mid vs realized frequency")
    ax.legend(loc="upper left")
    ax2.axhline(0, color=TEXT2, lw=1)
    ax2.set_ylabel("Realized − price (pp)")
    ax2.set_xlabel("Market mid-price of YES at T−24h")
    ax2.text(0.01, 0.95, "Above 0 = underpriced", transform=ax2.transAxes, va="top",
             color=TEXT2, fontsize=9)
    _finish(fig, path, synthetic)


def plot_return_by_price(rbp, path, title, synthetic=False):
    if rbp is None or len(rbp) == 0:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), width_ratios=[1.2, 1])
    for ax, zoom in zip(axes, (False, True)):
        r = rbp[rbp["lo_edge"] >= 0.5] if zoom else rbp
        x = r["mean_cost"]
        ax.axhline(0, color=TEXT2, lw=1)
        ax.plot(x, r["gross"] * 100, "o", mfc="none", mec=TEXT2, ms=7, mew=1.5,
                label="Gross (before fees)")
        ax.errorbar(x, r["net"] * 100, yerr=[(r["net"] - r["net_lo"]) * 100,
                                             (r["net_hi"] - r["net"]) * 100],
                    fmt="o-", color=BLUE, lw=2, ms=7, mec="white", mew=1.5,
                    label="Net of taker fee, 95% CI")
        ax.set_xlabel("Price paid for the contract (taker)")
        ax.set_title("Zoom: contracts priced ≥ $0.50" if zoom else title)
    axes[0].set_ylabel("Return per $1 risked (%)")
    axes[0].legend(loc="lower right")
    _finish(fig, path, synthetic)


def plot_equity(kelly, path, synthetic=False):
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for key, color, name in [("kelly", BLUE, "Quarter Kelly on recalibrated p"),
                             ("flat_favorites", ORANGE, "Flat stake, favorites ≥ threshold")]:
        r = kelly.get(key)
        if r:
            ax.plot(r["equity"].index, r["equity"].values, color=color, lw=2,
                    label=f"{name} (Sharpe {r['sharpe_ann']:.2f}, maxDD {r['max_drawdown']:.0%})")
    ax.axhline(1, color=TEXT2, lw=1)
    ax.set_ylabel("Bankroll (start = 1)")
    ax.set_title("Out-of-sample bankroll, net of fees")
    ax.legend(loc="upper left")
    fig.autofmt_xdate()
    _finish(fig, path, synthetic)


def _fmt_h1(h):
    if not h or h.get("n", 0) == 0:
        return "_no trades_"
    clv = "n/a" if h["mean_clv"] is None else f"{h['mean_clv']*100:+.2f}¢ ({h['clv_positive_share']:.0%} of trades beat the close)"
    return "\n".join([
        f"| Contracts (events) | {h['n']:,} ({h['events']:,}) |",
        f"| Mean price paid / fee | {h['mean_cost']:.3f} / {h['mean_fee']*100:.2f}¢ |",
        f"| Hit rate | {h['hit_rate']:.2%} |",
        f"| Mispricing at mid (hit rate − mid) | {h['mispricing_at_mid_pp']:+.2f} pp |",
        f"| Half-spread paid by crossing | {h['half_spread_paid_pp']:.2f} pp |",
        f"| Mean return per $, gross | {h['mean_gross_return']:+.2%} |",
        f"| **Mean return per $, net** | **{h['mean_net_return']:+.2%}** |",
        f"| 95% CI (cluster bootstrap) | [{h['ci95'][0]:+.2%}, {h['ci95'][1]:+.2%}] |",
        f"| One-sided p (H0: mean ≤ 0) | {h['p_one_sided']:.4f} |",
        f"| Mean CLV vs T−1h mid | {clv} |",
    ])


def write_report(res: dict, out_dir: str, synthetic: bool = False) -> str:
    os.makedirs(out_dir, exist_ok=True)
    cfg = res["config"]
    plot_calibration(res["df"], os.path.join(out_dir, "calibration.png"), synthetic)
    plot_return_by_price(res["ret_by_price_oos"], os.path.join(out_dir, "return_by_price_oos.png"),
                         "Out-of-sample: net return by price", synthetic)
    plot_return_by_price(res["ret_by_price_is"], os.path.join(out_dir, "return_by_price_is.png"),
                         "In-sample: net return by price", synthetic)
    if res["kelly"]:
        plot_equity(res["kelly"], os.path.join(out_dir, "equity_oos.png"), synthetic)

    cal = res["calibration"]
    rc = cal.get("recalibration")
    lines = []
    if synthetic:
        lines += ["> **SYNTHETIC DATA.** Generated to exercise the pipeline; these numbers are not a finding.", ""]
    lines += [
        "# Favorite-longshot bias on Kalshi: H1 test",
        "",
        "**H1.** On Kalshi binary contracts closing on or after "
        f"{cfg['oos_start']}, buying the side priced ≥ ${cfg['favorite_threshold']:.2f} "
        f"{cfg['entry_hours_before_close']:.0f}h before close gives a mean net-of-fee return per "
        f"dollar risked above zero at p < {cfg['alpha']} (one-sided cluster bootstrap by event, "
        f"n ≥ {cfg['min_oos_contracts']:,}).",
        "",
        f"## Verdict (out-of-sample): {res['h1_oos'].get('verdict')}",
        "",
        "| Out-of-sample | |", "|---|---|", _fmt_h1(res["h1_oos"]), "",
        "| In-sample (for reference only) | |", "|---|---|", _fmt_h1(res["h1_is"]), "",
        "## Calibration",
        "",
        "![calibration](calibration.png)",
        "",
    ]
    for k in ("in_sample", "out_of_sample"):
        d = cal.get(k)
        if d:
            lines.append(f"- {k.replace('_', '-')}: Brier {d['brier']:.4f} = reliability "
                         f"{d['reliability']:.4f} − resolution {d['resolution']:.4f} + "
                         f"uncertainty {d['uncertainty']:.4f}")
    if rc:
        lines += [
            f"- Logistic recalibration fit in-sample: logit(p*) = {rc['a']:+.3f} + "
            f"{rc['b']:.3f}·logit(price). A slope above 1 means prices are squeezed toward 50%, "
            "the favorite-longshot pattern.",
            f"- Out-of-sample Brier: market {rc['oos_brier_market']:.4f} → recalibrated "
            f"{rc['oos_brier_recal']:.4f}; log loss {rc['oos_logloss_market']:.4f} → "
            f"{rc['oos_logloss_recal']:.4f}.",
        ]
    lines += ["", "## Return by contract price", "",
              "![oos](return_by_price_oos.png)", "", "![is](return_by_price_is.png)", ""]
    if res["kelly"]:
        lines += ["## Sizing (out-of-sample)", "", "![equity](equity_oos.png)", "",
                  "| Strategy | Bets | Final bankroll | Ann. Sharpe | Rule versions tried | Max drawdown |",
                  "|---|---|---|---|---|---|"]
        names = {"kelly": f"{cfg['kelly_fraction']:.2f}× Kelly on recalibrated p",
                 "flat_favorites": "Flat stake, favorites"}
        for key, name in names.items():
            r = res["kelly"].get(key)
            if r:
                lines.append(f"| {name} | {r['bets']:,} | {r['final']:.3f} | "
                             f"{r['sharpe_ann']:.2f} | 1 | {r['max_drawdown']:.1%} |")
        lines += ["", "Rule versions tried: every version of the rule run on out-of-sample data, "
                  "from [docs/trial_ledger.md](../../docs/trial_ledger.md).", ""]
    bc = res.get("by_category_oos")
    if bc is not None and len(bc) and bc.index.astype(str).str.len().max() > 0:
        lines += ["## Favorite trades by category (out-of-sample)", "",
                  "| Category | n | Mean net return | Hit rate | Mean price |", "|---|---|---|---|---|"]
        for s_, r in bc.iterrows():
            lines.append(f"| {s_ or '—'} | {int(r['n'])} | {r['mean_net']:+.2%} | {r['hit']:.1%} | {r['mean_cost']:.3f} |")
        lines.append("")
    bs = res["by_series_oos"]
    if len(bs):
        lines += ["## Favorite trades by series (out-of-sample, largest first)", "",
                  "| Series | n | Mean net return | Hit rate | Mean price |", "|---|---|---|---|---|"]
        for s, r in bs.iterrows():
            lines.append(f"| {s} | {int(r['n'])} | {r['mean_net']:+.2%} | {r['hit']:.1%} | {r['mean_cost']:.3f} |")
        lines.append("")
    f = res["filters"]
    lines += ["## Data and filters", "",
              f"Rows collected {f['raw']:,} ({f.get('unique', f['raw']):,} unique) → volume ≥ {cfg['min_volume']} {f['after_volume']:,} → "
              f"two-sided quote, spread ≤ {cfg['max_spread']*100:.0f}¢, quote ≤ "
              f"{cfg['max_staleness_hours']:.0f}h old {f['after_quote_filters']:,} "
              f"(in-sample {f['in_sample']:,}, out-of-sample {f['out_of_sample']:,}).",
              "",
              f"{f.get('no_yes_bid', 0):,} markets had no YES bid at entry. Those are near-certain "
              "NOs whose NO side would cost $1, so they can't produce a favorite trade and have no "
              "mid-price for calibration.",
              "",
              f"Fees: Kalshi taker schedule, {cfg['taker_fee_rate']} × series fee multiplier × C × P × (1−P), "
              f"rounded up per {cfg['contracts_per_order']}-contract order.", ""]
    md = "\n".join(lines)
    with open(os.path.join(out_dir, "summary.md"), "w") as fh:
        fh.write(md)
    with open(os.path.join(out_dir, "results.json"), "w") as fh:
        json.dump({"config": cfg, "filters": f, "h1_oos": res["h1_oos"], "h1_is": res["h1_is"],
                   "calibration": cal}, fh, indent=2, default=float)
    return md
