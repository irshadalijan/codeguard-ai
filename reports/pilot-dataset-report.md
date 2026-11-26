# Pilot dataset audit

CodeGuard-Bench v0.1 public development pilot, audited November 26, 2026. The canonical [JSONL](../datasets/fixtures/pilot-v0.1.jsonl) contains **120 schema-valid draft records in 40 contrastive families**. Every family has one finding, one protected or benign case, and one case with insufficient context. There are 40 synthetic source project IDs and 18 records with more than one file. Public record IDs are opaque.

| Category | Families | Findings | No findings | Insufficient context | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Authentication and JWT | 7 | 7 | 7 | 7 | 21 |
| Access control | 7 | 7 | 7 | 7 | 21 |
| Injection | 7 | 7 | 7 | 7 | 21 |
| Input validation | 7 | 7 | 7 | 7 | 21 |
| Sensitive data exposure | 6 | 6 | 6 | 6 | 18 |
| Secrets and configuration | 6 | 6 | 6 | 6 | 18 |
| **Total** | **40** | **40** | **40** | **40** | **120** |

All records are project-owned synthetic TypeScript under Apache 2.0. Framework counts are NestJS 36, Express 33, Fastify 27, and Node.js 24. There are no real-world vulnerability records or blind test examples. **Human review** is pending for 120, approved for zero, and rejected for zero. Automated validation found zero rejected rows and zero exact duplicates.

The 40 abstention cases each identify one missing-context item. These include runtime token verification, router or tenant policies, query binding and encoding, active input bounds, serializer and logging policies, and deployment configuration. Most contrastive siblings share code and use different application context. A few protected siblings also change the static snippet. The short, synthetic evidence packets make this a development corpus and leave real-repository transfer unmeasured.

## Duplicate and token audit

At lexical shingle Jaccard threshold 0.82, including the individual snippet check for multi-file records, the validator found 112 near-duplicate pairs. All were within a fixture family, with zero cross-family pairs. These were retained with their family. Seed 3407 produced disjoint train and development splits, including separate source projects.

| Split | Families | Records | Minimum tokens | Median | P95 | Maximum | Over 2,048 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | 32 | 96 | 228 | 265 | 366 | 384 | 0 |
| Development | 8 | 24 | 228 | 255 | 339 | 342 | 0 |

Counts use the pinned official tokenizer and fully rendered conversations with reference labels. The DatasetDict was written and reopened locally with only train and validation. These are data measurements. No actual Halo collator or model inference produced them.

Dataset SHA-256 is `cbe5e0c1869a6f86d284ad9cf1f1032fcb2be37351d193d797da017fc78dfe96`. Reproduce the category, review, duplicate and token stats with the commands in [local development](../docs/local-development.md).
