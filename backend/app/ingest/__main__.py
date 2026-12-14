"""Import market data.

    python -m app.ingest demo
    python -m app.ingest assets [--symbols AAPL,MSFT]
    python -m app.ingest bars --symbols AAPL,MSFT --timeframe 1d --start 2024-01-01 --end 2024-12-31
    python -m app.ingest news --symbols AAPL,MSFT --start 2024-01-01 --end 2024-12-31
    python -m app.ingest actions --symbols AAPL,MSFT --start 2024-01-01 --end 2024-12-31

Omitting --symbols for bars, news and actions means every active asset already in the database.
"""

import argparse
import sys
from datetime import date, datetime, time, timezone

from app.db import connect
from app.ingest.alpaca import TIMEFRAMES, AlpacaClient, AlpacaError
from app.ingest.demo import seed_demo
from app.ingest.store import (Counts, ingest_run, store_assets, store_bars, store_corporate_actions,
                              store_news)


def _day(value: str) -> date:
    return date.fromisoformat(value)


def _symbols(value: str | None) -> list[str] | None:
    return sorted({s.strip().upper() for s in value.split(",") if s.strip()}) if value else None


def _range(args) -> tuple[datetime, datetime]:
    start = datetime.combine(args.start, time(0), timezone.utc)
    end = datetime.combine(args.end, time(23, 59, 59), timezone.utc)
    if end <= start:
        raise SystemExit("--end must be after --start")
    return start, end


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.ingest", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="kind", required=True)
    sub.add_parser("demo", help="fictional demo market, no API keys needed")
    assets = sub.add_parser("assets", help="US equity list from Alpaca")
    assets.add_argument("--symbols", type=_symbols, help="only these symbols (comma separated)")
    for name in ("bars", "news", "actions"):
        p = sub.add_parser(name)
        p.add_argument("--symbols", type=_symbols)
        p.add_argument("--start", type=_day, required=True)
        p.add_argument("--end", type=_day, required=True)
        if name == "bars":
            p.add_argument("--timeframe", choices=sorted(TIMEFRAMES), default="1d")
    return parser.parse_args(argv)


def run(args: argparse.Namespace, client_factory=None) -> Counts:
    with connect() as conn:
        if args.kind == "demo":
            with ingest_run(conn, "demo", "demo", {}) as counts:
                seed_demo(conn, counts)
            return counts

        client = (client_factory or AlpacaClient)()
        try:
            kind = "corporate_actions" if args.kind == "actions" else args.kind
            params = {k: v for k, v in vars(args).items() if k != "kind" and v is not None}
            with ingest_run(conn, "alpaca", kind, params) as counts:
                if args.kind == "assets":
                    rows = client.assets()
                    if args.symbols:
                        rows = [r for r in rows if r.symbol in set(args.symbols)]
                    store_assets(conn, rows, counts)
                    return counts
                symbols = args.symbols or [r["symbol"] for r in conn.execute(
                    "SELECT symbol FROM asset WHERE is_active ORDER BY symbol").fetchall()]
                start, end = _range(args)
                if args.kind == "bars":
                    store_bars(conn, client.bars(symbols, args.timeframe, start, end), counts)
                elif args.kind == "news":
                    store_news(conn, client.news(symbols, start, end), counts)
                else:
                    store_corporate_actions(conn, client.corporate_actions(symbols, args.start, args.end), counts)
            return counts
        finally:
            client.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        counts = run(args)
    except AlpacaError as exc:
        print(f"import failed: {exc}", file=sys.stderr)
        return 1
    reasons = ", ".join(f"{k}={v}" for k, v in sorted(counts.reasons.items()))
    print(f"{args.kind}: inserted {counts.inserted}, skipped {counts.skipped}" + (f" ({reasons})" if reasons else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
