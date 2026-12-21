# Platform architecture

Status: proposed design for approval. Scope is NSE equity research and paper trading. No live order path is part of this design.

## Design summary

Start with a Python modular monolith exposing a FastAPI control/query API, plus one worker process from the same codebase for scheduled and long-running jobs. Use PostgreSQL as the source of truth for operational records, local Parquet files for immutable analytical datasets, and MLflow for experiment/model metadata. Start without Redis: a Postgres-backed job/outbox table and scheduler are sufficient for a single-user, low-throughput local system. Add SQS behind a message interface when deployment needs independent asynchronous scaling. Keep provider, storage, LLM, and message interfaces narrow and replaceable.

Keep the paper broker/execution simulator as a distinct module and enforce a process-level boundary from any future real broker integration. There is no real broker order adapter in the initial repository. The dashboard is a read-only API/client concern and must not mutate trading state outside authenticated control endpoints.

## System context

```mermaid
flowchart LR
  Owner[Researcher / operator] --> UI[Dashboard or API client]
  UI --> Platform[Quant platform: API + worker]
  Platform --> Providers[Market data providers]
  Platform --> News[News / exchange announcement sources]
  Platform --> LLM[Hosted LLM API]
  Platform --> PG[(PostgreSQL)]
  Platform --> Files[(Parquet / object storage)]
  Platform --> MLflow[MLflow registry]
  Platform --> Notify[Local logs / future alert channel]
  Platform --> Sim[Paper execution simulator]
```

External data sources are untrusted and may be delayed, incomplete, revised, licensed, or rate limited. Their terms and permitted storage/redistribution must be reviewed before selecting a provider.

## Deployable components

### Initial local deployment

```mermaid
flowchart TB
  subgraph compose[Docker Compose on 8 GB Mac]
    API[platform-api: FastAPI, domain modules]
    Worker[platform-worker: scheduler + job runner, same image]
    DB[(PostgreSQL)]
    Tracking[MLflow tracking server, optional profile]
  end
  API --> DB
  Worker --> DB
  Worker --> Tracking
  Worker --> Ext[External data / LLM APIs]
  Worker --> Disk[(Mounted data and artifacts)]
  API --> WorkerQ[(Postgres job/outbox tables)]
```

Use four containers at most when MLflow is enabled: API, worker, PostgreSQL, MLflow. API and worker share one image and package. For constrained development, MLflow can run as a host process or be disabled; no Redis, vector database, frontend, or separate microservices initially. Set conservative container memory limits and keep model training serialized in the worker. Avoid loading large dataframes into both API and worker.

### Module boundaries in the monolith

The source tree mirrors component ownership: `src/quant_platform/components/<component>/` contains each component's domain types, application services, adapters and tests. Cross-component imports go through that component's public interfaces. `src/quant_platform/shared/` is limited to genuinely cross-cutting runtime concerns such as configuration, DB session creation and logging; it must not become a home for trading-domain logic. The current package layout is documented in the repository README and will grow as milestones are implemented.

- `market_data`: provider adapters, normalization, quality checks, corporate actions, instrument and trading calendar data.
- `features`: versioned, point-in-time feature transformations shared by backtest and online paths.
- `regime`: interpretable statistical/rule-based regime estimates.
- `quant`: inference and prediction records; supervised algorithms only initially.
- `intelligence`: document ingestion, extraction, retrieval, citations, and provider abstraction; advisory only.
- `strategies`: independently configured signal generators with rationale and abstention conditions.
- `decision`: combines eligible signals, regime, prediction and event context into a trade proposal or no-trade.
- `risk`: deterministic pre-trade and portfolio controls; owns approval/rejection outcome.
- `execution.paper`: simulated orders/fills only, with cost and liquidity models.
- `portfolio`: cash, positions, P&L and performance attribution.
- `backtest`: event-time simulation, costs, benchmark, and walk-forward evaluation.
- `lifecycle`: datasets, training runs, evaluation gates, registry and rollback.
- `monitoring`: data/model/strategy drift, health, alerts and audit queries.
- `api`, `jobs`, `config`, `observability`: transport, orchestration, configuration and cross-cutting concerns.

Modules call each other through typed application/domain interfaces; avoid importing ORM models across boundaries. One database is acceptable initially, but use separate schemas and ownership rules. Keep analytical computation out of request handlers. Separate the worker process from the API process for resource control, while keeping one deployment artifact. The paper execution module is logically and operationally isolated from data providers.

### Separate later, when justified

Extract only on measured need: high-frequency market ingestion, document/LLM processing, model training, and paper execution/portfolio can become independent workers/services. Each extraction requires an explicit contract, independent failure handling, and operational justification. The current NSE daily/intraday research scale does not justify a service per domain. Component-specific source folders do not imply a container per component.

## Trading, evaluation, and learning flows

```mermaid
flowchart LR
  Feed[Feed / historical source] --> Normalize[Normalize + validate]
  Normalize --> Store[Postgres metadata + Parquet bars]
  Store --> Feature[Point-in-time features]
  Feature --> Regime[Regime]
  Feature --> Predict[Quant inference]
  Regime --> Strategy[Strategies]
  Predict --> Strategy
  Events[Documents + LLM extraction] --> Strategy
  Strategy --> Decision[Decision / no-trade]
  Decision --> Risk{Risk checks}
  Risk -->|approved| Paper[Paper order / fill simulator]
  Risk -->|rejected| Audit[Decision audit]
  Paper --> Portfolio[Portfolio + P&L]
  Portfolio --> Audit
```

The evaluation loop consumes persisted fills, valuations, predictions, and decisions; it computes calibration, slippage, drawdown, strategy metrics, and drift, then emits alerts/evaluation jobs. The learning loop snapshots a point-in-time dataset, trains a candidate, runs chronological/walk-forward evaluation, then paper-validates it. Candidate registration never changes the active model. Promotion is an explicit governed state transition documented in [model-lifecycle.md](model-lifecycle.md).

## API contracts (initial versioned JSON REST)

All timestamps are RFC 3339 UTC. IDs are UUIDs. Decimal financial values serialize as decimal strings; prices and quantities carry currency/unit. All mutating endpoints require an idempotency key and are disabled unless paper mode is configured.

| Method / path | Purpose | Key request / response |
|---|---|---|
| `GET /health/live` | Process liveness | `status` |
| `GET /health/ready` | DB and required dependency readiness | `status`, dependency state; no secrets |
| `GET /v1/market/bars` | Query normalized bars | symbol, interval, start/end; bars plus provenance/quality |
| `GET /v1/signals` | Inspect signals and abstentions | filters; signal, strategy/version, explanation, valid time |
| `GET /v1/portfolio` | Read paper cash/positions/exposure/P&L | as-of timestamp and currency |
| `GET /v1/orders` | Read paper order lifecycle | status, timestamps, fills and rejection reason |
| `POST /v1/jobs/backtests` | Queue configured backtest | config/version IDs; job ID |
| `GET /v1/jobs/{id}` | Inspect job state/result | queued/running/succeeded/failed, timestamps |
| `POST /v1/paper/sessions` | Start/stop a named paper session | strategy/config IDs; explicit paper mode; session state |
| `POST /v1/risk/kill-switch` | Set/clear paper kill switch | actor, reason; audited result |

No endpoint submits broker orders. OpenAPI schemas should be generated from Pydantic models when implemented. Authentication can start as local-only binding plus a development token; do not expose the API publicly without identity, authorization and TLS.

### Domain proposal contract

`TradeProposal`: `proposal_id`, `created_at`, `valid_until`, `instrument_id`, `side`, `target_quantity` or `target_notional`, `order_type`, `limit_price` nullable, `strategy_id/version`, `signal_ids[]`, `model_version` nullable, `regime_snapshot_id`, `reason_codes[]`, `explanation`, `expected_holding_horizon`, `market_data_as_of`, `idempotency_key`.

Risk returns `RiskDecision`: `decision_id`, `proposal_id`, `approved`, `approved_quantity`, `checks[]` (check code, pass/fail, observed, limit), `reasons[]`, `portfolio_snapshot_id`, `decided_at`, `config_version`. Only an approved decision may be consumed by the paper simulator; approval expires with the proposal or material market/portfolio changes.

## Event and message contracts

Initially messages are rows in Postgres transactional outbox/job tables. Every envelope has `event_id`, `event_type`, `schema_version`, `occurred_at`, `published_at`, `correlation_id`, `causation_id`, `producer`, `payload`, and optional `dedupe_key`. Consumers are idempotent; delivery is at least once. A future SQS adapter preserves the envelope and dedupe semantics.

Core event types: `MarketBarUpserted`, `DataQualityIssueDetected`, `FeaturesComputed`, `RegimeEvaluated`, `PredictionCreated`, `StrategySignalCreated`, `TradeProposalCreated`, `RiskDecisionRecorded`, `PaperOrderAccepted`, `PaperOrderRejected`, `PaperFillRecorded`, `PositionUpdated`, `PerformanceSnapshotCreated`, `DriftAlertRaised`, `TrainingRunCompleted`, `ModelCandidateEvaluated`, and `ModelPromotionRecorded`.

Example `PaperFillRecorded` payload: `{order_id, fill_id, instrument_id, side, quantity, price, fees, taxes, slippage_bps, fill_time, liquidity_source, simulation_model_version}`. Never infer an event’s occurrence time from its processing time.

## Database schema proposal

Use PostgreSQL schemas `core`, `market`, `research`, `trading`, and `ops`. UUID primary keys; `timestamptz` for instants; `numeric` for currency/price/quantity; unique constraints for natural dedupe keys. Partition/retention is deferred until actual volume requires it.

| Schema / table | Important fields and purpose |
|---|---|
| `core.instruments` | stable internal ID, exchange, symbol, ISIN where licensed, asset type, currency, lot/tick size, active dates |
| `core.universe_membership` | instrument, universe, effective-from/to, source; point-in-time constituents |
| `core.trading_sessions` | exchange, session date, open/close, special-session flag, calendar source |
| `market.data_batches` | provider, dataset kind, requested range, ingestion time, checksum, status, license/source metadata |
| `market.bars` | instrument, interval, bar start/end, OHLCV, source, adjustment basis, quality flags; unique instrument/interval/time/source policy |
| `market.corporate_actions` | instrument, action type, announced/effective/ex dates, ratio/cash, source, revision |
| `research.documents` | source URL/reference, publisher, instrument links, published/observed times, content hash, rights metadata |
| `research.document_chunks` | document, chunk index/text reference, embedding model/version, vector (later pgvector), metadata |
| `research.event_extractions` | document, provider/model/prompt version, structured output, confidence, citations, created time |
| `research.feature_definitions` | feature set/version, code hash, parameters, availability rule |
| `research.feature_snapshots` | instrument/time, feature set version, data cutoff, values or Parquet manifest reference, quality state |
| `research.predictions` | model version, instrument, as-of, target horizon, probability/expected return, calibration metadata |
| `research.regime_snapshots` | as-of, universe, method/version, labels, metrics, input snapshot |
| `research.strategy_signals` | strategy/version, instrument/as-of/expiry, direction/strength, explanation, abstain codes |
| `research.backtest_runs` | immutable config/dataset/universe/feature/model hashes, time split, benchmark, metrics, status |
| `research.training_runs` | dataset manifest, code/environment, parameters, metrics, candidate model URI and state |
| `trading.portfolios` | account name, mode=`paper`, base currency, created state |
| `trading.cash_ledger` | portfolio, event, amount, currency, effective time, idempotency key |
| `trading.positions` | portfolio/instrument, quantity, average cost, realized P&L, as-of; derived/rebuildable |
| `trading.proposals` | contract fields, decision status, source references |
| `trading.risk_decisions` | proposal, checks, limits/config, outcome, expiry |
| `trading.orders` | portfolio, proposal, client key, side/type/qty/limit, status, lifecycle times |
| `trading.fills` | order, quantity, price, fee/tax/slippage components, simulation version, time |
| `trading.performance_snapshots` | timestamp, equity, cash, exposure, drawdown, attribution, methodology version |
| `ops.jobs` | type, payload, status, attempts, lease, idempotency, error classification |
| `ops.outbox` | event envelope, publish state, retries, unique dedupe key |
| `ops.audit_log` | actor/process, action, entity, before/after hash, reason, correlation ID, time |
| `ops.alerts` | severity, type, status, details, raised/resolved times |

Large time series and training matrices live in Parquet with manifests in Postgres. `pgvector` is deferred: initial retrieval can use small in-process or lexical retrieval; add pgvector only after corpus size and retrieval quality justify its memory/storage cost. Content rights may forbid retaining raw full text.

## Failure handling and observability

- Provider timeouts/rate limits: bounded exponential retry with jitter, provider-specific quotas, circuit breaking, and visible stale-data state. Never trade on stale/incomplete input.
- Partial ingestion: stage, validate, then publish a batch atomically; quarantine bad rows and preserve raw provenance when allowed. Upserts are deterministic.
- Worker crash: lease/visibility timeout, retry safe jobs, persist state transitions, and dead-letter terminal failures for operator review.
- Duplicate events/orders: unique idempotency constraints, transactional state changes, and replay-safe consumers.
- LLM failure or malformed output: schema validation, citation checks, bounded retries, then mark unavailable; trading continues without this context only if strategy policy explicitly allows it.
- DB unavailable: API readiness fails; no new order decisions or fills. Existing state remains durable. Paper worker resumes idempotently after recovery.
- Logs are structured with correlation IDs and redacted secrets. Metrics include ingestion lag, stale symbols, job retries, risk rejections, simulator fill/latency, model calibration, exposure, drawdown and service health.

## Security boundaries

Provider/LLM credentials are read from environment locally and AWS Secrets Manager later. LLM content is untrusted, source cited, and constrained to a typed schema. The risk engine validates every proposal independently and owns quantity limits, session/data freshness, kill switch, duplicate checks, exposure, loss and drawdown. Audit records capture inputs, config/model versions, checks and decisions. Paper execution accepts only a valid risk approval and has no broker credentials or network route to a broker order API.

## Future AWS shape

Use ECS/Fargate services for API and worker tasks, RDS PostgreSQL, S3 for Parquet and ML artifacts, SQS for jobs/events, EventBridge for schedules, CloudWatch logs/metrics/alarms, and Secrets Manager. MLflow can start on ECS with artifact storage in S3 and metadata in RDS, or use a managed tracking alternative only after cost/security review. Terraform provisions isolated environments. No AWS deployment occurs without separate approval. Avoid a continuously running GPU or Kubernetes cluster.

Scale on measured ingestion/queue lag, DB contention, training duration, and API needs. S3 partitioning and compact Parquet files support historical growth; PostgreSQL remains operational state, not a raw tick lake. High-frequency tick capture, large document embeddings, or many portfolios would trigger a re-evaluation.
