"""Load settings from config/settings.toml and resolve paths."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = REPO_ROOT / "config" / "settings.toml"


@dataclass(frozen=True)
class Settings:
    first_month: str
    last_month: str
    url_template: str
    remote_retries: int
    retry_wait_seconds: int
    raw_dir: Path
    interim_dir: Path
    warehouse: Path
    aggregates_dir: Path
    stations_csv: Path
    train_types_csv: Path
    holidays_csv: Path
    source_missing_hours_csv: Path
    on_time_threshold_min: int
    min_stops_for_ranking: int
    extreme_delay_min: int
    negative_delay_min: int
    missing_hour_share: float
    missing_hour_min_median_stops: int

    @property
    def months(self) -> list[str]:
        return month_range(self.first_month, self.last_month)

    @property
    def period_start(self) -> date:
        return date.fromisoformat(f"{self.first_month}-01")

    @property
    def period_end(self) -> date:
        """First day after the period (exclusive end)."""
        year, month = (int(p) for p in self.last_month.split("-"))
        return date(year + month // 12, month % 12 + 1, 1)

    def source_url(self, month: str) -> str:
        return self.url_template.format(month=month)


def month_range(first: str, last: str) -> list[str]:
    """Return all months from first to last inclusive, as YYYY-MM strings."""
    year, month = (int(p) for p in first.split("-"))
    end_year, end_month = (int(p) for p in last.split("-"))
    if (year, month) > (end_year, end_month):
        raise ValueError(f"first_month {first} is after last_month {last}")
    months = []
    while (year, month) <= (end_year, end_month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def load_settings(path: Path = SETTINGS_FILE) -> Settings:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    paths = {key: REPO_ROOT / value for key, value in raw["paths"].items()}
    return Settings(
        first_month=raw["period"]["first_month"],
        last_month=raw["period"]["last_month"],
        **raw["source"],
        **paths,
        **raw["metrics"],
        **raw["quality"],
    )
