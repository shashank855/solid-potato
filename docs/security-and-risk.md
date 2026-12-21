# Security and risk controls

## Safety scope

Initial system supports historical research and paper trading only. It must have no credentials, code path, endpoint or network permission that can submit real-money orders. Provider adapters are read-only. Paper execution is a deterministic simulator with separately named interfaces and state. Any future real-money capability is a separate project milestone requiring explicit approval, new threat model, controls and testing.

## Trust boundaries

```mermaid
flowchart LR
  External[Market/news providers and LLM: untrusted] --> Ingest[Validation and provenance boundary]
  Ingest --> Domain[Research and strategy modules]
  Domain --> Proposal[Trade proposal: non-authoritative]
  Proposal --> Risk[Deterministic risk engine]
  Risk -->|approved only| Paper[Paper simulator]
  Risk --> Audit[(Audit log)]
  Paper --> Audit
  Secrets[Local environment / future Secrets Manager] --> Adapters[Read-only provider adapters]
```

LLM output, news text, provider data and strategy output are untrusted. Typed schema validation is not proof of truth. Preserve provenance and uncertainty. Prompt injection must not grant tool access, disclose secrets or alter risk policy. LLMs do not call trading or risk mutation tools.

## Risk engine invariants

Every proposal is evaluated against current, sufficiently fresh market and portfolio snapshots. Checks run centrally and return explicit pass/fail evidence. At minimum:

- Maximum notional/quantity per position and per order.
- Maximum gross/net portfolio exposure and concentration by issuer/sector.
- Maximum daily loss and maximum peak-to-trough drawdown; breach blocks new risk and raises an alert.
- Position sizing based on configured risk budget and stop distance, with tick/lot rounding and hard caps.
- Stop-loss/exit policies are explicit; stops are not guaranteed prices and gaps/slippage can exceed them.
- Duplicate proposal/order detection by idempotency key and active-order constraints.
- Stale/missing/corrupt data protection with instrument-specific age limits.
- Exchange calendar/session restrictions and explicit handling of auction/holiday/special sessions.
- Paper-mode enforcement, strategy allowlist, product/side restrictions and kill switch.
- Price collars, liquidity/participation caps and order expiry.

Risk settings are versioned and persisted with every decision. On uncertainty or unavailable risk dependencies, fail closed: no new order. Kill switch prevents new orders and can request cancellation of open simulated orders; it does not pretend to liquidate at a guaranteed price. Exit-only behavior, if allowed, is separately defined and audited. Risk calculations should use conservative prices/fees and reconcile ledger/equity before accepting new exposure.

## Paper execution requirements

The simulator consumes only approved, unexpired decisions and deduplicates by client key. It persists order state before processing. Lifecycle includes `accepted`, `partially_filled`, `filled`, `cancel_pending`, `cancelled`, `rejected`, `expired`; allowed transitions are explicit. Fills can be partial, delayed, rejected, or absent. Simulate spread, slippage, brokerage, exchange charges, taxes and other statutory charges under a versioned fee schedule; report all components. Liquidity constraints cap fills; do not use a favorable requested price by default. Use a conservative OHLC execution ordering rule, and disclose limitations. Replaying a job cannot duplicate fills.

Paper equity/positions are ledger-derived and reconcilable. Corrections are compensating entries, not destructive history edits. Separate strategies/accounts if attribution requires it.

## Credentials and application security

- Keep secrets outside source and images; use environment injection locally, never checked-in `.env` values.
- Apply least privilege and separate provider data credentials from any future execution credentials (none in this phase).
- Redact credentials, tokens, personal data and full sensitive document content from logs.
- Bind local API to loopback by default. Require authentication/authorization before non-local exposure; use TLS at the edge.
- Validate request sizes/types, rate limit expensive jobs, and protect state-changing endpoints with authorization and idempotency.
- Pin/review dependencies and scan secrets/dependencies in CI when implementation begins.
- Back up database/artifacts; define retention and restore tests before cloud deployment.

## Audit and reliability

Record actor/service, input identifiers and as-of times, relevant config/model/strategy versions, risk checks, decision reasons, order/fill transitions, correlation IDs and timestamps. Audit logs are append-only to application roles. Health endpoints expose status only. Use graceful shutdown and bounded retries. A restart must reconcile jobs/outbox/order state before processing new instructions.

## Operational response

Alerts cover stale feed, repeated provider failures, quality gate failure, missed jobs, DB saturation, simulator reconciliation mismatch, risk-limit breach, unusual fill/slippage, drift, artifact mismatch and kill switch state. Every alert has severity, owner action, and resolution record. Paper results are not evidence of live profitability or execution readiness.
