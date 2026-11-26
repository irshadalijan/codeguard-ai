# Phase 1 implementation report

Phase 1 implements a local evidence pipeline for CodeGuard-Gemma and CodeGuard-Bench v0.1. CodeGuard-Gemma has not been trained. The intended BF16 attention-only LoRA on Gemma 4 26B-A4B remains a proposed competition run.

| Area | Delivered |
| --- | --- |
| Python foundation | Python 3.12 package, lockfile, CLI, structured events, Make targets and optional tokenizer and DatasetDict dependencies. |
| Data engineering | Strict schema, defensive fixture corpus, duplicate and provenance checks, attributed human review workflow, deterministic grouped train/dev split, checksum manifests and private overlap checks. |
| Gemma formatting | Halo `messages` export, optional DatasetDict, preassigned split settings and digest-checked official tokenizer assets. Local masking is an independent reference. |
| Evaluation | Stored-prediction interface, deterministic finding and status scoring, per-slice and family results, grouped bootstrap and a dry run that labels itself as a test. |
| Documentation | Dataset specification, labeling guidance, benchmark methodology, reproducibility, local commands and updated decisions. |

## Local verification

The full optional test suite ran on CPython 3.12 with **46 passing tests**, including the pinned official Gemma asset and DatasetDict checks. Ruff lint and format checks passed. Validation accepted 120 corpus rows. The dry-run pipeline produced 96 train and 24 development rows and validated its manifest. Two preparations in different output directories produced 14 byte-identical files each, including the manifest. The evaluator dry run exercised a valid response, malformed JSON, and an absent prediction without reporting model quality.

## Open gates

A human must review all 120 pilot drafts before they qualify for regular preparation or evaluation. A separately sourced private blind set must be approved, checked for overlap and sealed until model selection is frozen. Synthetic declarations and short application evidence packets limit the conclusions available from this pilot.

The actual Halo padded collator integration script is ready for the organizer-approved runtime. Packed collation, GPU fit, training, checkpoint reload and model comparisons remain unexecuted. The approved Halo version, model eligibility, GPU allocation and track conditions need confirmation. Phase 2 requires the project owner’s authorization. [Competition terms](https://whitecircle.com/halo/competition/terms)

See the [pilot audit](pilot-dataset-report.md), [local reproduction commands](../docs/local-development.md) and [benchmark protocol](../docs/benchmark-methodology.md).
