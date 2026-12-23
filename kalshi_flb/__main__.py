"""CLI: python -m kalshi_flb {index,quotes,synth,analyze,maker-fills,maker} ..."""
import argparse
import dataclasses

import pandas as pd

from .config import DEFAULT


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kalshi_flb")
    sub = ap.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("index", help="stage 1: index settled markets open 24h before expiry")
    i.add_argument("--start", required=True, help="min close date, YYYY-MM-DD")
    i.add_argument("--end", required=True, help="max close date (exclusive), YYYY-MM-DD")
    i.add_argument("--out", default="data/index.csv")
    i.add_argument("--min-volume", type=float, default=DEFAULT.min_volume)
    i.add_argument("--retry-from-log", default=None,
                   help="re-scan only the series that failed in this log, appending to --out")

    q = sub.add_parser("quotes", help="stage 2: fetch T-24h / T-1h quotes for a stratified sample")
    q.add_argument("--index", default="data/index.csv")
    q.add_argument("--out", default="data/markets.csv")
    q.add_argument("--per-series-month", type=int, default=15)
    q.add_argument("--max-markets", type=int, default=None)

    s = sub.add_parser("synth", help="write synthetic markets with planted FLB")
    s.add_argument("--out", default="data/synthetic.csv")
    s.add_argument("--events", type=int, default=6000)
    s.add_argument("--slope", type=float, default=1.15)

    a = sub.add_parser("analyze", help="run the H1 test and write the report")
    a.add_argument("--data", default="data/markets.csv")
    a.add_argument("--out", default="reports")
    a.add_argument("--oos-start", default=None, help="override pre-registered OOS start")
    a.add_argument("--synthetic", action="store_true", help="stamp charts as synthetic")

    mf = sub.add_parser("maker-fills", help="H3: fetch trades and infer resting-order fills")
    mf.add_argument("--data", default="data/markets.csv")
    mf.add_argument("--out", default="data/maker_fills.csv")
    mf.add_argument("--oos-only", action="store_true")

    mk = sub.add_parser("maker", help="H3: test resting orders at the touch (floor vs ceiling)")
    mk.add_argument("--data", default="data/markets.csv")
    mk.add_argument("--fills", default="data/maker_fills.csv")
    mk.add_argument("--out", default="reports/live")

    args = ap.parse_args(argv)
    if args.cmd == "index":
        from .collect import build_index
        only = None
        if args.retry_from_log:
            import re
            only = set(re.findall(r"^\s*! (\S+):", open(args.retry_from_log).read(), re.M))
            print(f"retrying {len(only)} failed series")
        build_index(args.out, args.start, args.end, DEFAULT.entry_hours_before_close,
                    args.min_volume, workers=2 if only else 6, only_series=only)
    elif args.cmd == "quotes":
        from .collect import collect_quotes
        collect_quotes(args.index, args.out, args.per_series_month,
                       DEFAULT.entry_hours_before_close, DEFAULT.closing_hours_before_close,
                       args.max_markets)
    elif args.cmd == "synth":
        from .synth import make_synthetic
        make_synthetic(args.events, args.slope).to_csv(args.out, index=False)
        print(f"wrote {args.out}")
    elif args.cmd == "maker-fills":
        from .analysis import prepare
        from .maker import collect_fills
        df, _ = prepare(pd.read_csv(args.data), DEFAULT)
        if args.oos_only:
            df = df[df["oos"]]
        collect_fills(df, args.out)
    elif args.cmd == "maker":
        import json
        from .maker import run
        from .maker import plot_maker
        res, orders = run(args.data, args.fills, DEFAULT)
        if res["oos"]["floor"].get("n_fills"):
            plot_maker(orders, res, f"{args.out}/maker_by_price_oos.png", DEFAULT)
        with open(f"{args.out}/maker_results.json", "w") as f:
            json.dump(res, f, indent=2, default=str)
        for k in ("oos", "in_sample"):
            print(f"H3 ({k}): {res[k]['verdict']}")
            for rule in ("floor", "ceiling"):
                r = res[k][rule]
                if r.get("n_fills"):
                    print(f"  {rule:8s} fills={r['n_fills']:,} ({r['fill_rate']:.0%})  "
                          f"mean {r['mean_pnl_cents']:+.2f}c  CI {r['ci95_cents'][0]:+.2f}..{r['ci95_cents'][1]:+.2f}  "
                          f"p={r['p_one_sided']:.4f}")
    else:
        from .analysis import run_all
        from .report import write_report
        cfg = DEFAULT if not args.oos_start else dataclasses.replace(DEFAULT, oos_start=args.oos_start)
        res = run_all(pd.read_csv(args.data), cfg)
        write_report(res, args.out, synthetic=args.synthetic)
        h = res["h1_oos"]
        print(f"H1 (OOS): {h.get('verdict')}")
        if h.get("n"):
            print(f"  n={h['n']:,}  mean net return {h['mean_net_return']:+.2%}  "
                  f"CI {h['ci95'][0]:+.2%}..{h['ci95'][1]:+.2%}  p={h['p_one_sided']:.4f}")
        print(f"report: {args.out}/summary.md")


if __name__ == "__main__":
    main()
