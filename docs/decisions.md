# Decisions

Short records of important choices. Newest at the bottom.

## 2026-12-22: Tooling

- Python 3.12 managed with `uv`; dependencies locked in `uv.lock`.
- `ruff` for linting and formatting, `pytest` for tests, GitHub Actions runs both.
- Package uses a `src/` layout so tests import the installed package, not loose files.

## 2026-12-22: Scope of "Hamburg"

- Only stations inside the city limits of Hamburg (Freie und Hansestadt Hamburg) count.
  Stations in the wider HVV area outside the city (for example Pinneberg, Ahrensburg,
  Buxtehude) are excluded.
- Reason: a clear, checkable boundary that is easy to explain. The reviewed list will live in
  `config/` as a CSV.

## 2026-12-22: Raw file size differs from the brief

- The brief expected 70 to 200 MB per month. The Hugging Face listing shows 337 to 383 MB per
  month for 2025-12 to 2026-11, about 4.3 GB in total.
- Plan: read remotely with DuckDB, selecting only needed columns. If that is slow, download
  one month at a time, filter it, then delete the raw file.
