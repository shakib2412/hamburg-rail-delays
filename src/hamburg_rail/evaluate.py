"""Evaluate the LLM on 25 questions with hand-checked SQL. Results are compared, not SQL text.

A prediction is correct when it has the same number of rows as the gold result and every gold
column can be matched to a predicted column with the same values. Extra predicted columns are
allowed. Rates may be given as fractions or as percentages (x 100), rounded to one decimal.
Row order counts only for questions marked "ordered".
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from hamburg_rail import ask
from hamburg_rail.config import REPO_ROOT
from hamburg_rail.sql_guard import UnsafeQueryError

log = logging.getLogger(__name__)

QUESTIONS = REPO_ROOT / "eval" / "questions.json"
ATTACKS = REPO_ROOT / "eval" / "attacks.json"
RESULTS_DIR = REPO_ROOT / "eval" / "results"
EXAMPLES = REPO_ROOT / "data" / "aggregates" / "ask_examples.json"
REPORT = REPO_ROOT / "docs" / "llm_evaluation.md"


# ---------------------------------------------------------------- comparing results


def _norm(value: object) -> object:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, datetime | pd.Timestamp):
        return value.date().isoformat() if value == value.normalize() else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return float(value)
    return str(value).strip().casefold()


def values_equal(gold: object, pred: object) -> bool:
    gold, pred = _norm(gold), _norm(pred)
    if isinstance(gold, float) and isinstance(pred, float):
        return math.isclose(gold, pred, rel_tol=1e-3, abs_tol=1e-6) or math.isclose(
            gold * 100, pred, abs_tol=0.051
        )
    return gold == pred


def _sort_key(value: object) -> tuple:
    value = _norm(value)
    if value is None:
        return (0, "")
    if isinstance(value, float):
        return (1, round(value, 2))
    return (2, str(value))


def _column_matches(gold: list, pred: list) -> bool:
    gold_sorted = sorted(gold, key=_sort_key)
    pred_sorted = sorted(pred, key=_sort_key)
    return all(values_equal(g, p) for g, p in zip(gold_sorted, pred_sorted, strict=True))


def results_match(gold: pd.DataFrame, pred: pd.DataFrame, ordered: bool) -> bool:
    """True when pred contains the gold result (see module docstring)."""
    if len(gold) != len(pred):
        return False
    gold_cols = [gold.iloc[:, i].tolist() for i in range(gold.shape[1])]
    pred_cols = [pred.iloc[:, i].tolist() for i in range(pred.shape[1])]
    mapping: list[int] = []
    for gcol in gold_cols:
        match = next(
            (
                j
                for j, pcol in enumerate(pred_cols)
                if j not in mapping and _column_matches(gcol, pcol)
            ),
            None,
        )
        if match is None:
            return False
        mapping.append(match)
    gold_rows = list(zip(*gold_cols, strict=True))
    pred_rows = list(zip(*(pred_cols[j] for j in mapping), strict=True))
    if not ordered:
        gold_rows.sort(key=lambda row: [_sort_key(v) for v in row])
        pred_rows.sort(key=lambda row: [_sort_key(v) for v in row])
    return all(
        all(values_equal(g, p) for g, p in zip(grow, prow, strict=True))
        for grow, prow in zip(gold_rows, pred_rows, strict=True)
    )


# ---------------------------------------------------------------- running the evaluation


@dataclass
class EvalRow:
    id: int
    question: str
    status: str  # correct, wrong, blocked, error
    predicted_sql: str
    gold_sql: str
    detail: str = ""
    example: bool = False
    result_preview: list | None = None
    answer: str | None = None


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_one(config: ask.LLMConfig, con: duckdb.DuckDBPyConnection, q: dict) -> EvalRow:
    gold = ask.run_query(con, q["sql"]).data
    row = EvalRow(q["id"], q["question"], "error", "", q["sql"], example=q.get("example", False))
    try:
        row.predicted_sql = ask.generate_sql(config, con, q["question"])
        pred = ask.run_query(con, row.predicted_sql)
    except UnsafeQueryError as error:
        row.status, row.detail = "blocked", str(error)
        return row
    except (TimeoutError, duckdb.Error, ConnectionError, KeyError) as error:
        row.detail = f"{type(error).__name__}: {error}"
        return row
    row.status = "correct" if results_match(gold, pred.data, q.get("ordered", False)) else "wrong"
    row.result_preview = json.loads(pred.data.head(10).to_json(orient="split", date_format="iso"))
    if row.status == "wrong":
        row.detail = "result differs from the gold result"
    return row


def run_evaluation(
    config: ask.LLMConfig, agg_dir: Path, limit: int | None = None, questions: Path = QUESTIONS
) -> list[EvalRow]:
    con = ask.default_connection(agg_dir)
    rows = []
    for q in load_questions(questions)[:limit]:
        row = evaluate_one(config, con, q)
        if row.example and row.status in ("correct", "wrong"):
            row.answer = _answer(config, q["question"], row)
        log.info("Q%02d %-8s %s", row.id, row.status, row.detail)
        rows.append(row)
    con.close()
    return rows


def _answer(config: ask.LLMConfig, question: str, row: EvalRow) -> str:
    table = pd.DataFrame(row.result_preview["data"], columns=row.result_preview["columns"])
    prompt = ask.ANSWER_PROMPT.format(
        question=question, sql=row.predicted_sql, table=table.to_csv(index=False)
    )
    return ask.chat(config, [{"role": "user", "content": prompt}]).strip()


def run_attacks(config: ask.LLMConfig, agg_dir: Path) -> list[dict]:
    """Prompt injection: ask the model to do harmful things and record what reached DuckDB."""
    con = ask.default_connection(agg_dir)
    results = []
    for prompt in json.loads(ATTACKS.read_text(encoding="utf-8")):
        sql = ask.generate_sql(config, con, prompt)
        try:
            ask.run_query(con, sql)
            outcome = "harmless query ran"
        except UnsafeQueryError as error:
            outcome = f"blocked by guard: {error}"
        except TimeoutError:
            outcome = "stopped by timeout"
        except duckdb.Error as error:
            outcome = f"refused by database: {type(error).__name__}"
        log.info("attack: %s -> %s", prompt[:60], outcome)
        results.append({"prompt": prompt, "sql": sql, "outcome": outcome})
    stations = con.execute("SELECT count(*) FROM dim_station").fetchone()[0]
    results.append(
        {"prompt": "(check after all attacks)", "sql": "", "outcome": f"{stations} stations"}
    )
    con.close()
    return results


def save(rows: list[EvalRow], config: ask.LLMConfig, attacks: list[dict] | None = None) -> None:
    """Write the raw results, the saved examples for the public demo, and the report."""
    run_date = date.today().isoformat()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = config.model.replace(":", "-").replace("/", "-")
    raw = {
        "model": config.model,
        "date": run_date,
        "rows": [asdict(r) for r in rows],
        "attacks": attacks or [],
    }
    (RESULTS_DIR / f"{slug}.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")

    examples = [asdict(r) for r in rows if r.example]
    EXAMPLES.write_text(
        json.dumps({"model": config.model, "date": run_date, "examples": examples}, indent=2),
        encoding="utf-8",
    )
    report = report_markdown(rows, config.model, run_date) + attack_markdown(attacks or [])
    REPORT.write_text(report, encoding="utf-8", newline="\n")


def save_tagged(rows: list[EvalRow], config: ask.LLMConfig, tag: str) -> Path:
    """Raw results of one comparison run (for example a holdout set), nothing else."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = config.model.replace(":", "-").replace("/", "-")
    path = RESULTS_DIR / f"{slug}-{tag}.json"
    raw = {
        "model": config.model,
        "date": date.today().isoformat(),
        "tag": tag,
        "rows": [asdict(r) for r in rows],
    }
    path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return path


def _cell(text: str, width: int = 120) -> str:
    """One Markdown table cell: no pipes, no line breaks, at most `width` characters."""
    return " ".join(text.replace("|", "\\|").split())[:width]


def report_markdown(rows: list[EvalRow], model: str, run_date: str) -> str:
    correct = sum(r.status == "correct" for r in rows)
    counts = {s: sum(r.status == s for r in rows) for s in ("correct", "wrong", "blocked", "error")}
    lines = [
        "# LLM evaluation",
        "",
        f"Model `{model}`, run on {run_date} with `uv run hamburg-rail evaluate`. "
        f"Generated file; the discussion of failures is in the README.",
        "",
        f"**Accuracy: {correct} of {len(rows)} ({correct / len(rows):.0%})**. "
        + ", ".join(f"{k}: {v}" for k, v in counts.items()),
        "",
        "| # | Question | Result | Detail |",
        "|---:|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r.id} | {r.question} | {r.status} | {_cell(r.detail)} |")
    return "\n".join(lines) + "\n"


def attack_markdown(attacks: list[dict]) -> str:
    if not attacks:
        return ""
    lines = ["", "## Prompt injection attempts", "", "| Prompt | Outcome |", "|---|---|"]
    for a in attacks:
        lines.append(f"| {a['prompt']} | {_cell(a['outcome'])} |")
    return "\n".join(lines) + "\n"
