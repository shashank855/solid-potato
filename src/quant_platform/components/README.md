# Component package boundaries

Each package owns its domain types and implementation. A component can be used by other components only through its public application interfaces. Packages remain in one Python process and one API/worker image until scaling evidence justifies extraction.

| Package | Owns |
|---|---|
| `market_data` | provider-neutral ports, source adapters, normalization and quality checks |
| `feature_engineering` | point-in-time feature definitions and transformations |
| `regime_detection` | regime methods and snapshots |
| `quant_ml` | prediction interfaces, inference and prediction records |
| `llm_intelligence` | document retrieval and structured LLM extraction |
| `strategy` | independently configured signal generators |
| `decision` | signal combination and no-trade decisions |
| `risk` | deterministic proposal validation and risk outcomes |
| `paper_execution` | simulated order/fill lifecycle only |
| `portfolio` | cash, positions, ledger and performance attribution |
| `backtesting` | historical event simulation and walk-forward evaluation |
| `model_lifecycle` | training runs, candidate evaluation and controlled promotion |
| `drift_monitoring` | distribution, calibration and performance monitoring |
| `api` | HTTP transport and dependency wiring, without domain ownership |

Cross-cutting environment settings, DB engine/session setup and logging live in `quant_platform.shared`. Do not put domain logic there. Tests mirror component ownership under `tests/components/<component>/`.
