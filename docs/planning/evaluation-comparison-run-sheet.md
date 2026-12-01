# CodeGuard-Bench comparison run sheet

Prepared locally on 2026-12-01 for the A/B/C development comparison. The roster and scoring rules below are pinned to the approved pilot. Runtime identities, the selected task prompt, and the adapter checkpoint are recorded after their respective checks. The five-step Halo smoke test remains a separate run on the frozen v0.2.11 inputs. Real comparison runs and any training beyond the smoke test require separate authorization. [Phase 2B sign-off](../../reports/phase-2b-signoff.md) · [Smoke-test plan](implementation-roadmap.md#competition-gpu-smoke-test)

## Development inputs

Use all 33 owner-approved development records in v0.2.18 under `pilot-v1`. The roster has 11 independent families and 14 gold findings, with 11 records per response status. Every category has two development families except sensitive-data exposure, which has one. Use the same sorted IDs on every arm. Keep category, family, project, labels, and review metadata outside the generation messages. [Mock request audit](../../reports/cpu-mock-evaluation-v0.2.18.md)

| Pinned artifact | SHA-256 |
| --- | --- |
| `datasets/fixtures/pilot-v0.2.18.jsonl` | `25d24060ca3d673f9697adee819a259ece73d4b4035c5c7c5c02c9bf5ce2b0c8` |
| `configs/pilot-v0.2.18-split-v1.json` | `040f14c1f6d494b492673750b88be5a611c09bcc45c069824b085b1f71b52b4d` |
| Exported `dev.records.jsonl` | `aa0e6c7486bc4c11977a4b8703421272e362ccce596f4a9016dbdb977219d603` |
| Sorted development ID list, canonical JSON | `3089a60d7b0ac9ffe5855bc4e8607c80fd489d5def6c469a911fb7b51a64790d` |

## Run order and selection

| Arm | Model | Prompt and decision |
| --- | --- | --- |
| A | Approved original Gemma checkpoint | `baseline-v1`, with canonical prompt digest `71f947f64daf73eae494a7518ca6ed4646526dbd0c50d6e87c01d1f16c888edd`. Keep it fixed. |
| B | Same original Gemma checkpoint | Start with `task-candidate-v1`, digest `d11e8a7ec8ec0fb4870e6275637644e896da6b1c74e10a5997b6443f493fa64d`. Record any additional candidate prompt hashes before evaluating them. Use the original Gemma development outputs to select and freeze B. |
| C | B's exact base checkpoint with the selected CodeGuard adapter | Use B's frozen prompt bytes, tokenizer, template, and decoding settings. Select an adapter checkpoint on development data after authorized training and reload validation. |

Select B on the full view by highest strict grounded finding F1. Break ties by lower clean failure rate, then higher structured-output validity, then the lexicographically smallest prompt digest. Apply the same metric order to authorized adapter checkpoint selection, using the checkpoint digest for the final tie. Preserve the candidate roster, all scores, and selection reason. Mock outputs only verified the pipeline.

Use the `full` view for the primary comparisons. A versus B estimates the prompt effect. Compare C with B for the adapter effect. Run `code-only` and `context-only` on the same development IDs as separate shortcut diagnostics after the task prompt is selected. Report abstention and evidence grounding for those views under the full-input gold labels. A code-only abstention can be reasonable when the decisive contract is in the context. [Comparison methodology](../benchmark-methodology.md)

## Matched settings and scoring

- Start with context length `4096`, output cap `256` tokens, `do_sample: false`, and a single continuation. The local pinned Gemma reference produced maximum full-view input lengths of 725 tokens for A and 827 for the current B candidate. The longest reference answer was 203 supervised tokens including turn markers. Recheck with the actual approved tokenizer and template for all candidates. Use matched settings across arms. If a preflight change is needed, record it before comparison scoring and use the revised settings for every arm.
- Capture actual CodeGuard revision, model ID and revision, tokenizer and template digests, engine and version, effective precision and generation settings, request roster, model or adapter checkpoint hash, and prediction hash. Keep the completed run seal, raw responses, and request errors. Check that B and C share the exact base and prompt digests and that every arm contains the pinned roster. [Measured evidence contract](../inference-orchestration.md#measured-evidence-contract)
- Keep the existing strict evidence match thresholds at line precision `0.60`, recall `0.80`, and IoU `0.50`. Report strict grounded finding F1 and recall, clean failure rate, clean false-positive rate, structured-output validity, and answerable abstention. Include per-category and per-status numerators and denominators, unsupported evidence, missing or invalid outputs, and family consistency. Request errors stay in the denominator as missing predictions. Use 500 fixture-family bootstrap replicates with seed `3407` for the per-arm reports.
- Summarize both comparison deltas on the matched roster. Treat the 11 families as exploratory development evidence. Claims about improvement require the independently authored, human-reviewed private evaluation and uncertainty at the family level. Retain clean failure, validity, coverage, and strict recall alongside false positives so invalid output or excessive abstention cannot be mistaken for a security gain.

## Score an authorized, sealed development run

Use a separate ignored package directory for each arm, candidate, and view. The approved runtime must produce the measured `run/` first. In the commands below, `PACKAGE` is the directory containing that run. [Inference orchestration](../inference-orchestration.md)

```bash
PILOT=datasets/fixtures/pilot-v0.2.18.jsonl
SPLIT=configs/pilot-v0.2.18-split-v1.json

.venv/bin/codeguard evaluate-measured "$PILOT" --split-manifest "$SPLIT" \
  --run "$PACKAGE/run" --output "$PACKAGE/report.json" \
  --manifest "$PACKAGE/manifest.json" --bootstrap 500
.venv/bin/codeguard verify-integrity "$PACKAGE/manifest.json" \
  --dataset "evaluation=$PILOT" --dataset "frozen_split=$SPLIT" \
  --predictions "$PACKAGE/run/predictions.jsonl" --require-complete
```

Before reporting the A/B/C deltas, run the comparison check on the three sealed inference directories. Set `TASK_PROMPT` to the selected frozen prompt file and use a fresh report outside the sealed directories.

```bash
.venv/bin/codeguard verify-comparison "$PILOT" --split-manifest "$SPLIT" \
  --baseline-prompt configs/prompt-baseline.json --task-prompt "$TASK_PROMPT" \
  --arm-a "$ARM_A/run" --arm-b "$ARM_B/run" --arm-c "$ARM_C/run" \
  --report "$COMPARISON_REPORT"
```

The comparison check rederives the exact development roster, verifies each seal, and enforces the full view, pinned prompts, identical B/C request hashes, matched deterministic settings, and declared base, tokenizer, and engine identity. It verifies the base checkpoint hash for A and B and requires adapter provenance for C. The report records provenance and counts. Effective precision, template bytes, and C's underlying base checkpoint bytes still need confirmation from the runtime record.

Before releasing any private inputs, freeze the selected prompt, model and adapter identities, scorer, settings, and final comparison roster with the custodian. The adjudicator retains the final labels and scores the sealed predictions after explicit authorization. The development CLI above covers the public development roster. [Private benchmark handoff](../blind-benchmark-design.md#operational-handoff)
