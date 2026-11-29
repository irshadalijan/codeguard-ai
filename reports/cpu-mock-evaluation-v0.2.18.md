# CPU-only evaluation rehearsal for pilot v0.2.18

On 2026-11-29, the existing mock CLI exercised both candidate prompts and all three views on the same 33 approved development records in 11 complete families. The run used the frozen v0.2.18 split and verified the local export before scoring. All six runs completed. [Phase 2B sign-off](phase-2b-signoff.md)

| Prompt | View | Verified requests | Maximum input bytes used by mock | Maximum reference Gemma input tokens |
| --- | --- | ---: | ---: | ---: |
| `baseline-v1` | Full | 33 | 2,632 | 725 |
| `baseline-v1` | Code-only | 33 | 2,290 | 661 |
| `baseline-v1` | Context-only | 33 | 578 | 121 |
| `task-candidate-v1` | Full | 33 | 3,123 | 827 |
| `task-candidate-v1` | Code-only | 33 | 2,781 | 763 |
| `task-candidate-v1` | Context-only | 33 | 1,069 | 223 |

The mock used a 4,096-unit context budget and a 256-unit output reserve. Its input counter is a UTF-8 byte proxy. The separate token counts use the pinned template and tokenizer with a generation prompt. All requests fit under both checks. The six runs used sorted, identical record IDs and distinct hashes for the request messages. The mock produced zero provider errors.

## Request and artifact checks

- Captured the actual provider input for all 198 requests. Each contained two messages. The system content matched the selected prompt, and the user payload matched the exact source fields allowed for its view. The allowed fields were language and framework, with code excerpts and application context added according to the view. Gold labels, review metadata, and answer turns were absent. The opaque record ID traveled separately from the messages.
- Matched the captured message digests to each sealed run roster. Verified all six prediction files and reports against the scoring manifests and exact development export. Repeating each sealed mock run triggered zero additional provider calls. Altering a copy of a prediction file caused the sealed-run loader to reject it.
- Confirmed that `evaluate-measured` rejects the mock run and produces no measured report. The evaluation command scored only the 33 development rows from `dev.records.jsonl`.

## Scoring checks

The fixed mock returns the same literal `mock output` in every case. Each run correctly counted 33 invalid outputs, zero missing predictions, 14 missed findings, 11 of 11 clean-case failures, and zero of 11 consistent families. Each report includes per-status and per-category scores and 500 family-bootstrap replicates. A zero clean false-positive count here accompanies an invalid response on every clean case.

For a separate scorer-only positive control, copied gold responses were passed directly to the evaluator. It matched all 14 findings under strict grounding, accepted 33 structured outputs, and passed all 11 families. These checks exercise the pipeline. Prompt selection and assessment of the three views require real model outputs. [Scoring methodology](../docs/benchmark-methodology.md)

## Reproduce locally

The local verification summary, sealed runs, scores, and integrity reports are in the ignored `datasets/processed/phase-2b/pilot-v0.2.18/mock-evaluation` directory. The commands below reproduce the mock runs and scoring from the verified pilot export.

```bash
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 TRANSFORMERS_OFFLINE=1
PILOT=datasets/fixtures/pilot-v0.2.18.jsonl
SPLIT=configs/pilot-v0.2.18-split-v1.json
DEV=datasets/processed/phase-2b/pilot-v0.2.18/export/dev.records.jsonl
WORK=$(mktemp -d)

for PROMPT in baseline task; do
  for VIEW in full code-only context-only; do
    RUN="$WORK/$PROMPT-$VIEW"
    .venv/bin/codeguard infer-mock "$PILOT" --split-manifest "$SPLIT" \
      --prompt "configs/prompt-$PROMPT.json" --view "$VIEW" \
      --context-length 4096 --max-output-tokens 256 --output "$RUN/run"
    .venv/bin/codeguard evaluate "$DEV" --predictions "$RUN/run/predictions.jsonl" \
      --output "$RUN/score/report.json" --manifest "$RUN/score/manifest.json" \
      --split-id dev --bootstrap 500
    .venv/bin/codeguard verify-integrity "$RUN/score/manifest.json" \
      --dataset "evaluation=$DEV" --predictions "$RUN/run/predictions.jsonl" \
      --require-complete
  done
done
```

The frozen v0.2.11 dataset, split, and Halo smoke-test archive retained their recorded SHA-256 checksums.
