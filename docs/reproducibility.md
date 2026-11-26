# Reproducibility and artifacts

Python 3.12 and `uv.lock` pin the local dependency graph. Runtime uses Pydantic and the standard library. Local token checks use the `tokens` extra. The `datasetdict` extra installs the CPU data export dependencies. Halo training remains in the organizer’s approved image.

`prepare` records CodeGuard HEAD and working-tree status, Halo revision, base and tokenizer revisions, input and split SHA-256 values, split IDs, seed, effective project configuration, reference settings, Python/platform and generated artifact SHA-256 values. Asset checksums are included when used. Runs from a dirty checkout report `codeguard_dirty: true`. Commit a reviewed revision before using a manifest for a reproducible training or benchmark claim. Stored-response evaluation hashes the prediction bytes read for scoring and can record that hash alongside the report checksum. `validate-manifest` checks the schema. Compare a file checksum with the recorded value to verify actual bytes.

The curated corpus is the canonical source. Derived train and development outputs and optional HF DatasetDict are reproducible from the same bytes and configuration. Review decisions refer to the canonical content hash excluding the review itself. Publish provenance and licensing with approved artifacts according to the [official competition terms](https://whitecircle.com/halo/competition/terms).

## Gemma and Halo verification boundary

The pinned official Gemma text tokenizer and chat template render the local reference. The reference supervises the assistant header, JSON answer, and `<turn|>` and masks earlier roles and trailing material with `-100`. It asserts a single BOS and nonempty answer span. Reserved model-control markers in source or labels are rejected. The local implementation and official tokenizer assets can run without a model or GPU. [Pinned official assets](https://huggingface.co/google/gemma-4-26B-A4B-it/tree/4d7ae4984b7db7de8f8457170b3f1a419ee76d52)

The future [Halo collator integration check](../scripts/verify_halo_collator.py) compares the actual pinned Halo padded collator and official Transformers tokenizer against those reference IDs and labels on a padded batch. It is an opt-in check in the organizer image and has not been run in Phase 1. Check packed positions and per-document masking separately if packing is enabled later. No local result establishes GPU fit, packed Halo behavior, checkpoint reload, or model performance.
