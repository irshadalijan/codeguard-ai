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
