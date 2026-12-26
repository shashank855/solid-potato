"""NSE session calendar.

Holidays and special sessions are supplied by the owner; none are assumed here.
One ISO date per line is a holiday; a ``+`` prefix marks a special session on a
weekend or listed holiday (e.g. ``+2026-11-08``). Unlisted closures and special
sessions are reported as missing/unexpected for review.
"""

from collections.abc import Iterable, Iterator
from datetime import date, timedelta
from pathlib import Path


class TradingCalendar:
    def __init__(
        self, holidays: Iterable[date] = (), special_sessions: Iterable[date] = ()
    ) -> None:
        self._holidays = frozenset(holidays)
        self._special = frozenset(special_sessions)

    @classmethod
    def from_file(cls, path: Path) -> "TradingCalendar":
        lines = [s.strip() for s in path.read_text(encoding="utf-8").splitlines()]
        lines = [s for s in lines if s and s[0] != "#"]
        return cls(
            (date.fromisoformat(s) for s in lines if s[0] != "+"),
            (date.fromisoformat(s[1:]) for s in lines if s[0] == "+"),
        )

    def is_session(self, day: date) -> bool:
        return day in self._special or (day.weekday() < 5 and day not in self._holidays)

    def sessions(self, start: date, end: date) -> Iterator[date]:
        day = start
        while day <= end:
            if self.is_session(day):
                yield day
            day += timedelta(days=1)
