# Phase 2B scoped sign-off

The project owner approved this scoped Phase 2B sign-off on 2026-11-29. The owner approved all 33 Batch 03 and 04 records as reviewed in [pilot v0.2.17](../datasets/fixtures/pilot-v0.2.17.jsonl). The checkout records those approvals in [pilot v0.2.18](../datasets/fixtures/pilot-v0.2.18.jsonl) with its [pilot-v1 split manifest](../configs/pilot-v0.2.18-split-v1.json). This sign-off covers the reviewed synthetic pilot and its verified local data export.

## Corpus and review

| Qualified scope | Train | Development | Total |
| --- | ---: | ---: | ---: |
| Human-approved records | 129 | 33 | 162 |
| Complete contrastive families | 43 | 11 | 54 |
| Pending or rejected records | 0 | 0 | 0 |

Phase 2B added enforcement evidence and qualified the 66 records that were pending at the Phase 2A freeze. Each family has one `findings`, one `no_findings`, and one `insufficient_context` sibling. The 162 approvals matched the reviewed content and original attribution in 12 local decision files. v0.2.18 changes only the human-review metadata for the final 33 records relative to v0.2.17. All records are project-owned synthetic Apache-2.0 fixtures. The final export uses `human_families`.

| Category | Train records | Development records |
| --- | ---: | ---: |
| Access control | 21 | 6 |
| Authentication and JWT | 21 | 6 |
| Injection | 21 | 6 |
| Input validation | 21 | 6 |
| Secrets and configuration | 21 | 6 |
| Sensitive data exposure | 24 | 3 |

All record, family, and source-project split assignments match the v0.2.11 freeze. The validator found 159 near-duplicate pairs at the frozen `0.82` threshold, all within the same fixture family. v0.2.11 and its paired split manifest remain byte-identical to the Phase 2A freeze used to prepare the smoke-test inputs. [Phase 2A sign-off](phase-2a-signoff.md)

## Export verification

- The record JSONL files match the exact frozen approved roster. Reloading the local Hugging Face DatasetDict produced only `train` and `validation`. Its conversations matched the respective message JSONL files exactly. The package sets `test_size: null` and `train_on_completions_only: true`.
- All 162 conversations fit the 2,048-token budget with the pinned Gemma assets. The maximum was 896 train tokens and 925 development tokens. Local reference masking passed. The actual Halo collator remains a runtime check.
- Two local rebuilds using `PYTHONHASHSEED=3` and `88` were byte-identical in the same environment. The integrity command verified the source dataset and all 15 package files. The package ships the exact paired split manifest.
- All 82 Python tests passed with the pinned tokenizer assets. Ruff lint and format checks passed. TypeScript 5.9.3 statically parsed all 390 excerpts.

| Artifact | SHA-256 |
| --- | --- |
| `pilot-v0.2.18.jsonl` | `25d24060ca3d673f9697adee819a259ece73d4b4035c5c7c5c02c9bf5ce2b0c8` |
| `pilot-v0.2.18-split-v1.json` | `040f14c1f6d494b492673750b88be5a611c09bcc45c069824b085b1f71b52b4d` |
| `train.records.jsonl` | `b37cc43b49c1f697adbcb4d17371cf53280149d96cade7b4783e1e5f83eff74d` |
| `dev.records.jsonl` | `aa0e6c7486bc4c11977a4b8703421272e362ccce596f4a9016dbdb977219d603` |
| `train.messages.jsonl` | `6461cfd33582bb261f30a669c4caad670d0ab59d839bb738758a55172b5dcadb` |
| `dev.messages.jsonl` | `815059c1a5360991d5260d85aa769867999396fc6c188afa714c21feebfc0799` |

## Local reproduction

Use the locked environment and pinned text assets. The verified local export is in the ignored `datasets/processed/phase-2b/pilot-v0.2.18/export` directory. The commands below rebuild into a fresh directory. [Local development](../docs/local-development.md)

```bash
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 TRANSFORMERS_OFFLINE=1
PILOT=datasets/fixtures/pilot-v0.2.18.jsonl
SPLIT=configs/pilot-v0.2.18-split-v1.json
ASSETS=.cache/codeguard/gemma
WORK=$(mktemp -d)

for SEED in 3 88; do
  PYTHONHASHSEED=$SEED .venv/bin/codeguard prepare "$PILOT" \
    --split-manifest "$SPLIT" --complete-families --human-only \
    --assets "$ASSETS" --max-length 2048 --datasetdict --output "$WORK/pilot-$SEED"
done
diff -qr "$WORK/pilot-3" "$WORK/pilot-88"
.venv/bin/codeguard verify-integrity "$WORK/pilot-3/manifest.json" \
  --dataset "source=$PILOT" --require-complete
cmp "$SPLIT" "$WORK/pilot-3/frozen-split.json"
CODEGUARD_GEMMA_ASSETS="$ASSETS" .venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

## Sign-off boundary

All pilot reviews and local export checks are complete. The 11 development families support exploratory model selection. Shorter excerpts remain a possible shortcut for abstention in 43 of 54 families. An independently authored and human-reviewed private benchmark remains required for final evaluation. The separately authorized five-step smoke test still uses the frozen v0.2.11 pilot and requires organizer access and quota. GPU fit, actual Halo collation, checkpoint reload, and model performance remain unverified. [Blind benchmark design](../docs/blind-benchmark-design.md) · [Smoke-test plan](../docs/planning/implementation-roadmap.md#competition-gpu-smoke-test)
