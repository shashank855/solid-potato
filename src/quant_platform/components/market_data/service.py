"""Ingestion: rights gate, parse, quality checks, then publish or reject."""

import hashlib
from dataclasses import asdict
from datetime import datetime

from quant_platform.components.market_data.calendar import TradingCalendar
from quant_platform.components.market_data.domain import (
    IngestStatus,
    ParseResult,
    QualityIssue,
    RawBatch,
    Severity,
    SourceRights,
)
from quant_platform.components.market_data.quality import check_bars
from quant_platform.components.market_data.storage import SCHEMA_VERSION, BarStore


class RightsError(RuntimeError):
    """Raised when a batch has no usable source-rights record."""


def _issue_json(issue: QualityIssue) -> dict:
    return {
        "code": issue.code,
        "severity": issue.severity.value,
        "message": issue.message,
        "session_date": issue.session_date.isoformat() if issue.session_date else None,
    }


def ingest_batch(
    store: BarStore,
    batch: RawBatch,
    parsed: ParseResult,
    *,
    rights: SourceRights | None,
    adjustment_policy: str,
    calendar: TradingCalendar | None = None,
) -> dict:
    """Persist a batch and return its manifest.

    Idempotent: the batch id is the SHA-256 of the raw bytes, so re-ingesting the
    same bytes returns the existing manifest. Any error-level issue rejects the
    whole batch (fail closed): the raw file and manifest are kept for audit, but
    no bars are published.
    """

    if rights is None or rights.source != batch.source:
        raise RightsError(f"no rights record for source {batch.source!r}; ingestion refused")

    sha256 = hashlib.sha256(batch.content).hexdigest()
    batch_id = sha256[:16]
    existing = store.read_manifest(batch_id)
    if existing is not None:
        return existing

    issues = [*parsed.issues, *check_bars(parsed.bars, calendar)]
    rejected = any(i.severity is Severity.ERROR for i in issues)
    dates = [b.session_date for b in parsed.bars]
    raw = store.raw_path(batch.source, sha256, batch.filename)
    store.write_raw(raw, batch.content)

    files: list[str] = []
    if not rejected:
        files = store.write_bars(
            parsed.bars, source=batch.source, batch_id=batch_id, fetched_at=batch.fetched_at
        )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "batch_id": batch_id,
        "status": (IngestStatus.REJECTED if rejected else IngestStatus.ACCEPTED).value,
        "source": batch.source,
        "origin": batch.origin,
        "raw_file": str(raw.relative_to(store.root)),
        "sha256": sha256,
        "fetched_at": batch.fetched_at.isoformat(),
        "row_count": len(parsed.bars),
        "min_session_date": min(dates).isoformat() if dates else None,
        "max_session_date": max(dates).isoformat() if dates else None,
        "symbols": sorted({b.symbol for b in parsed.bars}),
        "adjustment_policy": adjustment_policy,
        "parquet_files": files,
        "issues": [_issue_json(i) for i in issues],
        "rights": {
            **{k: v for k, v in asdict(rights).items() if k != "confirmed_on"},
            "confirmed_on": rights.confirmed_on.isoformat(),
            "permitted_uses": list(rights.permitted_uses),
        },
        "ingested_at": datetime.now(batch.fetched_at.tzinfo).isoformat(),
    }
    store.write_manifest(batch_id, manifest)
    return manifest
