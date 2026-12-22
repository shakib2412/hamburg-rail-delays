import pytest

from hamburg_rail.config import load_settings, month_range


def test_month_range_crosses_year_end() -> None:
    assert month_range("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_month_range_rejects_reversed_period() -> None:
    with pytest.raises(ValueError):
        month_range("2026-02", "2026-01")


def test_configured_period_is_twelve_months() -> None:
    settings = load_settings()
    assert len(settings.months) == 12
    assert settings.period_start.isoformat() == "2025-12-01"
    assert settings.period_end.isoformat() == "2026-12-01"
