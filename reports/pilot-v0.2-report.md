# Pilot v0.2 dataset report

The [v0.2 corpus](../datasets/fixtures/pilot-v0.2.jsonl) contains 162 records in 54 contrastive families. The authoring pass stopped at 90% of the 180-record target to prioritize business contracts, observable control changes and reviewable evidence. All cases are original synthetic TypeScript under Apache 2.0. They are static excerpts and policy previews. They contain no live targets, credentials, executable attack payloads or deployment harness.

| Measure | v0.1 | v0.2 |
| --- | ---: | ---: |
| Records | 120 | 162 |
| Families and distinct source projects | 40 | 54 |
| Findings / no findings / insufficient context | 40 / 40 / 40 | 54 / 54 / 54 |
| Families multi-file in all three siblings | 6 | 48 |
| Records with multiple findings | 0 | 4 |
| Families with identical prose context across siblings | 0 | 54 |
| Median code lines, finding and protected rows | 3 | 15.5 |
| Pending / approved / rejected labels | 120 / 0 / 0 | 162 / 0 / 0 |

Each security category has nine families and 27 records in v0.2. Framework distribution is NestJS 90, Node.js 36, Express 18 and Fastify 18. Positive rows locate a returned setting, predicate, projection, or other decision instead of a declaration about what a downstream component might do. Protected cases change that behavior while retaining the business context. The multi-file cases include a companion that consumes the reviewed function or class. Four positive records carry two distinct findings. The corpus remains a set of draft labels that require human review.

## Validation and token audit

Validation found zero malformed rows and zero exact duplicates. All 147 near matches were within families. No flagged pair crossed train and development. A combined clone scan found zero v0.1-to-v0.2 near matches at the configured threshold. The split preserves all project and family groups and includes 43 train families and 11 development families. TypeScript 5.9.3 parsed all 306 supplied snippets, including the 54 incomplete cases. The syntax check did not resolve dependencies or test runtime behavior.

| Split | Records | Minimum | Median | P95 | Maximum | Over 2,048 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | 129 | 278 | 433 | 524 | 568 | 0 |
| Development | 33 | 285 | 431 | 520 | 569 | 0 |

Lengths use the pinned official Gemma tokenizer and independent completion-mask reference. This pending-data dry run produced no training-ready package and no model measurements.

The static diagnostic at support ≥3 and purity ≥0.80 found one correlated context trigram in v0.1 and zero in v0.2. It flagged zero file/symbol names in either corpus and no repeated normalized answer sentences or four-word openings at the same support. The 54 repeated v0.2 contexts are one per family, with equal representation of all three labels. The publication review removed a parser-error shortcut that had identified all 54 abstention cases. Fourteen now show a complete implementation that depends on an omitted policy. The other 40 provide complete declarations or companion files without the decisive implementation. Shorter excerpts remain a cue, with a median of 12 code lines versus 15.5 for complete cases. Policy-preview structure and limited application paths still constrain transfer. The planned code-only, context-only and full-context comparisons have not been run. [Benchmark methodology](../docs/benchmark-methodology.md#planned-shortcut-ablations)

SHA-256 of the canonical v0.2 JSONL is `cce72845d45cb4b46e20c425fb7215d31f7c82e2983e8c1158b9ea1a3fba76bc`. Reproduce the numbers and worksheet using the [Phase 1.1 review commands](phase-1.1-review.md#reproduce).
