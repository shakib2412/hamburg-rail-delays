"""Command line entry point: `uv run hamburg-rail <command>`."""

from __future__ import annotations

import argparse
import logging
import sys

from hamburg_rail.config import load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hamburg-rail", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="download and filter the monthly source files")
    ingest.add_argument("--force", action="store_true", help="re-ingest months already done")
    sub.add_parser("build", help="build the star schema and marts in DuckDB")
    sub.add_parser("quality", help="run data quality checks and save the report")
    sub.add_parser("export", help="export small aggregates for the dashboard and report")
    sub.add_parser("analyze", help="run the analysis queries and save their results")
    sub.add_parser("all", help="build, quality, export and analyze (ingest must be done)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()

    # Imports are local so `ingest` does not need the other modules and vice versa.
    if args.command == "ingest":
        from hamburg_rail.ingest import run_ingest

        run_ingest(settings, force=args.force)
        return 0

    from hamburg_rail import analysis, build, export, quality

    steps = {
        "build": [build.run_build],
        "quality": [quality.run_quality],
        "export": [export.run_export],
        "analyze": [analysis.run_analysis],
        "all": [build.run_build, quality.run_quality, export.run_export, analysis.run_analysis],
    }[args.command]
    for step in steps:
        try:
            step(settings)
        except quality.QualityError as error:
            logging.error("%s", error)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
