# Phase 1.1 implementation review

The approved Phase 1 base is `6b260074a42acd99c7393f1d66f40f3c187657f2`. The v0.1 dataset remains byte-identical. v0.2 adds 162 pending records in 54 families, with 48 multi-file families and code-level evidence for candidate findings. The comparison against a well-prompted original Gemma remains prospective. [v0.1 audit](pilot-quality-audit.md) · [v0.2 report](pilot-v0.2-report.md)

| Finding | Resolution |
| --- | --- |
| v0.1 answers often follow directly from context prose | Preserve v0.1 as a development artifact. Hold family context constant in v0.2 and vary the controlling decision or availability of implementation evidence. |
| Overlapping whole-file predictions can score as findings | Retain lenient scoring and add independently matched strict grounding, line precision/recall/IoU, unsupported-evidence counts and clean failure and case-coverage metrics. |
| Validatable exports could exceed their token budget | Require approved rows and pinned assets in regular mode. Abort on unresolved provenance or over-budget input, write explicit exclusions, and mark pending-data dry runs as unsuitable for training. |
| Manifest validation did not rehash files | Verify package-relative artifacts, embedded datasets and explicit source/prediction references. Report partial coverage or failures. Reject unsafe paths. |
| Stored scores lacked actual inference identity | Add optional operator-supplied model/adapter, engine, prompt, decoding, dataset and checkpoint provenance, separate from planned training settings. |
| Review queue was difficult to inspect | Provide a local family-grouped worksheet and retain checksum-bound JSONL decisions. |
| Final comparison needed independent evidence | Specify the privately authored, human-reviewed final benchmark, a general regression suite, and a prospective replay ablation. No final records are included. |
| Every abstention excerpt had a parse error | Replace the broken excerpts with valid partial sources or resolvers with missing dependencies. Check every snippet with the same parser across labels. |
| Two protected controls did not fully establish their contracts | Restrict the sort map to its declared keys and validate the tile count as an integer in the permitted range. Clarify the kiosk identifier trust assumption and narrow the dashboard disclosure mapping. |
| Invalid prediction checksum metadata could be skipped | Validate declared checksums and build and validate the evaluation manifest before writing the matching score report. Hash the report's exact JSON encoding. |

Ruff and all **55 tests** passed with the optional tokenizer and DatasetDict dependencies. The suite includes exact, partial, broad, incorrect-file, overlapping, duplicate and missing evidence, export failures, review output, and missing, modified and unsafe artifacts. Two tokenizer-backed v0.2 dry-run exports in different directories with different hash seeds produced 15 byte-identical files each. Complete integrity verification passed against the original source file. The evaluator dry run exercised response handling with synthetic test inputs and produced no model measurements.

## Remaining gates

Reviewers must inspect every v0.2 family's applicability, narrow line evidence, CWE, severity and remediation. All labels are still pending. Realism beyond policy excerpts, residual length cues and transfer to real projects require independent evidence. Privately author, adjudicate and freeze final cases before attempting final scoring. Actual Halo collation, GPU fit, training, and base-versus-tuned inference remain unverified and require a separately authorized phase.

## Reproduce

Run from the repository root. Use a fresh export directory for subsequent runs.

```bash
uv sync --locked --extra tokens --extra datasetdict
uv run --locked --extra tokens --extra datasetdict codeguard fetch-tokenizer .cache/codeguard/gemma
uv run --locked ruff check .
uv run --locked ruff format --check .
CODEGUARD_GEMMA_ASSETS=.cache/codeguard/gemma uv run --locked --extra tokens --extra datasetdict pytest -q
```

```bash
PILOT=datasets/fixtures/pilot-v0.2.jsonl
WORK=datasets/processed/phase-1.1
uv run --locked codeguard validate "$PILOT" --report "$WORK/audit.json" --rejects "$WORK/input-rejects.jsonl"
uv run --locked codeguard diagnose "$PILOT" --report "$WORK/diagnostics.json"
uv run --locked codeguard review "$PILOT" --output "$WORK/review-queue.jsonl" --report "$WORK/review.md"
uv run --locked --extra tokens --extra datasetdict codeguard prepare "$PILOT" --allow-pending --assets .cache/codeguard/gemma --datasetdict --output "$WORK/dry" --rejects "$WORK/export-rejects.jsonl"
uv run --locked codeguard validate-manifest "$WORK/dry/manifest.json"
uv run --locked codeguard verify-integrity "$WORK/dry/manifest.json" --dataset "source=$PILOT" --require-complete
uv run --locked codeguard evaluate "$PILOT" --dry-run
```

For the optional syntax audit, install the pinned parser outside the project and pass its module directory. This parses all excerpts without resolving imports or running them.

```bash
FIXTURE_AUDIT=$(mktemp -d)
npm install --prefix "$FIXTURE_AUDIT" --ignore-scripts --no-audit --no-fund typescript@5.9.3
node scripts/check_fixture_syntax.cjs "$PILOT" "$FIXTURE_AUDIT/node_modules/typescript"
```

After actual human review, apply the checksum-bound decision file. Launch a regular export from that reviewed JSONL with the pinned assets, without `--allow-pending`, using the selected `--max-length`. [Labeling workflow](../docs/labeling-guidelines.md#review-workflow)
