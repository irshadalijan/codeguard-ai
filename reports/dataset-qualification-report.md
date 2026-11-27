# Pilot v0.2.2 dataset qualification

Phase 2A local analysis of the [candidate snapshot](../datasets/fixtures/pilot-v0.2.2.jsonl) and [frozen assignment](../configs/pilot-v0.2.2-split-v1.json). Its SHA-256 is `1058466b4e7e3903ec6ad80fecb2fe41e247fc2196fbb2c4cdc8fe3b2b15c725`. The split file SHA-256 is `0fea0694e9bb4eb042f685a66e489de9ac69b6434d763354f676469abd718469`.

## Review and coverage

All 162 rows pass schema and exact-duplicate validation. They are Apache-2.0 project-owned synthetic TypeScript fixtures. All 54 families provide the three statuses, with one row per status. Seven families and 21 rows qualify. The individually approved count is also 21 because there are no partial approvals. The 47 remaining families have 141 pending rows and zero rejections. The pending values are draft classifications.

| Category | Total | Approved train | Approved dev | Pending |
| --- | ---: | ---: | ---: | ---: |
| Access control | 27 | 3 | 3 | 21 |
| Authentication and JWT | 27 | 3 | 0 | 24 |
| Injection | 27 | 0 | 0 | 27 |
| Input validation | 27 | 3 | 3 | 21 |
| Secrets and configuration | 27 | 0 | 3 | 24 |
| Sensitive data exposure | 27 | 3 | 0 | 24 |
| **Total** | **162** | **12** | **9** | **141** |

The full frozen split remains 129 train and 33 development. The qualified train and development subsets have four and three families, respectively. Approved and pending records are status-balanced within their subsets. Approved coverage has no Fastify records or approved injection cases. The raw corpus category balance therefore overstates the breadth available for training and evaluation.

## Evidence and shortcut checks

| Check | Approved | Pending |
| --- | --- | --- |
| One-line finding anchors | 8 of 8 | 50 of 50 |
| Median code lines, findings / no findings / abstention | 16 / 16 / 15 | 17 / 17 / 12 |
| Abstention shorter than both siblings | 5 of 7 families | 38 of 47 families |
| Pinned Gemma conversation token range | 285–925 | 278–787 |
| Median / p95 conversation tokens | 476 / 840 | 435 / 547 |
| Over the 2,048-token reference budget | 0 | 0 |
| Flagged near pairs within review subset | 18 | 132 |

All 150 flagged near pairs were within families and splits at Jaccard 0.82. No pair crossed the review subsets. Neither subset flagged a context trigram or a file/symbol name at support of at least three and purity of at least 0.80. Neither flagged repeated normalized answer sentences at that support. The diagnostics also found context repeated across the siblings, as expected by construction. The approved sample is small, and the static thresholds can miss cues. Narrow one-line locations establish alignment to supplied code. They still require a reviewer to confirm the consumer, control reachability and proposed impact.

Length is a plausible abstention cue. Preserve genuine omissions. Test a simple length-only baseline and paired code-only, context-only, and full-input views on development after authorization, and track family-level changes in grounding and abstention. Avoid filling omitted decisions solely to equalize lengths. [Shortcut ablations](../docs/benchmark-methodology.md#planned-shortcut-ablations)

The token checks use the pinned Gemma tokenizer and independent reference masks. They establish a local budget for the current excerpts. Halo collation and checkpoint behavior remain unverified. The qualified subset is too small for a credible model-quality claim. [Reproduction commands](../docs/local-development.md#phase-2a-commands)

This report describes the original human-only Phase 2A audit. The [revised verification report](automated-verification-report.md) adds the automatically qualified family and selective review workload.
