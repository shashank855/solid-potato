"""Read-only Zerodha Kite Connect market-data adapter.

Only instrument lookup and historical candles are exposed. The Kite SDK also
carries order methods; they are deliberately unreachable from this module, which
holds the SDK object privately and forwards just the two calls below.
"""

import json
import time as time_module
from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Protocol

from quant_platform.components.market_data.domain import (
    Bar,
    ParseResult,
    QualityIssue,
    RawBatch,
    Severity,
    SourceRights,
)

SOURCE = "kite_connect"
# Recorded in every manifest. Update if the plan or its terms change.
OWNER_RIGHTS = SourceRights(
    source=SOURCE,
    basis="Kite Connect paid plan; owner confirmed storage for personal trading is permitted",
    confirmed_by="owner (sranjan)",
    confirmed_on=date(2026, 12, 26),
)
# Limits reported for the historical API; confirm against current Kite docs.
MAX_DAYS_PER_REQUEST = 2000
MIN_SECONDS_BETWEEN_REQUESTS = 0.34  # ~3 requests/second


class KiteHistoryClient(Protocol):
    def instruments(self, exchange: str) -> list[dict]: ...

    def historical_data(
        self, instrument_token: int, from_date: datetime, to_date: datetime, interval: str
    ) -> list[dict]: ...


def _sdk(api_key: str):  # noqa: ANN202 - SDK type is an optional dependency
    from kiteconnect import KiteConnect  # optional dependency: pip install '.[kite]'

    return KiteConnect(api_key=api_key)


def login_url(api_key: str) -> str:
    """URL where the owner logs in; Kite redirects back with a one-time request_token."""

    return _sdk(api_key).login_url()


def exchange_request_token(api_key: str, api_secret: str, request_token: str) -> str:
    """Exchange the one-time request token for the day's access token."""

    return _sdk(api_key).generate_session(request_token, api_secret=api_secret)["access_token"]


class KiteReadOnlyClient:
    """Lazy wrapper exposing only market-data calls of the official SDK."""

    def __init__(self, api_key: str, access_token: str) -> None:
        self.__kite = _sdk(api_key)
        self.__kite.set_access_token(access_token)

    def instruments(self, exchange: str) -> list[dict]:
        return self.__kite.instruments(exchange)

    def historical_data(
        self, instrument_token: int, from_date: datetime, to_date: datetime, interval: str
    ) -> list[dict]:
        return self.__kite.historical_data(instrument_token, from_date, to_date, interval)


def resolve_tokens(client: KiteHistoryClient, symbols: list[str]) -> dict[str, tuple[int, str]]:
    """Map NSE trading symbols to ``(instrument_token, instrument_type)``.

    Cash equities (``EQ``) win over indices (``INDEX``, e.g. ``NIFTY 50``). Keyed on
    exchange + trading symbol because tokens are not a stable identity.
    """

    table: dict[str, tuple[int, str]] = {}
    for row in client.instruments("NSE"):
        symbol, token = row["tradingsymbol"], int(row["instrument_token"])
        if row.get("segment") == "INDICES":
            table.setdefault(symbol, (token, "INDEX"))
        elif row.get("segment") == "NSE" and row.get("instrument_type") == "EQ":
            table[symbol] = (token, "EQ")
    unknown = sorted(set(symbols) - table.keys())
    if unknown:
        raise LookupError(f"symbols not found in Kite NSE instruments: {', '.join(unknown)}")
    return {s: table[s] for s in symbols}


def fetch_daily_batch(
    client: KiteHistoryClient,
    symbols: list[str],
    start: date,
    end: date,
    *,
    now: Callable[[], datetime],
    sleep: Callable[[float], None] = time_module.sleep,
) -> RawBatch:
    """Fetch daily candles and capture them as a canonical JSON raw batch."""

    tokens = resolve_tokens(client, symbols)
    payload: dict[str, dict] = {}
    for symbol in symbols:
        token, instrument_type = tokens[symbol]
        candles: list[dict] = []
        chunk_start = start
        while chunk_start <= end:
            chunk_end = min(end, chunk_start + timedelta(days=MAX_DAYS_PER_REQUEST - 1))
            candles += client.historical_data(
                token,
                datetime.combine(chunk_start, datetime.min.time()),
                datetime.combine(chunk_end, datetime.max.time()),
                "day",
            )
            sleep(MIN_SECONDS_BETWEEN_REQUESTS)
            chunk_start = chunk_end + timedelta(days=1)
        payload[symbol] = {"instrument_type": instrument_type, "candles": candles}
    content = json.dumps(payload, sort_keys=True, default=str, indent=1).encode("utf-8")
    fetched_at = now()
    return RawBatch(
        source=SOURCE,
        origin=f"kite:historical_data day {start}..{end}",
        filename=f"kite_daily_{start}_{end}.json",
        content=content,
        fetched_at=fetched_at,
    )


def parse_kite_json(content: bytes, *, fetched_at: datetime) -> ParseResult:
    """Parse a captured batch; candles not yet complete at fetch time are dropped."""

    result = ParseResult()
    for symbol, entry in json.loads(content).items():
        for candle in entry["candles"]:
            session = datetime.fromisoformat(str(candle["date"])).date()
            try:
                bar = Bar(
                    exchange="NSE",
                    symbol=symbol,
                    instrument_type=entry["instrument_type"],
                    session_date=session,
                    open=Decimal(str(candle["open"])),
                    high=Decimal(str(candle["high"])),
                    low=Decimal(str(candle["low"])),
                    close=Decimal(str(candle["close"])),
                    volume=int(candle["volume"]),
                    source_date_text=str(candle["date"]),
                )
            except (KeyError, ValueError, ArithmeticError) as exc:
                result.issues.append(
                    QualityIssue("unparseable_row", Severity.ERROR, f"{symbol}: {exc!r}", session)
                )
                continue
            if bar.available_at > fetched_at:
                result.issues.append(
                    QualityIssue(
                        "incomplete_session",
                        Severity.WARNING,
                        f"{symbol}: bar not final at fetch time; dropped",
                        session,
                    )
                )
                continue
            result.bars.append(bar)
    return result
