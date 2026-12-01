# Local development

Run commands from the repository root with Python 3.12 and uv:

```bash
uv sync --locked
make lint test validate benchmark-dry-run
```

The default tests are offline. To run the optional pinned-tokenizer test and export the pilot to a genuine Hugging Face DatasetDict:

```bash
uv sync --locked --extra tokens --extra datasetdict
uv run --locked --extra tokens --extra datasetdict codeguard fetch-tokenizer .cache/codeguard/gemma
CODEGUARD_GEMMA_ASSETS=.cache/codeguard/gemma uv run --locked --extra tokens --extra datasetdict pytest
uv run --locked --extra tokens --extra datasetdict codeguard prepare datasets/fixtures/pilot-v0.1.jsonl --allow-pending --datasetdict --assets .cache/codeguard/gemma --output datasets/processed/pilot-dry-run
uv run --locked codeguard validate-manifest datasets/processed/pilot-dry-run/manifest.json
```

Use a fresh output directory for repeated preparation. The optional fetch accepts only four digest-checked tokenizer/template metadata files totaling about 32.2 MB. It loads no model weights. The dry-run option permits pending pilot rows and marks its output unsuitable for training. A regular export requires approved records and tokenizer assets with a verified token budget. Set `--blind` to independently check a private holdout for overlap during preparation.

```bash
uv run --locked codeguard validate datasets/fixtures/pilot-v0.1.jsonl --report datasets/processed/pilot-audit.json --rejects datasets/processed/rejections.jsonl
uv run --locked codeguard review datasets/fixtures/pilot-v0.1.jsonl --output datasets/processed/review-queue.jsonl
```

After actual human review, apply explicit decisions as described in the [labeling guidelines](labeling-guidelines.md). For evaluated predictions, supply an approved development file and stored predictions to `codeguard evaluate`. Use `--bootstrap 500 --output REPORT --manifest MANIFEST` to retain the metrics and provenance.

The [Phase 1.1 review](../reports/phase-1.1-review.md#reproduce) has the v0.2 review, diagnostics, export and integrity commands.

The following command is for the future organizer-approved Halo environment, using the same pinned text assets and the organizer-approved Halo revision. It runs a collator check only.

```bash
PYTHONPATH=/path/to/codeguard-ai/src:/path/to/halo python /path/to/codeguard-ai/scripts/verify_halo_collator.py --halo-root /path/to/halo --halo-revision ORGANIZER_APPROVED_SHA --assets /path/to/pinned/text-assets
```

For the planned smoke test, verify the full frozen train JSONL and the separate reload requests by checksum. The CPU reference path and conditional runtime commands are in the [Halo smoke-test run card](planning/halo-smoke-run-card.md).

## Phase 2A commands

Use a fresh working directory. These checks use the existing CPU tooling and pinned text assets.

```bash
PILOT=datasets/fixtures/pilot-v0.2.2.jsonl
SPLIT=configs/pilot-v0.2.2-split-v1.json
WORK=$(mktemp -d)
uv run --locked codeguard review-batches "$PILOT" --notes configs/phase2a-review-notes.json --output "$WORK/reviews"
uv run --locked --extra tokens codeguard qualify "$PILOT" --split-manifest "$SPLIT" --assets .cache/codeguard/gemma --report "$WORK/qualification.json"
uv run --locked codeguard infer-mock "$PILOT" --split-manifest "$SPLIT" --prompt configs/prompt-task.json --output "$WORK/mock"
uv run --locked --extra tokens --extra datasetdict codeguard prepare "$PILOT" --split-manifest "$SPLIT" --complete-families --allow-pending --assets .cache/codeguard/gemma --datasetdict --output "$WORK/qualified-dry"
uv run --locked codeguard verify-integrity "$WORK/qualified-dry/manifest.json" --dataset "source=$PILOT" --require-complete
```

The dry export uses only approved complete families when `--complete-families` is set and is marked unsuitable for training. The curated status counts and actual readiness gates are in the [qualification report](../reports/dataset-qualification-report.md).

Use the [revised Phase 2A commands](../reports/automated-verification-report.md#local-reproduction) to run the label-free mock assessor, qualification and selective review. The main complete-family export now uses evidence-based admission. Add `--human-only` to reproduce the older qualification and export counts.
