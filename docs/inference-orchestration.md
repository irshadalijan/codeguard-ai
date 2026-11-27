# Development inference orchestration

The Phase 2A CLI runs a mock provider on human-approved complete development families. It plans requests in sorted record-ID order and freezes the prompt variant, input view, artifact identities, decoding settings, budgets and exact request roster. The roster binds each ID to its message digest. Each generation request contains system and user turns built from language, framework and the fields permitted by the selected view. The ID is used for transport and persistence. Ground truth, reviewer metadata, category labels, family IDs and source projects are excluded from the message construction.

| View | Available input |
| --- | --- |
| `full` | Source excerpts with file-relative coordinates and the application context |
| `code-only` | Source excerpts with file-relative coordinates |
| `context-only` | Application context |

`run.json` identifies a run. `outcomes.json` is atomically updated after each request and is the recovery journal. `predictions.jsonl` preserves the provider-returned strings for successful requests. `errors.jsonl` records budget failures and provider exception types without exception text. `completion.json` seals all four files. Reuse the same directory with identical inputs to resume. The local filesystem lock allows one writer. `--retry-errors` retries failed requests while keeping saved successes. An interruption between provider return and the atomic update may repeat that call, while each record ID has at most one persisted prediction. Store these directories under an ignored path.

The provider counts the rendered input before generation and reserves the entire output budget. The mock uses a byte-count proxy and its fixed response is for plumbing tests. A future Transformers adapter accepts an already loaded tokenizer and model with its optional adapter attached by the caller. It applies the runtime tokenizer's chat template, reserves `max_new_tokens`, and decodes the generated continuation with transport special tokens skipped. It currently supports deterministic decoding. The caller must verify the approved model class, effective precision, tokenizer and adapter revisions, device placement, generation defaults and actual Gemma template in the organizer environment. No checkpoint load, real generation or GPU run has been exercised in Phase 2A. [Transformers chat templates](https://huggingface.co/docs/transformers/main/en/chat_templating) · [Transformers generation API](https://huggingface.co/docs/transformers/main/en/main_classes/text_generation)

## Mock smoke test

```bash
uv run --locked codeguard infer-mock datasets/fixtures/pilot-v0.2.2.jsonl \
  --split-manifest configs/pilot-v0.2.2-split-v1.json \
  --prompt configs/prompt-task.json --view full --output "$WORK/mock-full"
```

Use a separate output directory for each prompt or view. `configs/prompt-baseline.json` and `configs/prompt-task.json` are starting candidates. Choosing the strong prompt on development and preregistering final A/B/C comparisons remain future experimental steps.

## Measured evidence contract

The future development workflow constructs an `InferenceIdentity` from the actual loaded runtime, plans the run with `plan_development_run`, and passes the injected provider and planned requests to `run_inference`. For adapter runs, include the adapter ID and immutable revision. Use a checkpoint SHA-256, or the digest of a verified shard inventory, to identify exact checkpoint contents. Record the effective engine version and decoding settings. Preserve inputs and runtime setup alongside the sealed files.

`evaluate-measured` validates the seal, exact dataset and split bytes, re-derived qualified roster and prompt digests. It requires a model-kind run with complete provenance and at least one saved response. Request errors stay in the evaluation denominator as missing predictions. The report and manifest must be inside a package root containing the run artifacts. Keep the raw prediction file for `verify-integrity --predictions`. The stored-response `evaluate` route marks user-provided files as unverified as model-performance evidence, including when they carry operator-supplied metadata. Mock run artifacts cannot enter the measured command. Hashes verify artifact consistency. Runtime identity and the origin of generated responses also depend on the recorded execution environment and operator evidence.

```bash
# Future authorized model run only. PACKAGE already contains a sealed model run.
uv run --locked codeguard evaluate-measured "$PILOT" --split-manifest "$SPLIT" \
  --run "$PACKAGE/run" --output "$PACKAGE/report.json" --manifest "$PACKAGE/manifest.json"
uv run --locked codeguard verify-integrity "$PACKAGE/manifest.json" \
  --dataset "evaluation=$PILOT" --dataset "frozen_split=$SPLIT" \
  --predictions "$PACKAGE/run/predictions.jsonl" --require-complete
```
