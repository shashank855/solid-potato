"""Deterministic data-quality checks. Problems are reported, never silently fixed."""

from collections import Counter
from decimal import Decimal

from quant_platform.components.market_data.calendar import TradingCalendar
from quant_platform.components.market_data.domain import Bar, QualityIssue, Severity

MAX_DAILY_MOVE = Decimal("0.10")


def check_bars(bars: list[Bar], calendar: TradingCalendar | None = None) -> list[QualityIssue]:
    """Check every symbol's series independently."""

    if not bars:
        return [QualityIssue("no_rows", Severity.ERROR, "batch contains no bars")]
    by_symbol: dict[str, list[Bar]] = {}
    for bar in bars:
        by_symbol.setdefault(bar.symbol, []).append(bar)
    issues: list[QualityIssue] = []
    for symbol, series in sorted(by_symbol.items()):
        issues += [
            QualityIssue(i.code, i.severity, f"{symbol}: {i.message}", i.session_date)
            for i in _check_series(series, calendar)
        ]
    return issues


def _check_series(bars: list[Bar], calendar: TradingCalendar | None) -> list[QualityIssue]:
    issues: list[QualityIssue] = []

    for day, count in Counter(b.session_date for b in bars).items():
        if count > 1:
            issues.append(
                QualityIssue("duplicate_session", Severity.ERROR, f"{count} rows", day)
            )

    for b in bars:
        prices = (b.open, b.high, b.low, b.close)
        if any(p <= 0 for p in prices):
            issues.append(
                QualityIssue("non_positive_price", Severity.ERROR, str(prices), b.session_date)
            )
        elif b.high < max(b.open, b.close, b.low) or b.low > min(b.open, b.close, b.high):
            issues.append(
                QualityIssue("inconsistent_ohlc", Severity.ERROR, str(prices), b.session_date)
            )
        if b.volume is not None and b.volume < 0:
            issues.append(
                QualityIssue("negative_volume", Severity.ERROR, str(b.volume), b.session_date)
            )

    ordered = sorted({b.session_date: b for b in bars}.values(), key=lambda b: b.session_date)
    for prev, cur in zip(ordered, ordered[1:], strict=False):
        if prev.close > 0 and abs(cur.close / prev.close - 1) > MAX_DAILY_MOVE:
            issues.append(
                QualityIssue(
                    "large_move",
                    Severity.WARNING,
                    f"close {prev.close} -> {cur.close}; check for unadjusted corporate action",
                    cur.session_date,
                )
            )

    if calendar is not None:
        present = {b.session_date for b in ordered}
        first, last = ordered[0].session_date, ordered[-1].session_date
        for day in calendar.sessions(first, last):
            if day not in present:
                issues.append(
                    QualityIssue("missing_session", Severity.WARNING, "no bar for session", day)
                )
        for day in sorted(present):
            if not calendar.is_session(day):
                issues.append(
                    QualityIssue(
                        "unexpected_session",
                        Severity.WARNING,
                        "bar on a weekend/listed holiday",
                        day,
                    )
                )
    return issues
