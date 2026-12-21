# Model lifecycle

## States and controls

```mermaid
stateDiagram-v2
  [*] --> DatasetReady
  DatasetReady --> Training
  Training --> Candidate: artifacts and metrics recorded
  Training --> Failed
  Candidate --> OfflineEvaluated
  OfflineEvaluated --> Rejected
  OfflineEvaluated --> PaperValidation
  PaperValidation --> Rejected
  PaperValidation --> ApprovedForPromotion: all gates passed + explicit approval
  ApprovedForPromotion --> Active
  Active --> RolledBack: monitored failure / approved rollback
  Active --> Archived
  RolledBack --> Active: prior approved version restored
```

Training produces candidates only. An active model pointer changes through an auditable promotion operation after predefined gates and an explicit owner approval. The preceding artifact and config remain available for rollback. Paper validation cannot silently activate a model.

## Reproducible training record

Each run captures: model name and task/target horizon; immutable dataset manifest and checksum; universe membership snapshot; source and adjustment policy; feature set/version/code hash; label construction and costs; chronological train/validation/test boundaries; purging/embargo; random seed; hyperparameters; Python/dependency versions; code commit; hardware/runtime; metrics with uncertainty; artifact checksum; MLflow run and model version; reviewer/approval; and limitations.

MLflow is the experiment and artifact metadata layer. PostgreSQL owns the platform's model state and promotion audit. S3/local object storage owns artifact bytes. Registry transitions are synchronized and reconciliation is required after partial failures.

## Dataset and evaluation protocol

1. Freeze point-in-time source batches, universe membership, labels, and feature versions into a manifest.
2. Use chronological train, validation and held-out test partitions; do not repeatedly tune on the final test set.
3. Use rolling/expanding walk-forward folds with purge/embargo where target horizons overlap.
4. Fit every preprocessing step inside each training fold.
5. Compare with simple baselines and an appropriate benchmark (NIFTY 50 where relevant), both before and after costs.
6. Evaluate prediction quality (calibration, log loss/Brier/AUC as suitable), returns, turnover, drawdown, exposure, capacity/liquidity assumptions and stability across regimes.
7. Paper validate using only information available at decision time and measure live prediction calibration and simulated execution effects.

Do not optimize a single metric. Thresholds must be declared before candidate evaluation and include minimum sample/coverage, calibration bounds, max drawdown/turnover, cost-adjusted performance, regime/fold robustness and data-quality requirements. Threshold values remain an owner decision before a model is eligible for promotion.

## Promotion and rollback

Promotion requires all gates pass, artifact/data lineage complete, model card/limitations reviewed, no unresolved data-quality blocker, and an explicit approval event with actor, time, rationale, previous/current version and config. Use an atomic active-version pointer update. Canary behavior in this paper-only phase can compare shadow predictions before a paper session adopts a version. Retain the prior known-good version and configuration.

Rollback triggers may include data/schema mismatch, calibration breach, unexpected prediction distribution, material performance deterioration, artifact corruption or operational failure. The system may raise an alert and recommend rollback; automatic candidate promotion is prohibited. A rollback itself is audited and should be approved unless a previously approved emergency policy specifically allows it in paper mode.

## Monitoring

Track input feature distributions, missingness, out-of-range values, prediction distributions, calibration by horizon/regime, realized outcome delay, strategy performance, turnover, costs, drawdown and regime mix. Use suitable distribution metrics with sample-size guards; alert thresholds need backtesting to control false alarms. Distinguish covariate drift from degraded predictive performance. Drift initiates investigation/evaluation, not automatic retraining or promotion.

## LLM and non-ML versioning

Version prompts, schemas, retrieval/index snapshot, document source set, provider/model, decoding parameters and evaluation examples. Score extraction fidelity, citation correctness, abstention and robustness. Changes to LLM model/provider are candidates subject to evaluation; outputs remain advisory and cannot create risk approval.
