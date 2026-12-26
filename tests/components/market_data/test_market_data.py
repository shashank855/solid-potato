"""Market-data ingestion invariants: rights, integrity, idempotency, point-in-time."""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from quant_platform.components.market_data import kite
from quant_platform.components.market_data.calendar import TradingCalendar
from quant_platform.components.market_data.domain import RawBatch, SourceRights
from quant_platform.components.market_data.service import RightsError, ingest_batch
from quant_platform.components.market_data.storage import BarStore

FETCHED = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)  # after the 24 Dec session closed
RIGHTS = SourceRights(kite.SOURCE, "Kite Connect plan, personal use", "owner", date(2026, 12, 26))


def candle(day: str, o=100, h=110, low=95, c=105, v=1000) -> dict:
    return {
        "date": f"{day}T00:00:00+05:30",
        "open": o,
        "high": h,
        "low": low,
        "close": c,
        "volume": v,
    }


def raw_batch(payload: dict) -> RawBatch:
    content = json.dumps(payload, sort_keys=True).encode()
    return RawBatch(kite.SOURCE, "kite:test", "t.json", content, FETCHED)


def ingest(store: BarStore, payload: dict, *, rights=RIGHTS, calendar=None) -> dict:
    raw = raw_batch(payload)
    return ingest_batch(
        store,
        raw,
        kite.parse_kite_json(raw.content, fetched_at=FETCHED),
        rights=rights,
        adjustment_policy="vendor_adjusted_retroactive",
        calendar=calendar,
    )


def one(candles: list[dict], symbol: str = "TCS", kind: str = "EQ") -> dict:
    return {symbol: {"instrument_type": kind, "candles": candles}}


GOOD = one([candle("2026-12-23"), candle("2026-12-24")])


def test_bar_available_only_after_nse_close() -> None:
    bar = kite.parse_kite_json(raw_batch(GOOD).content, fetched_at=FETCHED).bars[0]

    assert bar.available_at == datetime(2026, 12, 23, 10, 0, tzinfo=UTC)  # 15:30 IST


def test_ingest_refuses_without_rights(tmp_path: Path) -> None:
    with pytest.raises(RightsError):
        ingest(BarStore(tmp_path), GOOD, rights=None)
    assert not list(tmp_path.rglob("*"))


def test_ingest_refuses_rights_for_a_different_source(tmp_path: Path) -> None:
    other = SourceRights("other_source", "basis", "owner", date(2026, 12, 26))

    with pytest.raises(RightsError):
        ingest(BarStore(tmp_path), GOOD, rights=other)


def test_accepted_batch_round_trips_and_is_idempotent(tmp_path: Path) -> None:
    store = BarStore(tmp_path)

    first = ingest(store, GOOD)
    second = ingest(store, GOOD)

    assert first["status"] == "accepted"
    assert second == first
    assert len(list(tmp_path.rglob("*.parquet"))) == 1
    bars = store.read_bars("TCS", date(2026, 12, 1), date(2026, 12, 31))
    assert [b.session_date for b in bars] == [date(2026, 12, 23), date(2026, 12, 24)]
    assert bars[1].high == Decimal("110")


def test_inconsistent_ohlc_rejects_whole_batch_but_keeps_audit_trail(tmp_path: Path) -> None:
    store = BarStore(tmp_path)

    manifest = ingest(store, one([candle("2026-12-24", h=90)]))  # high below low

    assert manifest["status"] == "rejected"
    assert manifest["parquet_files"] == []
    assert not list(tmp_path.rglob("*.parquet"))
    assert (tmp_path / manifest["raw_file"]).exists()
    assert store.read_bars("TCS", date(2026, 1, 1), date(2026, 12, 31)) == []


def test_duplicate_sessions_are_rejected(tmp_path: Path) -> None:
    dup = one([candle("2026-12-24"), candle("2026-12-24")])

    assert ingest(BarStore(tmp_path), dup)["status"] == "rejected"


def test_missing_session_and_large_move_are_warnings_not_errors(tmp_path: Path) -> None:
    payload = one(
        [
            candle("2026-12-21", o=100, h=101, low=99, c=100),
            candle("2026-12-23", o=130, h=131, low=129, c=130),
        ]
    )

    manifest = ingest(BarStore(tmp_path), payload, calendar=TradingCalendar())

    assert manifest["status"] == "accepted"
    assert {"missing_session", "large_move"} <= {i["code"] for i in manifest["issues"]}


def test_calendar_honours_listed_holidays_and_special_sessions(tmp_path: Path) -> None:
    path = tmp_path / "cal.txt"
    path.write_text("# owner supplied\n2026-12-29\n+2026-11-08\n", encoding="utf-8")

    cal = TradingCalendar.from_file(path)

    assert cal.is_session(date(2026, 11, 8))  # Sunday special session
    assert not cal.is_session(date(2026, 12, 29))  # listed holiday
    assert not cal.is_session(date(2026, 11, 7))  # ordinary Saturday


def test_multi_symbol_batch_is_not_flagged_as_duplicates(tmp_path: Path) -> None:
    payload = {**one([candle("2026-12-24")], "RELIANCE"), **one([candle("2026-12-24")], "TCS")}

    manifest = ingest(BarStore(tmp_path), payload)

    assert manifest["status"] == "accepted"
    assert manifest["symbols"] == ["RELIANCE", "TCS"]


# -- Kite adapter ------------------------------------------------------------------
class FakeKite:
    def __init__(self) -> None:
        self.calls: list[tuple[int, datetime, datetime, str]] = []

    def instruments(self, exchange: str) -> list[dict]:
        def row(symbol, token, segment, kind="EQ"):
            return {
                "tradingsymbol": symbol,
                "instrument_token": token,
                "segment": segment,
                "instrument_type": kind,
            }

        return [
            row("RELIANCE", 1, "NSE"),
            row("RELIANCE", 99, "NFO-FUT", "FUT"),
            row("TCS", 2, "NSE"),
            row("NIFTY 50", 3, "INDICES"),
        ]

    def historical_data(self, token, from_date, to_date, interval):
        self.calls.append((token, from_date, to_date, interval))
        return [candle(from_date.date().isoformat())]


def test_symbol_resolution_picks_cash_equity_and_index_only() -> None:
    resolved = kite.resolve_tokens(FakeKite(), ["RELIANCE", "TCS", "NIFTY 50"])

    assert resolved == {"RELIANCE": (1, "EQ"), "TCS": (2, "EQ"), "NIFTY 50": (3, "INDEX")}


def test_unknown_symbol_fails_loudly() -> None:
    with pytest.raises(LookupError, match="NOPE"):
        kite.resolve_tokens(FakeKite(), ["NOPE"])


def test_long_ranges_are_chunked_and_rate_limited() -> None:
    client, sleeps = FakeKite(), []
    start = date(2015, 1, 1)
    end = start + timedelta(days=kite.MAX_DAYS_PER_REQUEST * 2)

    kite.fetch_daily_batch(client, ["TCS"], start, end, now=lambda: FETCHED, sleep=sleeps.append)

    assert len(client.calls) == 3
    assert all(c[3] == "day" for c in client.calls)
    assert sleeps == [kite.MIN_SECONDS_BETWEEN_REQUESTS] * 3


def test_fetched_batch_keeps_instrument_type_and_parses() -> None:
    raw = kite.fetch_daily_batch(
        FakeKite(),
        ["NIFTY 50"],
        date(2026, 12, 1),
        date(2026, 12, 1),
        now=lambda: FETCHED,
        sleep=lambda _: None,
    )

    parsed = kite.parse_kite_json(raw.content, fetched_at=FETCHED)

    assert [(b.symbol, b.instrument_type) for b in parsed.bars] == [("NIFTY 50", "INDEX")]


def test_kite_bar_not_yet_final_is_dropped_with_warning() -> None:
    payload = one([candle("2026-12-24"), candle("2026-12-26")])
    midday = datetime(2026, 12, 26, 6, 0, tzinfo=UTC)  # 11:30 IST, session still open

    result = kite.parse_kite_json(raw_batch(payload).content, fetched_at=midday)

    assert [b.session_date for b in result.bars] == [date(2026, 12, 24)]
    assert [i.code for i in result.issues] == ["incomplete_session"]
