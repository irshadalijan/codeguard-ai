# Gemma 4 training

## Google’s guidance

Start from an instruction-tuned checkpoint for task SFT. Google’s starting range is `1e-4` to `2e-4` learning rate for LoRA SFT, typically one to three epochs, with frozen embeddings, cosine decay, and a warmup around 3–5%. These values are starting points. Compare with the unadapted base on identical held-out inputs before choosing epochs or adapter capacity. [Tuning overview](https://gemma.ai/tuning/) · [Tuning best practices](https://gemma.ai/tuning/best-practices/)

Gemma 4 26B-A4B has an always-on shared MLP and 128 routed experts, of which eight are selected per token. Weight residency scales with the roughly 26B total parameters. Google advises keeping the router frozen during SFT to protect expert utilization and prefers BF16 base weights where memory allows because four-bit quantization can change routing choices. The Google PEFT example adapts attention, the shared MLP and the fused expert tensors `experts.gate_up_proj` and `experts.down_proj`, with rank 16, alpha 32 and zero dropout. Its example uses PEFT ≥0.19.0 and grouped computation. [Google’s MoE fine-tuning guide](https://gemma.ai/tuning/moe-finetune/) · [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/)

Google’s guide describes ordinary bitsandbytes loading skipping fused 3D expert tensors and gives an Unsloth path for roughly 21 GB at four-bit. This is a different trainer path and cannot establish a Halo VRAM requirement or eligibility. Follow the track’s approved stack and the [Halo compatibility guidance](halo-gemma-compatibility.md). [Google’s MoE model loading guidance](https://gemma.ai/tuning/moe-finetune/#6-load-the-model)

## Project choice

Use text-only, completion-only SFT with `google/gemma-4-26B-A4B-it`. Begin with attention-only BF16 LoRA, rank 16, alpha 32, zero dropout and learning rate `1e-4`. Rank, alpha and dropout are project choices for a first experiment. Keep the router, routed experts, shared MLP and embeddings frozen in this baseline. Evaluate the adapter on defensive analysis, context sensitivity and abstention. Increase rank or trial expert adaptation only when a repeatable baseline leaves a measurable gap.

The public base model revision inspected is `4d7ae4984b7db7de8f8457170b3f1a419ee76d52`, and its Hub model card lists Apache 2.0. Use that revision as a proposed experiment pin subject to track rules. Record the final pin separately from the Halo revision. [Google’s pinned model card](https://huggingface.co/google/gemma-4-26B-A4B-it/tree/4d7ae4984b7db7de8f8457170b3f1a419ee76d52)

## Smaller candidates

| Candidate | Google support | Halo and competition status |
| --- | --- | --- |
| `google/gemma-4-E4B-it` | Dense 4B effective, 128K model context. Google advises freezing per-layer embeddings for LoRA. | First proposed fallback for a tight budget. Use a short text SFT smoke on the generic data-parallel path before committing. |
| `google/gemma-4-E2B-it` | Dense 2B effective, 128K model context. Same per-layer embedding guidance. | Lowest-cost proposed Gemma 4 fallback. Use when E4B misses the budget or for fast iteration if allowed. |
| `google/gemma-4-12B-it` | Dense 12B with early fusion and 256K model context. | Candidate when the allocation sits between E4B and 26B and dev-set results justify the cost. Smoke the released checkpoint and export first. |
| `google/gemma-3-4b-it` | Previous generation. | Halo has CPU Gemma 3 fixture and template coverage. Consider only if the track explicitly permits previous generations and the GPU path passes. It uses a different turn marker. |

Google documents the smaller sizes and their tuning paths. The inspected Halo release matrix and examples identify end-to-end release-checkpoint LoRA evidence for Gemma 4 26B, with no equivalent named GPU SFT recipe for the smaller Gemma 4 checkpoints. Validate the dense candidates on Halo’s generic SFT path and confirm track eligibility. Halo’s rollout matrix also refuses dense Gemma 4 on both integrated rollout engines, independently of offline SFT or standalone inference. [Google model family](https://gemma.ai/models/) · [Google model-specific tuning guidance](https://gemma.ai/tuning/best-practices/) · [Pinned Halo matrix](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/human-docs/supported-matrix.md) · [Gemma 3 template test](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/tests/cpu/data/test_collators_real_templates.py)

For relative sizing, Google’s 2,048-token QLoRA table gives approximately 7 GB for E2B, 9 GB for E4B and 11 GB for 12B. These are Google’s published figures for QLoRA. A Halo BF16 run needs its own fit test. [Google GPU-memory comparison](https://gemma.ai/tuning/#3-gpu-memory)
