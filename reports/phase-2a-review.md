# Phase 2A implementation and review readiness

The local engineering work is ready for review. Human adjudication, fit and runtime gates remain open. The baseline is the approved Phase 1.1 commit `772decded65e4835cc2fca50b0753395633bfdaf`. v0.2.2 preserves all 21 approvals from v0.2.1 and changes eight pending record contents. It adds the synthetic sink and redaction excerpts for six rows and revises two deprecated CWE mappings. The previous snapshots remain intact.

## Owner review

Generate the local worksheets with the [review-batches command](../docs/local-development.md#phase-2a-commands). Eight batches cover 47 pending families. Batch 01 contains the five unresolved families and Rail schedule, an injection family. The next batches prioritize the remaining injection families, authentication, then configuration. Further groups cover the other categories. Each worksheet contains the business context, numbered excerpts, proposed labels, defensible remediation, scoped assumptions, recommendations and checksum-bound review IDs. These recommendations are preparatory and leave every pending label untouched.

| Batch 01 family | Proposed disposition for the finding and protected siblings |
| --- | --- |
| Commissary audit | Review for approval under the declared synthetic collector contract. The sink captures the selected LF frame and shows whether the reason is JSON-encoded or carried verbatim. CWE-117 remains a draft medium finding. |
| Bike diagnostics | Review for approval under the synthetic operator and restricted-record roles. The sink serializes the effective field projection. Both medium CWE-532 findings have separate decision lines. |
| Greenhouse tablet | Revise the pair with evidence from the settings mutation gate. The code establishes the arithmetic mismatch, while the excerpt is a review-time predicate for one operation. CWE stays unassigned. |
| Orchard shift | Revise the pair with the shift approval caller and agreed boundary semantics. The ten-minute overrun is visible at `session-clock.ts:33`. CWE is unassigned because the shown check limits an operation. |
| Studio workshop | Revise the pair with the dispatcher and session-store effect. The plan at `logout-plan.ts:25` retains the server session. If the store executes the plan, CWE-1464 fits this medium invalidation finding. |
| Rail schedule | Revise the pair with static evidence that the planner uses a fixed identifier policy at its consumer boundary. Validate the allowlist against missing and inherited keys. |

For the abstention siblings, the worksheet identifies the missing decision that a reviewer should confirm is decisive. The sink fixtures remain static and synthetic. They include no live writer or payload. MITRE deprecated CWE-613. Its replacement CWE-1463 concerns actual session timeout. CWE-1464 covers improper invalidation. [CWE-613](https://cwe.mitre.org/data/definitions/613.html) · [CWE-1463](https://cwe.mitre.org/data/definitions/1463.html) · [CWE-1464](https://cwe.mitre.org/data/definitions/1464.html) · [CWE-117](https://cwe.mitre.org/data/definitions/117.html) · [CWE-532](https://cwe.mitre.org/data/definitions/532.html)

## Implemented workflow

- Main contrastive qualification excludes pending, rejected, partially approved and incomplete families. Legacy individual-record workflows remain available. [Dataset specification](../docs/dataset-specification.md)
- Dataset and provenance digests bind frozen v1 assignment. Extension preserves historical records, rejects cross-split links, and requires changed approved content to return to pending first. [Split management](../docs/split-management.md)
- Inference requests use sorted IDs, frozen prompts and token budgets. Local mock checks exercise three views, resumed execution, failure retry and sealed outputs. Official measured reports require verified provenance and roster with complete artifacts. No actual model generation or model quality measurements occurred. [Inference orchestration](../docs/inference-orchestration.md)
- Private benchmark operations now specify custodians, independent adjudication, local overlap screening, checksums and explicit release authorization. No final benchmark data were created or inspected. [Private benchmark](../docs/blind-benchmark-design.md)
- The proposed Phase 2B plan ties small expansion batches to actual review capacity, diversity and coverage. [Expansion plan](../docs/planning/phase-2-expansion-plan.md)

## Readiness decision

Continue local human review. Hold Phase 2B and SFT pending review of the first batch, owner approval of a coverage-driven expansion scope, and separate runtime authorization. Zero approved injection families and three independent development families leave the current corpus suitable for local plumbing checks. Before any model-quality claim, confirm the organizer-approved model revision and adapter, compute allocation, deployment stack, Halo collation, generation template, checkpoint reload and independent holdout freeze. [Qualification results](dataset-qualification-report.md) · [Reproduction commands](../docs/local-development.md#phase-2a-commands)

## Local verification

The locked Python environment passed 71 tests, including extension without historical movement, cross-split bridge rejection, stale approval rejection, journal recovery, budget checks, and rejection of incomplete or mock measured provenance. Ruff lint and format checks passed. The 162-record corpus validated, and TypeScript parsed 315 excerpts. The complete-family DatasetDict dry run contained 12 train and nine validation rows. Two independent exports were byte-identical across hash seeds and passed artifact integrity verification. The three mock views each processed all nine qualified development records. These are local engineering checks.

## Files

- New corpus and configuration under `datasets/fixtures/pilot-v0.2.2.jsonl` and `configs/`, including two frozen split manifests, the review priority and evidence notes, and two candidate prompts.
- New code in `data/frozen_splits.py`, `data/qualification.py`, `evaluation/orchestration.py` and `schemas/inference.py` under `src/codeguard/`. The CLI, validation, split, review, export, providers and manifest modules were updated in place. Regression coverage is in `tests/test_phase2a.py`.
- New [split instructions](../docs/split-management.md), [inference setup](../docs/inference-orchestration.md), [expansion plan](../docs/planning/phase-2-expansion-plan.md) and [qualification report](dataset-qualification-report.md). Project instructions, the README, dataset and benchmark standards, local development, reproducibility, private evaluation procedures and planning logs were updated.

This report preserves the initial Phase 2A implementation snapshot. The [revised verification report](automated-verification-report.md) describes the current admission policy and open gates.
