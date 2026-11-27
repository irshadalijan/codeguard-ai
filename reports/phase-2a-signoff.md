# Phase 2A scoped sign-off

The project owner approved this scoped Phase 2A sign-off on 2026-11-27. The scope is the frozen, human-reviewed v0.2.11 pilot and its verified local train and development export. This supports a small first SFT experiment once runtime and training are separately authorized. Phase 2B remains on hold.

## Frozen scope

The [v0.2.11 snapshot](../datasets/fixtures/pilot-v0.2.11.jsonl) contains 162 project-owned, synthetic Apache-2.0 records across 54 complete families. The [pilot-v1 split manifest](../configs/pilot-v0.2.11-split-v1.json) binds all record IDs, review flags, content hashes and provenance to their existing family and project assignments. Both files are byte-for-byte copies of the reviewed local snapshot. Historical dataset versions and every existing split assignment were preserved.

| Review status | Train records (families) | Development records (families) | Total records (families) |
| --- | ---: | ---: | ---: |
| Human-approved and frozen | 72 (24) | 24 (8) | 96 (32) |
| Pending and excluded | 57 (19) | 9 (3) | 66 (22) |
| Full snapshot | 129 (43) | 33 (11) | 162 (54) |

All 96 approvals matched the reviewed content checksum and original attribution in the nine local approval files. Each frozen family contributes one `findings`, one `no_findings` and one `insufficient_context` record. The pending families retain their original labels and review status in the source snapshot and remain available for later review. The qualification policy for this freeze was `human_families`, so the export added zero records through automated admission.

| Category | Frozen train | Frozen development |
| --- | ---: | ---: |
| Access control | 3 | 3 |
| Authentication and JWT | 21 | 6 |
| Injection | 21 | 6 |
| Input validation | 6 | 3 |
| Secrets and configuration | 18 | 3 |
| Sensitive data exposure | 3 | 3 |

## Final quality spot-check

We selected six approved families, one per category, alternating between development and train in alphabetical category order. Within each category and split, selection used sorted family IDs and seed `3407`. The static check inspected all 18 siblings for the decisive control, the evidence line, the proposed severity and CWE, and the missing evidence in the abstention case. Across the sample, the evidence anchors were single lines, the business context was stable across siblings, and each abstention omitted the decisive control or setting. The existing approvals and labels were left intact.

| Family | Split | Evidence and scope |
| --- | --- | --- |
| Station locker | Development | `delegation.ts:35` returns a station-only match, while the controller dispatches the requested task after lookup of the authenticated operator's active grant. The protected sibling checks the task as well. The abstention omits the matcher. Medium CWE-863 fits the synthetic authorization decision. |
| Observatory relay | Train | `algorithm-selection.ts:17` selects the advertised algorithm and feeds the admission gate. The protected sibling pins the configured algorithm, and the abstention omits the selector. Medium CWE-347 is scoped to the policy for accepting a supplied, bound verifier result. Cryptographic verification itself is outside this fixture. |
| Rail schedule | Development | `sort-plan.ts:23` assigns request input the order-identifier role. The protected sibling applies the owned-key map and default. The abstention omits the planner. Medium CWE-89 describes the modeled SQL identifier boundary. The adapter captures origin and role, so the excerpt supports an unsafe planning decision and supplies no evidence of SQL execution. |
| Library renewals | Train | `renewal-input.ts:11` omits the upper bound on renewal IDs. The protected sibling enforces the stated range. The abstention depends on an omitted setting. Medium CWE-1284 is scoped to the batch validator surfaced by the review route. |
| Locker session | Development | `cookie-plan.ts:44` disables Secure in the production cookie plan. The protected sibling enables it. The abstention omits the deployment setting. Medium CWE-614 is scoped to configuration output, with header emission outside the excerpt. |
| Parcel tracking | Train | `public-projection.ts:21` includes an operations-only key in the public projection. The protected sibling selects the two public fields. The abstention omits the serializer implementation. Medium CWE-201 is scoped to the returned object under the stated audience contract. |

These anchors support the pilot labels within their stated synthetic contracts. The spot-check establishes sampled evidence quality. It leaves production behavior and unsampled labels outside its scope. In 24 of 32 frozen families, the abstention excerpts are shorter than both siblings, so length remains a possible shortcut. The development set has only eight families, with one family each in four categories. Use it for exploratory selection and keep performance claims for the separately authored and human-reviewed private benchmark. [Benchmark protocol](../docs/blind-benchmark-design.md)

## Export verification

- Validation accepted all 162 source records. All 155 near-duplicate pairs were within their own fixture families at the frozen `0.82` threshold. Family and source-project assignments matched v0.2.1, including all existing development assignments.
- The exported record JSONL files matched the exact approved roster in the frozen assignment. All 66 pending IDs appeared in quarantine and were absent from the export. A reload of the local Hugging Face DatasetDict returned only `train` and `validation`, with conversations matching the respective JSONL files exactly. The package sets `test_size: null` and `train_on_completions_only: true`.
- The pinned Gemma tokenizer and template checked all 96 conversations within the 2,048-token budget. Maximum lengths were 896 tokens for train and 925 for development. Completion masking was verified with the local reference implementation. The actual Halo collator remains to be tested.
- Two exports using `PYTHONHASHSEED=3` and `PYTHONHASHSEED=88` were byte-identical in the same environment. The integrity command verified all 15 package files and the source dataset reference, with zero failed or unverified checks. The run manifest records the Phase 1.1 base commit and a dirty worktree because the export was verified before the Phase 2A commit.
- All 82 Python tests passed with the pinned tokenizer assets. Ruff lint and formatting passed. TypeScript 5.9.3 parsed all 384 static excerpts. Fixture execution was outside the check.

| File | SHA-256 |
| --- | --- |
| Source snapshot `pilot-v0.2.11.jsonl` | `70c01a991b375fb99a369d323925fd0bcc517c846500bb7f55de3c0d2b7b315b` |
| Frozen assignment `pilot-v0.2.11-split-v1.json` | `c03fa9b59cbc0d207756e1945a69c5f836540ed0a703b3d2bd7cd96ae9d30004` |
| `train.records.jsonl` | `53fa59907261c35e8160e437046fec2b5e1bde983c77466b6b1aaf822395dda9` |
| `dev.records.jsonl` | `e76de7c92ea9a62762483ad84d3a1abb723c27b0fb1335bde787a049567696c5` |
| `train.messages.jsonl` | `f1e0d0194179f9f3b85d0b2cd2396638e4c202726df361d65375ae52db59038f` |
| `dev.messages.jsonl` | `4e2eca2675b771db76fb2fe03838894a6f94b38e39d761e990502c2e784acf7a` |

## Reproduce locally

Use the locked local environment and pinned text assets described in [local development](../docs/local-development.md). The copy produced for this sign-off is in the ignored `datasets/processed/phase-2a-freeze/pilot-v0.2.11` directory. Use a fresh directory to rebuild it.

```bash
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 TRANSFORMERS_OFFLINE=1
PILOT=datasets/fixtures/pilot-v0.2.11.jsonl
SPLIT=configs/pilot-v0.2.11-split-v1.json
ASSETS=.cache/codeguard/gemma
WORK=$(mktemp -d)

.venv/bin/codeguard qualify "$PILOT" --split-manifest "$SPLIT" \
  --human-only --assets "$ASSETS" --max-length 2048 --report "$WORK/qualification.json"
for SEED in 3 88; do
  PYTHONHASHSEED=$SEED .venv/bin/codeguard prepare "$PILOT" --split-manifest "$SPLIT" \
    --complete-families --human-only --max-length 2048 --assets "$ASSETS" \
    --datasetdict --output "$WORK/pilot-$SEED"
done
diff -qr "$WORK/pilot-3" "$WORK/pilot-88"
.venv/bin/codeguard verify-integrity "$WORK/pilot-3/manifest.json" \
  --dataset "source=$PILOT" --require-complete
shasum -a 256 "$PILOT" "$SPLIT" "$WORK/pilot-3/"*.jsonl
CODEGUARD_GEMMA_ASSETS="$ASSETS" .venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

## Sign-off boundary

The sign-off covers local engineering and the frozen pilot package. The 22 pending families are deferred outside this scope. The nine-record assessor reference seed remains a workflow check, with broader independent calibration outstanding. Real inference, model performance, Halo collation, GPU fit, checkpoint reload and the private final benchmark remain unverified. CodeGuard-Gemma remains untrained. [Assessment limitations](../docs/automated-verification.md#reference-set-and-calibration) · [Runtime plan](../docs/planning/implementation-roadmap.md#competition-gpu-smoke-test)
