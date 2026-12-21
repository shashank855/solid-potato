# Technology decisions and open evaluations

This file records proposed initial choices. Decisions that depend on external terms, current service capabilities or project-owner policy remain open and must be verified before implementation. It is not a provider selection or cloud deployment authorization.

| Area | Proposed decision | Reason / trade-off | Revisit when |
|---|---|---|---|
| Application | Python modular monolith, FastAPI, Pydantic, SQLAlchemy | Fits research ecosystem and makes domain boundaries testable without service overhead | Independent scaling or team ownership is demonstrated |
| Runtime processes | One API and one worker process from one image | Isolates request serving from CPU/memory-heavy jobs while keeping deployment simple | Queue lag or independent scaling needs arise |
| Local orchestration | Docker Compose; API, worker, PostgreSQL, optional MLflow | Fits 8 GB constraints; no per-module containers | Resource measurements show a bottleneck |
| Database | PostgreSQL | Durable transactional records, constraints, audit and metadata | Very high-volume tick data demands another store |
| Historical data | Parquet with manifests and local/object storage interface | Compact columnar scans and simple S3 migration | Dataset/query patterns justify a table format/catalog |
| Messaging | Postgres job/outbox tables initially; SQS adapter later | Removes Redis operational cost at low local volume; transactional publication | Throughput/worker concurrency exceeds DB queue fit |
| Scheduling | In-process/worker scheduler backed by persisted job state; EventBridge later | Low moving parts; jobs are recoverable/idempotent | HA or cloud schedule ownership is needed |
| Numerical ML | Scikit-learn baselines and XGBoost candidate models | Appropriate CPU models; supervised and interpretable baselines first | Benchmarks show a different model family is warranted |
| Regime detection | Statistical/rule-based methods first | Easier to inspect and evaluate; HMM/clustering deferred | Stable validation supports added complexity |
| LLM | Provider interface, structured outputs, hosted API | No local GPU and interchangeable providers | Cost/privacy/latency measurements favor a change |
| Retrieval | Lexical/in-process initially; pgvector as optional Postgres extension | Avoid another service on an 8 GB host | Corpus/retrieval evaluation warrants embeddings |
| Model tracking | MLflow, with platform DB authoritative for activation state | Standard experiment/artifact metadata; promotion audit remains app-owned | Operational burden or hosted option becomes preferable |
| Dashboard | Read-only API first; lightweight UI later | Keeps initial scope on correctness and research | Operator needs justify frontend work |
| Cloud | ECS/Fargate, RDS, S3, SQS, EventBridge, CloudWatch, Secrets Manager, Terraform | Managed primitives without Kubernetes | Scale/security/cost assessment indicates changes |
| Deployment | No AWS resources until explicit approval | Avoids cost and external side effects before readiness | Owner approves a concrete deployment plan |

## Provider evaluation: Kite Connect and Upstox

No provider is selected. An initial dated comparison is in [data architecture](data-architecture.md). Data integration will implement read-only market-data methods only. Paper execution uses our internal simulator and has no broker API dependency. Before choosing, verify historical depth/intervals and corrections, live feed protocol and limits, timestamps, corporate actions, symbol mapping, rate/subscription costs, account prerequisites, uptime/support, data retention and redistribution rights, permitted research/paper use, and credential/session controls. Do not implement or retain order submission capability.

## Cost approach

The current delivery target is local Docker Compose. No AWS resources, SDK integration or Terraform is needed for local milestones. AWS is deferred until the owner approves a deployment milestone. At that time, estimate costs from region, duty cycle, storage, request rates, logs, database size, backup retention and model/document volume. Likely drivers include always-on Fargate tasks, RDS uptime/size/backups, NAT egress, S3 requests/storage, CloudWatch ingestion/retention, SQS and hosted LLM calls. For local development, bound container memory and disable optional MLflow when unused.

## ADR process

For major changes, add an ADR with context, decision, alternatives, consequences, date and status. At minimum, record provider choice, bar cadence, initial universe, fee/slippage model, risk thresholds, database/queue changes, cloud region and any future execution boundary. Do not silently convert open questions into defaults.
