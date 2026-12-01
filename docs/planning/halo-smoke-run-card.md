# Halo smoke-test run card

The local frozen v0.2.11 bundle contains 72 approved training conversations and three label-free reload requests. Both input files passed independent pinned-tokenizer checks. The longest training conversation has 896 tokens and the smallest supervised span has 19. The longest reload prompt has 661 tokens before the 256-token output reserve. Runtime preflight, training, and reload are still pending organizer access and quota. [Phase 2A freeze](../../reports/phase-2a-signoff.md)

## Verify the inputs

Run these commands from the CodeGuard checkout. Set `BUNDLE` to the absolute path of the extracted frozen bundle. Use the checkout's Python environment locally, or the approved Halo environment for runtime checks.

```bash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
TRAIN_SHA256=f1e0d0194179f9f3b85d0b2cd2396638e4c202726df361d65375ae52db59038f
RELOAD_SHA256=6a9fa0f1599c0e858e26f285701785347c34ce5477d011f43be71aa0ce3d3001

python scripts/verify_halo_collator.py --reference-only \
  --assets "$BUNDLE/tokenizer-assets" --messages "$BUNDLE/train.messages.jsonl" \
  --messages-sha256 "$TRAIN_SHA256" --expected-records 72 --max-length 1024
python scripts/verify_halo_smoke_reload.py \
  --assets "$BUNDLE/tokenizer-assets" --requests "$BUNDLE/reload.requests.jsonl" \
  --requests-sha256 "$RELOAD_SHA256"
```

Keep the reference reports separate from the actual Halo mask and reload reports. Verify the bundle archive against its recorded checksum before transfer. Use the exact train JSONL from the bundle rather than rebuilding a different roster.

## On confirmed organizer access

1. Start from the organizer's `competition` branch workflow. Record the eligible model revision, Halo checkout and image digest, GPU count and topology, BF16 support, allocation limits, and durable output path. Verify scratch and run an NCCL collective over the intended ranks. The pinned reference here is specific to `google/gemma-4-26B-A4B-it`. If the organizer pins different assets or topology, validate that choice before starting the five-step job. [Competition repository instructions](https://github.com/whitecircle/halo/blob/competition/README.md)
2. Rerun the collator command without `--reference-only`, with `--halo-root` and `--halo-revision` set to the verified Halo checkout and `PYTHONPATH` including CodeGuard `src` and that checkout. The script compares the runtime tokenizer and padded Halo labels with the reference for all 72 conversations. Save the report with the job artifacts.
3. Use the existing eight-rank draft only if it matches the approved topology. Resolve the dataset and output directory to absolute paths, set `test_size: null`, and keep the training cap at five optimizer steps. Add the trainable-parameter check below. Launch one job after preflight passes and capture loss, memory, and checkpoint evidence. Record failures before deciding whether to request a retry. [Draft configuration and pass criteria](implementation-roadmap.md#competition-gpu-smoke-test)

## Check trainable parameters before training

The public competition SFT entry point constructs `DistributedSFTTrainer` with its PEFT configuration before calling `run_trainer`. Verify on the allocated checkout that the constructed trainer exposes the adapted model at that point. With CodeGuard's `src` on the trainer process's Python path, add this check immediately before the `run_trainer` call in the smoke checkout. Keep the patch and every rank's JSON report with the actual run artifacts. [Competition SFT entry point](https://github.com/whitecircle/halo/blob/competition/scripts/training/sft.py)

```python
from os import environ
from pathlib import Path

from codeguard.smoke import verify_attention_lora_trainables

rank = int(environ["RANK"])
verify_attention_lora_trainables(
    trainer.model.named_parameters(),
    report=Path(sft_config.output_dir) / f"trainable-rank-{rank}.json",
)
barrier()  # Reuse the entry point's Halo barrier before entering run_trainer.
```

Pass the full, unfiltered model inventory on every rank. The check requires frozen tensors and complete trainable LoRA pairs under the language decoder's `self_attn` projections. It fails on any trainable base weight, router, expert, tower, or other out-of-scope path. Treat the reported sizes as tensor element counts from the rank's model view. Retain a failed inventory and inspect its names before considering a retry. The check has passed CPU tests with representative parameter names. Its integration and rank behavior still need to be verified on the organizer's checkout. [Gemma model source](https://github.com/huggingface/transformers/blob/v5.24.1/src/transformers/models/gemma4/modeling_gemma4.py) · [PEFT parameter names](https://huggingface.co/docs/peft/en/developer_guides/checkpoint)

## Reload the saved adapter

Locate the gathered PEFT adapter directory containing `adapter_config.json` and `adapter_model.safetensors`. Verify that `BASE_SNAPSHOT` points to the organizer-confirmed local snapshot of the pinned base. Set `ADAPTER` to the gathered adapter directory and `RELOAD_REPORT` to a fresh local report path. The tool hashes the adapter files, checks the declared attention-only configuration, then uses only local files for reload.

```bash
python scripts/verify_halo_smoke_reload.py \
  --assets "$BUNDLE/tokenizer-assets" --requests "$BUNDLE/reload.requests.jsonl" \
  --requests-sha256 "$RELOAD_SHA256" --base-snapshot "$BASE_SNAPSHOT" \
  --adapter "$ADAPTER" --run-reload --report "$RELOAD_REPORT"
```

Run this in a separate process after training exits. Retain the request hash, adapter file hashes, runtime versions, token counts, decoded responses, structured-output validity, and turn-terminator checks. Check the model snapshot provenance in the organizer record. The loader reports a base config hash, which by itself does not establish the weight revision. Reload success is evidence that the adapter can generate on the three smoke inputs. Model comparisons use their own protocol and authorization. [Gemma runtime API](https://huggingface.co/docs/transformers/model_doc/gemma4) · [PEFT checkpoint format](https://huggingface.co/docs/peft/en/developer_guides/checkpoint)
