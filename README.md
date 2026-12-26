# NSE Quant Platform

Research and paper-trading platform for NSE equities. The initial system has no real-money execution capability.

## Current milestone

Foundation only: component-oriented package layout, FastAPI health endpoints, environment-based configuration, structured JSON logs, PostgreSQL connectivity, and a small Docker Compose setup. Domain implementations will be added incrementally inside their owning component packages.

## Local development

Requires Python 3.11+ and Docker Compose.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
cp .env.example .env
make run
```

The API binds to `127.0.0.1:8000` by default. `/health/live` checks process liveness; `/health/ready` checks PostgreSQL connectivity. The default local database credentials are development-only and must not be reused outside a local environment.

Start PostgreSQL separately before migrating and running the API:

```bash
docker compose up -d db
make migrate
make run
```

The initial migration is an empty baseline; domain schema is added by later milestones.

To run the API and PostgreSQL in containers:

```bash
docker compose up --build
```

## Market data ingestion (Kite Connect, read-only)

Lives in `src/quant_platform/components/market_data/`. Set `KITE_API_KEY` and `KITE_API_SECRET` in `.env`, then:

```bash
pip install -e '.[kite]'
python -m quant_platform.components.market_data.cli login-url     # open it, log in
python -m quant_platform.components.market_data.cli login --request-token <from redirect URL>
python -m quant_platform.components.market_data.cli ingest-kite --universe universe.txt \
  --start 2024-01-01 --end 2026-12-24
```

The access token expires daily, so `login` is needed each trading day. `universe.txt` has one NSE trading symbol per line (`NIFTY 50` is accepted for the index). Raw responses, manifests and Parquet bars are written under `DATA_DIR` (default `data/`, git-ignored). Only market-data calls are exposed; there is no order path. Each manifest records the Kite storage-rights statement from `kite.OWNER_RIGHTS`.

## Verification

```bash
make test
make lint
```

No market data provider, broker order API, or AWS resource is configured by this milestone.
