# Competition implementation roadmap

Phase 0 research is complete. The project owner authorized Phase 1 local dataset and evaluation implementation. CodeGuard-Gemma remains untrained. Dates below are proposed milestones, except the official application deadline and competition window. See the [competition rules](../research/competition-rules.md).

Phase 1 implements corpus validation, human review, preassigned splits, reference token checks and independent scoring. The [pilot](../../reports/pilot-dataset-report.md) remains pending human review. Phase 2A is authorized for local data and experiment preparation. GPU fit, actual Halo collation, real inference, training and checkpoint reload require separate authorization.

Phase 1.1 preserves the historical pilot and adds v0.2, a local review worksheet, strict evidence scoring, an integrity command, and an approval and token-budget gate. The v0.2.1 snapshot records the first 21 human approvals. Continue adjudicating pending pilot labels, then freeze a separately authored private benchmark with the planned [blind protocol](../blind-benchmark-design.md). Compare against the well-prompted base using matched inference after authorization. [Phase 1.1 validation](../../reports/phase-1.1-review.md) · [Pilot review progress](../../reports/pilot-v0.2-human-review.md)

Revised Phase 2A adds evidence-based admission, a label-free assessment interface, selective human review and family-level QC. The v0.2.11 freeze contains 96 human-approved records in 32 families across all six categories, with 72 train and 24 development records. The 66 pending records remain outside the verified export. The owner approved the scoped local package on 2026-11-27. Independent assessment calibration and the private final benchmark remain open. [Phase 2A scoped sign-off](../../reports/phase-2a-signoff.md) · [Revised verification](../../reports/automated-verification-report.md)

Phase 2B local dataset work qualified all 162 synthetic records in v0.2.18, with 129 train and 33 development records under the unchanged pilot-v1 assignments. The owner approved the verified export and scoped sign-off on 2026-11-29. The separately authorized five-step smoke test uses the frozen v0.2.11 export and awaits organizer access and quota. [Phase 2B sign-off](../../reports/phase-2b-signoff.md) · [Controlled expansion](phase-2-expansion-plan.md)

| Milestone | Proposed timing | Exit criterion |
| --- | --- | --- |
| Local preparation | Phase 1 | Review the synthetic pilot, freeze the code and schema, and plan a separate private final set. Use the local tooling for JSONL, group-level splits, tokenizer, mask and evaluator verification. |
| Onboarding and GPU smoke | December 1–2 | Confirm the rules, pins, GPU allocation and durable storage. Complete the short Halo run and artifact reload below. Move to an eligible dense variant if the 26B fit or remaining quota is poor. |
| Baseline and SFT | December 2–5 | Score the untouched base with fixed prompts and decoding. Train one BF16 attention-LoRA run and compare on development data. Use a single-GPU dense recipe if the fallback was selected and validated. |
| Selection and verification | December 6–8 | Freeze the best reproducible configuration, run the blind evaluation once per chosen comparison, export, reload and rehearse from a clean environment. Consider an expert-adapter or GRPO run only if a complete SFT candidate and enough verified quota already exist. |
| Package and submit | Package by December 9, push before December 10 at 22:59 UTC (December 11 at 03:59 PKT) | Publish the final `ft-gemma` submission in the organizer's public Halo fork workflow. Validate links, licenses, checksums and run instructions. Record the pushed final branch and commit. [Submission workflow](../research/competition-rules.md#public-submission-workflow) |

## Competition GPU smoke test

**Proposed and unexecuted.** This CodeGuard AI draft adapts White Circle’s published Gemma SFT recipe for a five-step run. Configuration fields were checked against the inspected Halo source. GPU fit, dynamics and reload behavior require a run on the approved image and topology. Run after the organizer confirms the checkpoint, Halo build and topology and the project owner authorizes training. This configuration assumes eight ranks with EP8. [Halo cookbook](https://whitecircle.com/halo/docs/cookbooks/halo-gemma4-moe-cookbook) · [Upstream SFT config](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/examples/sft/gemma4/gemma4-26b-a4b-ultrachat-ep.yaml) · [Pinned SFT settings](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/agent-docs/training-methods/sft.md)

1. Record the image digest, source hash and installed package version. Check `nvidia-smi`, GPU topology, CUDA visibility and BF16 support through PyTorch, then check `halo launch --list`, scratch capacity and an NCCL collective across all intended ranks. Validate the selected configuration using the pinned Halo CLI and schema.
2. Use the 72 frozen v0.2.11 training conversations from the smoke bundle and the three separate label-free reload requests. Verify that all train rows fit at length 1,024, that the assistant marker, answer and closing turn token receive labels, and that system, user and padding are masked. Inventory trainable tensors after adapter injection and before the first optimizer step. [Smoke-test run card](halo-smoke-run-card.md)
3. From the Halo checkout inside the training container, save the draft below as `/data/codeguard/smoke/sft.yaml`, change the model revision only if the official pin differs, and run `halo launch sft /data/codeguard/smoke/sft.yaml -n 8`. Use a fresh output directory for each attempt. The smoke skips trainer evaluation and writes a checkpoint at step five to exercise artifact creation.

```yaml
model_name_or_path: google/gemma-4-26B-A4B-it
model_revision: 4d7ae4984b7db7de8f8457170b3f1a419ee76d52
dataset: /data/codeguard/smoke/train.messages.jsonl
conversation_field: messages
test_size: null
train_on_completions_only: true
assistant_message_template: "<|turn>model\n"
pad_token: <pad>
expert_parallel_size: 8
expert_tensor_parallel_size: 1
moe_balancing: none
fp32_experts: true
attn_implementation: sdpa
bf16: true
gradient_checkpointing: true
packing: false
max_length: 1024
per_device_train_batch_size: 1
gradient_accumulation_steps: 1
use_peft: true
lora_target_modules: [q_proj, k_proj, v_proj, o_proj]
lora_r: 16
lora_alpha: 32
lora_dropout: 0.0
learning_rate: 1.0e-4
lr_scheduler_type: constant
max_steps: 5
seed: 3407
eval_strategy: "no"
save_strategy: steps
save_steps: 5
save_total_limit: 1
save_only_model: false
logging_steps: 1
report_to: "none"
remove_unused_columns: false
output_dir: /data/codeguard/smoke/run-01
```

**Pass criteria.** All ranks reach step five with finite loss and gradients, nonzero target tokens and no out-of-memory or collective error. At least one attention adapter weight changes, and the trainable inventory confirms a frozen router, towers and other base weights. The checkpoint contains the expected adapter and base revision, the tokenizer or its pinned references, and complete training state. A fresh process loads the same base and adapter and decodes fixed fixtures with the expected turn ending. Record schema validity and errors. Passing the smoke test establishes that the pipeline runs in the tested environment. Quality claims require a held-out comparison.

Record the per-rank peak allocated and reserved VRAM, wall time, observed tokens per second, data and checkpoint sizes and artifact reload evidence. On an out-of-memory failure, capture the failing stage and peak memory. Use that evidence to propose a shorter context or eligible layout before a separately authorized retry. If production uses packing, repeat the startup checks with packing enabled and enough rows to feed all ranks. Use an explicit validation split or set `eval_packing: false` for a training-only packed smoke. Exercise resume on the same topology before a long run.

## First full experiment and evaluation

Start with the same targets and learning rate. On the approved topology, begin with 2,048 tokens or the largest length justified by the measured token histogram and GPU headroom. Keep microbatch 1 and gradient checkpointing. On EP8, accumulation 2–4 gives an effective batch of 16–32 rows or packed blocks. As a starting point use one epoch, cosine decay and `warmup_steps: 0.03` in the inspected release, then compare checkpoint quality on the development set. Choose checkpoint cadence based on measured save time and quota. For a dense fallback, omit the MoE-only settings, keep the same defensive task and evaluation, and recalculate the effective batch for its layout. [Halo SFT batch and warmup rules](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/agent-docs/training-methods/sft.md) · [Google starting hyperparameters](https://gemma.ai/tuning/best-practices/)

Use the preassigned `train` and `validation` DatasetDict with `test_size: null` and keep the blind data separate. Select the strong prompt and checkpoint on development only. Freeze the decisions before the A/B/C comparisons in [CodeGuard-Bench](../benchmark-methodology.md).

Keep exact predictions and match criteria for base and adapter. Publish only measured results with data and run identifiers and relevant failure cases. Prioritize the model card, reproducible data and evaluation manifests, a working Halo entry point and a verified model artifact. Defer a hosted service, interactive UI, and multiple deployment backends until after submission.
