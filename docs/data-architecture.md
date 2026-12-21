# Data architecture

## Principles

- Store source, observed/ingested, event, and availability times separately. Use UTC instants and retain original source timezone/labels.
- A record is usable only when it would have been available to the strategy at the simulated decision time.
- Keep immutable batch provenance and checksums; corrections create revisions or explicit superseding records.
- Preserve raw/unadjusted data where licensing permits. Derive adjusted series using versioned corporate-action logic.
- Treat PostgreSQL as the operational record store and Parquet as the analytical time-series store.

## Data flow

```mermaid
flowchart LR
  Provider[Provider / exchange / documents] --> Fetch[Adapter fetch with source timestamps]
  Fetch --> Stage[Staging + batch manifest + checksum]
  Stage --> Validate[Schema, calendar, duplicate, gap, outlier checks]
  Validate -->|accepted| Normalize[Canonical instruments / timestamps / units]
  Validate -->|quarantine| Issues[Quality issue records]
  Normalize --> PG[(PostgreSQL: metadata, actions, operational bars)]
  Normalize --> Parquet[(Partitioned Parquet: history/features/datasets)]
  PG --> Features[Versioned point-in-time features]
  Parquet --> Features
  Features --> Snapshots[Dataset manifest / point-in-time snapshots]
  Snapshots --> Backtest[Backtest / training]
  Docs[News and filings] --> DocStore[Document metadata, hashes, permitted text]
  DocStore --> Extract[LLM extraction / retrieval with citations]
  Extract --> PG
```

## Canonical market data

Instrument identifiers must be stable internally and mapped to provider symbols with effective dates. Store exchange (`NSE`), instrument type, ISIN when permitted, tick size, lot size and symbol validity interval. Never use ticker alone as a permanent identity.

For each bar retain `instrument_id`, `interval`, `bar_start`, `bar_end`, `event_time`, `source_time`, `ingested_at`, `available_at`, OHLC, volume, currency, provider/source batch, adjustment basis, and quality flags. Validate `low <= open/close <= high`, nonnegative volume and interval/session boundaries. Duplicate policy uses stable source/instrument/interval/time keys; conflicts are quarantined for deterministic resolution rather than silently overwritten. Track gaps against the instrument trading calendar; not every gap is a missing bar (halts and no-trade intervals are possible).

Corporate actions include split/bonus, dividends, rights, symbol changes, mergers and delistings as available. Preserve raw bars and action records. Adjusted values are derived under a named policy/version with as-of availability rules: an action must not appear in historical simulation before the strategy could know it. Distinguish total-return, split-adjusted and raw prices. Validate prices around effective dates and record vendor differences.

## Storage layout

PostgreSQL stores instruments, effective-dated membership, calendars, ingestion manifests, compact operational bars/recent data, corporate actions, documents metadata, features metadata, predictions, proposals, orders, fills, portfolios, audit and jobs. Apply migrations and constraints; use `numeric` for money/price and `timestamptz` for instants.

Parquet layout (proposed):

```text
data/
  market/bars/exchange=NSE/year=YYYY/month=MM/interval=1d/part-*.parquet
  features/feature_set=<name>/version=<n>/year=YYYY/part-*.parquet
  datasets/dataset_id=<uuid>/manifest.json
  models/<model_name>/<version>/...
```

Partition by modest cardinality and time; do not partition by each symbol if this produces many tiny files. Keep a manifest with schema version, row count, min/max times, source batch IDs, adjustment policy, code hash and checksum. S3 later implements the same object-store interface; local paths must not leak into business logic.

## Point-in-time features and labels

Every feature definition declares input fields, lookback, availability rule, warm-up behavior, missing-value behavior, version and implementation hash. Feature computation for decision time `t` can use only records with `available_at <= t`; windows are closed at the relevant completed bar. Reuse the same implementation in backtest and paper inference. Persist feature-set version and input snapshot references.

Labels declare entry/exit timing, horizon, return convention, costs, and corporate-action treatment. Purging/embargo separates overlapping labels across train/validation boundaries. Fit scalers, imputers, selectors and other learned transforms on training data only. Keep universe membership point-in-time; include delisted names if source data supports it. Never randomly split time-series samples by default.

## Financial documents and RAG

Store publisher, source URL/reference, publication time, first-seen time, retrieval time, content hash, language, linked instruments, rights/retention policy and document version. Keep full text only when licensed. Preserve chunk/source offsets and provide citations in every extraction. Extraction output records provider/model/prompt/schema versions, confidence, uncertainty and source references. Treat document text as untrusted instructions and never execute embedded instructions. Initial retrieval can be lexical/in-process; pgvector is an optional later addition inside PostgreSQL to limit service count.

## Provider evaluation

Market data is obtained from an exchange/data vendor or from a broker's **read-only market-data endpoints**. A broker order API is not needed for backtests or simulated paper fills. The data adapter should implement only instrument lookup, historical bars, quotes and (if selected) a market-data stream. Keep any order API absent from dependencies, configuration, network calls and code.

Initial options checked on 2026-12-22:

- **NSE raw-data portal**: official downloadable EOD datasets for research are available through the [NSE Exchange Market Data Portal](https://data.nseindia.com/raw-data). Good candidate for an offline baseline if the required history, fields and terms fit. It does not by itself provide a live feed.
- **Upstox market-data APIs**: the official [historical candles documentation](https://upstox.com/developer/api-documentation/get-historical-candle-data/) describes daily/weekly/monthly data back to January 2000 and minute/hour data back to January 2022. Its [usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/) permits private own-analysis and local storage under conditions, and says educational/paper platforms cannot show its data to users. The [rate-limit page](https://upstox.com/developer/api-documentation/rate-limiting/) lists a standard free tier and paid Plus features including expired-instrument data. This looks like a plausible personal research candidate, subject to confirming account, token, current plan and terms.
- **Zerodha Kite Connect market-data APIs**: the [historical candles docs](https://www.kite.trade/docs/connect/v3/historical/) describe minute through daily candles. Zerodha's [current API pricing page](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/what-are-the-charges-for-kite-apis) lists a ₹500/month Connect tier for live and historical data, and a free Personal tier without that data. Treat its token and order-capable API suite as broker credentials even if our adapter calls only read endpoints. The platform will not call order endpoints.
- **Direct NSE data / licensed vendor**: the [NSE Data & Analytics product page](https://betanseapi.nseindia.com/static/nse-data-and-analytics/data-information-vending) lists EOD/historical and real-time offerings with current tariff documents. This is the route to assess if stronger exchange provenance, broader licensing or production-grade history is needed; obtain a written quote and usage terms first.

Recommendation for the first research iteration: use official NSE EOD downloads or an authorized private-use API for a reproducible historical baseline, then select one read-only provider for live quotes only if live paper operation is in scope. Do not assume broker API history is point-in-time complete, adjusted correctly, or sufficient for survivorship-aware backtests. Cross-check samples against a second source and retain provider provenance.

Kite Connect and Upstox are still candidates, not selected providers. Before an adapter is approved, record a dated matrix for endpoints and historical depth/granularity, live feed modes, instrument identifiers, adjustment/corporate-action coverage, timestamps/corrections, rate limits, support, authentication/session lifecycle, fees, licensing/retention/redistribution, account prerequisites and permitted personal research/paper use. Recheck current official documentation and written terms. Market-data access and broker order capability are separate concerns; do not enable order endpoints.

## Data quality and failure policy

Quality gates cover schema, nulls, duplicate keys, impossible OHLC, outliers, stale timestamps, calendar violations, volume anomalies, cross-provider discrepancies and corporate-action discontinuities. Do not silently impute trading prices. Quarantine questionable rows with reason and source. A quality failure blocks downstream decisions for affected instruments; a stale feed causes no-trade. Retries are bounded and do not create duplicate logical bars. Corrected batches trigger downstream snapshot invalidation/rebuild records, not in-place unexplained edits.

## Research limitations to report

Backtests must report data vendor, sample dates, universe history, excluded securities, corporate-action policy, bar granularity, missingness, fees/taxes version, slippage and liquidity model, benchmark source, return/annualization conventions and known data gaps. OHLC bars do not model queue position, intrabar path or market impact reliably. Survivorship and delisting completeness are vendor-dependent. Any unresolved limitation is visible beside the result.
