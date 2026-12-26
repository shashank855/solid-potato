"""Provider-neutral market data types."""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
NSE_CLOSE = time(15, 30)


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class IngestStatus(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Bar:
    """One completed daily bar. Prices keep the source's adjustment state."""

    exchange: str
    symbol: str
    instrument_type: str
    session_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None = None
    turnover_inr_cr: Decimal | None = None
    source_date_text: str = ""

    @property
    def available_at(self) -> datetime:
        """UTC instant from which the completed daily bar may be used."""

        return datetime.combine(self.session_date, NSE_CLOSE, tzinfo=IST).astimezone(
            ZoneInfo("UTC")
        )


@dataclass(frozen=True)
class QualityIssue:
    code: str
    severity: Severity
    message: str
    session_date: date | None = None


@dataclass(frozen=True)
class SourceRights:
    """Owner-asserted permission to hold and use a source's data.

    The platform cannot verify licence terms; the record makes the assertion
    explicit and auditable. Ingestion refuses a batch without one.
    """

    source: str
    basis: str
    confirmed_by: str
    confirmed_on: date
    permitted_uses: tuple[str, ...] = ("personal_research", "paper_trading")

    def __post_init__(self) -> None:
        if not (self.source.strip() and self.basis.strip() and self.confirmed_by.strip()):
            raise ValueError("source rights need a source, a basis and who confirmed them")


@dataclass(frozen=True)
class RawBatch:
    """Bytes exactly as received plus where they came from."""

    source: str
    origin: str
    filename: str
    content: bytes
    fetched_at: datetime


@dataclass
class ParseResult:
    bars: list[Bar] = field(default_factory=list)
    issues: list[QualityIssue] = field(default_factory=list)
