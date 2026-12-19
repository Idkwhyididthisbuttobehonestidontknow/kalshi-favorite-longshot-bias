"""CLI: python -m kalshi_flb {collect,synth,analyze} ..."""
import argparse
import dataclasses

import pandas as pd

from .config import DEFAULT


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kalshi_flb")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="download settled markets + T-24h/T-1h quotes")
    c.add_argument("--start", required=True, help="min close date, YYYY-MM-DD")
    c.add_argument("--end", required=True, help="max close date, YYYY-MM-DD")
    c.add_argument("--out", default="data/markets.csv")
    c.add_argument("--series", default=None, help="limit to one series ticker")
    c.add_argument("--max-markets", type=int, default=None)
    c.add_argument("--min-volume", type=int, default=DEFAULT.min_volume)

    s = sub.add_parser("synth", help="write synthetic markets with planted FLB")
    s.add_argument("--out", default="data/synthetic.csv")
    s.add_argument("--events", type=int, default=6000)
    s.add_argument("--slope", type=float, default=1.15)

    a = sub.add_parser("analyze", help="run the H1 test and write the report")
    a.add_argument("--data", default="data/markets.csv")
    a.add_argument("--out", default="reports")
    a.add_argument("--oos-start", default=None, help="override pre-registered OOS start")
    a.add_argument("--synthetic", action="store_true", help="stamp charts as synthetic")

    args = ap.parse_args(argv)
    if args.cmd == "collect":
        from .collect import collect
        collect(args.out, args.start, args.end, DEFAULT.entry_hours_before_close,
                DEFAULT.closing_hours_before_close, args.min_volume, args.series,
                args.max_markets)
    elif args.cmd == "synth":
        from .synth import make_synthetic
        make_synthetic(args.events, args.slope).to_csv(args.out, index=False)
        print(f"wrote {args.out}")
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
