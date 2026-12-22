"""Command line entry point: `uv run hamburg-rail <command>`."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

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
    question = sub.add_parser("ask", help="ask a question in plain English (needs an LLM)")
    question.add_argument("question")
    evaluation = sub.add_parser("evaluate", help="run the 25-question LLM evaluation")
    evaluation.add_argument("--limit", type=int, help="only the first N questions")
    evaluation.add_argument(
        "--questions", type=Path, help="question file (default eval/questions.json)"
    )
    evaluation.add_argument(
        "--tag", help="save only raw results as eval/results/<model>-<tag>.json, skip attacks"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()

    # Imports are local so `ingest` does not need the other modules and vice versa.
    if args.command == "ingest":
        from hamburg_rail.ingest import run_ingest

        run_ingest(settings, force=args.force)
        return 0

    if args.command in ("ask", "evaluate"):
        return _llm_command(args, settings)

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


def _llm_command(args: argparse.Namespace, settings) -> int:
    from hamburg_rail import ask, evaluate

    config = ask.config_from_env()
    if config is None:
        logging.error("Set LLM_BASE_URL and LLM_MODEL first (see .env.example).")
        return 1
    if args.command == "evaluate":
        rows = evaluate.run_evaluation(
            config, settings.aggregates_dir, args.limit, args.questions or evaluate.QUESTIONS
        )
        if args.tag:
            evaluate.save_tagged(rows, config, args.tag)
        else:
            attacks = evaluate.run_attacks(config, settings.aggregates_dir)
            evaluate.save(rows, config, attacks)
        correct = sum(r.status == "correct" for r in rows)
        logging.info("accuracy: %d of %d", correct, len(rows))
        return 0
    con = ask.default_connection(settings.aggregates_dir)
    result = ask.ask(config, con, args.question)
    print(f"SQL:\n{result.sql}\n")
    if result.error:
        print(f"Not run: {result.error}")
        return 1
    print(result.result.data.to_string(index=False))
    print(f"\n{result.answer}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
