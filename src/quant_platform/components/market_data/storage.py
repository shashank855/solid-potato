"""Local filesystem storage: immutable raw files, Parquet bars and JSON manifests."""

import json
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from quant_platform.components.market_data.domain import Bar

SCHEMA_VERSION = 1
INTERVAL = "1d"
_PRICE = pa.decimal128(18, 4)
BAR_SCHEMA = pa.schema(
    [
        ("exchange", pa.string()),
        ("symbol", pa.string()),
        ("instrument_type", pa.string()),
        ("interval", pa.string()),
        ("session_date", pa.date32()),
        ("available_at", pa.timestamp("us", tz="UTC")),
        ("open", _PRICE),
        ("high", _PRICE),
        ("low", _PRICE),
        ("close", _PRICE),
        ("volume", pa.int64()),
        ("turnover_inr_cr", _PRICE),
        ("source_date_text", pa.string()),
        ("source_timezone", pa.string()),
        ("source", pa.string()),
        ("batch_id", pa.string()),
        ("fetched_at", pa.timestamp("us", tz="UTC")),
    ]
)


class BarStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    # -- raw files and manifests -------------------------------------------------
    def raw_path(self, source: str, sha256: str, filename: str) -> Path:
        return self.root / "raw" / source / sha256 / Path(filename).name

    def manifest_path(self, batch_id: str) -> Path:
        return self.root / "manifests" / f"{batch_id}.json"

    def read_manifest(self, batch_id: str) -> dict | None:
        path = self.manifest_path(batch_id)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def write_raw(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(content)

    def write_manifest(self, batch_id: str, manifest: dict) -> None:
        path = self.manifest_path(batch_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")

    # -- bars ---------------------------------------------------------------------
    def _partition_dir(self, exchange: str, year: int, month: int) -> Path:
        return (
            self.root
            / "market"
            / "bars"
            / f"exchange={exchange}"
            / f"year={year:04d}"
            / f"month={month:02d}"
            / f"interval={INTERVAL}"
        )

    def write_bars(
        self,
        bars: list[Bar],
        *,
        source: str,
        batch_id: str,
        fetched_at: datetime,
        source_timezone: str = "Asia/Kolkata",
    ) -> list[str]:
        groups: dict[tuple[str, int, int], list[Bar]] = defaultdict(list)
        for bar in bars:
            groups[(bar.exchange, bar.session_date.year, bar.session_date.month)].append(bar)

        written: list[str] = []
        for (exchange, year, month), group in sorted(groups.items()):
            rows = [
                {
                    "exchange": b.exchange,
                    "symbol": b.symbol,
                    "instrument_type": b.instrument_type,
                    "interval": INTERVAL,
                    "session_date": b.session_date,
                    "available_at": b.available_at,
                    "open": b.open,
                    "high": b.high,
                    "low": b.low,
                    "close": b.close,
                    "volume": b.volume,
                    "turnover_inr_cr": b.turnover_inr_cr,
                    "source_date_text": b.source_date_text,
                    "source_timezone": source_timezone,
                    "source": source,
                    "batch_id": batch_id,
                    "fetched_at": fetched_at,
                }
                for b in sorted(group, key=lambda x: (x.symbol, x.session_date))
            ]
            directory = self._partition_dir(exchange, year, month)
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / f"part-{batch_id}.parquet"
            tmp = target.with_suffix(".tmp")
            pq.write_table(pa.Table.from_pylist(rows, schema=BAR_SCHEMA), tmp)
            tmp.replace(target)
            written.append(str(target.relative_to(self.root)))
        return written

    def read_bars(self, symbol: str, start: date, end: date, exchange: str = "NSE") -> list[Bar]:
        """Return bars for ``symbol``; if batches overlap, the latest fetch wins."""

        base = self.root / "market" / "bars" / f"exchange={exchange}"
        if not base.exists():
            return []
        table = ds.dataset(base, format="parquet").to_table(
            filter=(ds.field("symbol") == symbol)
            & (ds.field("session_date") >= start)
            & (ds.field("session_date") <= end)
        )
        latest: dict[date, dict] = {}
        for row in table.to_pylist():
            current = latest.get(row["session_date"])
            if current is None or row["fetched_at"] > current["fetched_at"]:
                latest[row["session_date"]] = row
        return [
            Bar(
                exchange=exchange,
                symbol=r["symbol"],
                instrument_type=r["instrument_type"],
                session_date=r["session_date"],
                open=r["open"],
                high=r["high"],
                low=r["low"],
                close=r["close"],
                volume=r["volume"],
                turnover_inr_cr=r["turnover_inr_cr"],
                source_date_text=r["source_date_text"],
            )
            for _, r in sorted(latest.items())
        ]


def utc_now() -> datetime:
    return datetime.now(UTC)
