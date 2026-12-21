# Repository guidance

## Project stage

Implementation is authorized incrementally, one roadmap milestone at a time. Complete and review the current milestone before beginning the next major milestone. Do not add broker execution integrations or cloud resources without a separate explicit approval.

## Non-negotiable safety boundaries

- Initial operation is research, backtesting, and paper trading only.
- No real-money order capability is permitted in the initial system, including hidden or dormant broker order code.
- All proposed orders must pass through the deterministic risk engine. LLM output is untrusted input and cannot bypass risk checks.
- Never commit provider credentials, tokens, or personal data.
- Model promotion requires explicit acceptance criteria and an auditable approval; training alone never promotes a model.

## Engineering expectations for future implementation

- Python, type hints, PEP 8, configuration-driven behaviour, and modular monolith boundaries.
- Preserve point-in-time correctness: no look-ahead, leakage, or survivorship bias in features, labels, universes, or evaluation.
- Use UTC timestamps internally, retain source timestamps/timezones, and model the NSE session calendar explicitly.
- Persist auditable decisions and use idempotency for paper orders and background jobs.
- Keep tests focused on domain invariants, data integrity, risk limits, and lifecycle transitions.

## Architecture references

- [Architecture](docs/architecture.md)
- [Implementation roadmap](docs/implementation-roadmap.md)
- [Data architecture](docs/data-architecture.md)
- [Model lifecycle](docs/model-lifecycle.md)
- [Security and risk](docs/security-and-risk.md)
- [Technology decisions](docs/technology-decisions.md)

Changes to these boundaries require a documented decision and project owner approval.
