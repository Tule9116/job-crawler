"""Command line: python -m crawler {crawl,transform,reparse} ...

    python -m crawler crawl                          # all sources, load to BigQuery if configured
    python -m crawler crawl --sources vietnamworks --max-pages 2 --no-load
    python -m crawler transform                      # dbt build + source freshness
    python -m crawler reparse --source topdev --date 2026-12-05
"""

import argparse
import logging
import sys
from datetime import date

from crawler.config import Settings
from crawler.sources import SOURCES, ACTIVE, RETIRED_SOURCES


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m crawler")
    sub = parser.add_subparsers(dest="command", required=True)

    crawl = sub.add_parser("crawl", help="crawl sources into the lake and raw")
    crawl.add_argument("--sources", default=",".join(ACTIVE), help="comma-separated: " + ",".join(ACTIVE))
    crawl.add_argument("--max-pages", type=int, help="page cap for a test run (also skips the minimum-jobs check)")
    crawl.add_argument("--no-load", action="store_true", help="do not load into BigQuery")

    transform = sub.add_parser("transform", help="dbt build + source freshness")
    transform.add_argument("dbt_args", nargs="*", help="extra args for dbt build, e.g. -- --select mart_daily_counts")

    reparse = sub.add_parser("reparse", help="parse a past day again from bronze")
    reparse.add_argument("--source", required=True, choices=list(SOURCES))
    reparse.add_argument("--date", required=True, type=date.fromisoformat)
    reparse.add_argument("--run-id", help="default: the latest run of that day")
    reparse.add_argument("--no-load", action="store_true")

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "crawl":
        from crawler import crawl as crawl_stage

        names = [n.strip() for n in args.sources.split(",") if n.strip()]
        unknown = set(names) - set(SOURCES)
        if unknown:
            parser.error(f"unknown sources: {', '.join(sorted(unknown))}")
        retired = set(names) & set(RETIRED_SOURCES)
        if retired:
            logging.getLogger(__name__).warning("retired sources (JC-004), expect failures: %s", ", ".join(sorted(retired)))
        load = not args.no_load and bool(settings.project_id)
        return crawl_stage.run(settings, names, load=load, max_pages=args.max_pages)
    if args.command == "transform":
        from crawler import transform as transform_stage

        return transform_stage.run(settings, args.dbt_args)
    if args.command == "reparse":
        from crawler import reparse as reparse_stage

        return reparse_stage.run(settings, args.source, args.date, args.run_id, load=not args.no_load)
    return 2


if __name__ == "__main__":
    sys.exit(main())