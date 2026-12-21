# Implementation roadmap

Each milestone is a separate review point. Implementation is authorized incrementally, one milestone at a time; completing this milestone does not authorize beginning the next major milestone.

## Milestones

| Milestone | Scope and deliverables | Exit criteria / approval gate |
|---|---|---|
| 0. Architecture approval | Confirm repository, scope, provider/data rights, cadence, and decisions in architecture docs | Owner accepts design and priorities |
| 1. Foundation | Python package, config, logging, DB migrations, FastAPI health endpoint, Compose, CI and README | Reproducible local startup, migrations, health/readiness, no secrets in repo |
| 2. Historical data foundation | Instrument/universe/calendar model, provider-neutral interfaces, one selected historical source adapter, Parquet manifests and quality checks | Deterministic ingestion, duplicate/missing/timestamp reporting, data provenance and rights recorded |
| 3. Research baseline | Feature definitions, point-in-time feature pipeline, benchmark baseline and first simple strategy/backtest | Chronological splits, costs, corporate-action and survivorship assumptions documented; reproducible run |
| 4. Portfolio and paper simulator | Ledger, order lifecycle, partial fills/slippage/spread/fees, risk rules, idempotency and kill switch | Invariant tests and replay/restart correctness; zero broker order capability |
| 5. Real-time paper loop | Approved live feed adapter, session scheduler, online features, regime, signal/decision/risk, dashboard API | Stale data fail-closed, audited proposals, simulated-only fills and operational runbook |
| 6. ML training/lifecycle | Supervised baseline, MLflow, walk-forward evaluation, candidate gates and rollback | Baseline comparisons and promotion remains manually controlled |
| 7. LLM intelligence | Document ingestion, source/citation model, provider abstraction, structured extraction and retrieval | Citation and schema validation, safe behavior on prompt injection/provider failure, no order authority |
| 8. Drift and operational visibility | Drift/calibration/performance monitors, alerts, dashboard metrics | Alert quality and thresholds assessed against historical replay |
| 9. AWS readiness | Terraform, ECS/RDS/S3/SQS/EventBridge/CloudWatch/Secrets Manager plan, cost and recovery review | Security, cost, backup/restore and deployment review; explicit deployment approval |

Order may change only through a recorded architecture decision. A simple historical baseline and reliable risk/paper simulator take priority over ML or LLM sophistication.

## Dependencies

- NSE calendar, instrument identity, survivorship-aware membership history, and corporate-action data are prerequisites to credible backtests.
- Provider selection depends on current API capabilities, data history, licensing, rate limits, account requirements, operational reliability and total costs.
- An order simulator needs portfolio accounting and transaction-cost assumptions before performance metrics are meaningful.
- Model acceptance thresholds need a selected horizon, universe, benchmark, costs and strategy objective.
- LLM work requires a permitted source corpus, retention policy, provider choice, spend budget and citation requirements.
- AWS work requires account/environment ownership, region, budget, data residency/security requirements and recovery targets.

## Initial resource posture for 8 GB RAM

Use one API process and one worker process, one PostgreSQL container, and optionally one MLflow container. Keep jobs serialized, model training bounded, dataset scans columnar/chunked, and avoid simultaneous large training and API workloads. Do not add Redis or a vector DB until queue or retrieval needs are measured. The initial architecture does not require GPU or a frontend container.

## Risks and assumptions

- Historical adjusted data can be inconsistent across vendors; preserve raw inputs, adjustment policy/version and corporate-action lineage.
- Provider entitlements can restrict storage, redistribution, derived data or paper use; obtain and document rights before ingestion.
- NIFTY 50 membership changes create survivorship bias if current constituents are applied historically.
- NSE session boundaries, holidays, special sessions, auctions and timezone changes require calendar-aware handling.
- Backtest fills depend on market microstructure and bar resolution; OHLC bars cannot establish intrabar fill ordering or queue position.
- Taxes/charges change and vary by instrument/order context; represent a versioned fee model and report assumptions, not false precision.
- Paper results do not establish live execution quality or profitability.
- LLM outputs can be wrong, manipulated by documents, delayed and costly; treat as advisory evidence only.
- Drift alerts can be noisy and regime labels are estimates, not objective truths.
- Credentials and provider uptime add operational risk even when no money is at risk.

## Open decisions to resolve before implementation

1. Exact repository location/name (the current workspace root had no project repository).
2. Initial frequency and holding horizon: daily bars/end-of-day, intraday bars, or both.
3. Universe: NIFTY 50 only, point-in-time historical constituents, or broader NSE cash equities.
4. First historical and live data provider. Evaluate Kite Connect and Upstox against a dated capability/cost/licensing matrix; neither is selected.
5. Whether the first milestone supports only offline research or also live market data paper operation.
6. Initial base currency, cash allocation and policy for shorting/overnight positions (recommended default: INR cash account, long-only, no leverage until separately approved).
7. Paper trading session hours, trade cadence, and operator interaction/approval needed to start a session.
8. Default risk thresholds and whether they are portfolio-wide or strategy-specific.
9. Benchmark and performance acceptance criteria, including risk-free rate and annualization conventions.
10. News/announcement sources, content rights, retention, LLM provider and spend limits.
11. Local authentication/dashboard expectations and future AWS account/region/budget/recovery targets.

Until specified, use configuration placeholders and do not encode any of these as production assumptions.
