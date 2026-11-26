# Halo framework and inspected source

## Source identity

| Item | Verified on November 26, 2026 |
| --- | --- |
| Upstream | `whitecircle/halo`, default branch `main` |
| Inspected commit | `9f32a5f707f0580d5fa0ced4182c52706e817c9f` |
| Commit timestamp | November 26, 2026 at 14:08:48 UTC |
| Package version at that commit | `1.3.0rc2` |
| Latest published stable GitHub release observed | `v1.2.0`, `3e9564788ad5456ff25a431674734a4805a2fd3b` |
| Latest published prerelease observed | `v1.3.0rc1`, `7292e894dc0816c792c6234b89c91dabe059a8fe` |
| CodeGuard checkout inspected | `91c590115c3189d3ecac32bfd56f8d696e44547a`, with README, Apache 2.0 license and ignore file |

Verified with upstream Git refs, the GitHub Releases API and a shallow source checkout in a temporary directory. The package version identifies the inspected source tree. The published GitHub tags, image tags and eventual competition version are independent identifiers. Recheck version-sensitive behavior against the organizer’s pin. [Inspected commit](https://github.com/whitecircle/halo/commit/9f32a5f707f0580d5fa0ced4182c52706e817c9f) · [Project metadata](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/pyproject.toml) · [GitHub releases](https://github.com/whitecircle/halo/releases)

## Training path

- Halo runs SFT, preference methods and GRPO on the training stack. Start from the shipped Gemma SFT recipe and the cookbook’s LoRA targets. Launch from the matching training image with `halo launch sft <config> -n <ranks>`. Keep the full resolved YAML so that overrides and inherited settings are auditable. [Shipped configuration](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/examples/sft/gemma4/gemma4-26b-a4b-ultrachat-ep.yaml) · [SFT entry point](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/scripts/training/sft.py)
- SFT takes a text data path when all input rows are text, while the 26B checkpoint still loads with its multimodal model class. Halo refuses `text_only_model` for this Gemma 4 architecture. The shipped Gemma recipe leaves the bundled template in place. [Gemma model notes](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/agent-docs/models/gemma4.md)
- Export and restore use Halo’s checkpoint path. The shipped recipe sets `save_only_model: true`, which gives a warm restart with fresh optimizer moments. For recovery, retain a complete checkpoint with optimizer state on the same topology, plus the seed and original data order. Use Halo’s `resume_from_checkpoint` and keep the portable serving artifact as a separate output. [Checkpoint guide](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/human-docs/checkpoints.md)

## Repeatable release

Record the CodeGuard and Halo commits, package versions, training and inference image digests, device and driver details, resolved configuration, seed, dataset checksums, base and tokenizer revisions, template checksum and checkpoint checksums. Capture resolved dtypes and kernel choices and record the exact commands for data preparation, train, evaluate and export. Check an eventual patched Halo tree into a clearly attributed reproducible source workflow under its upstream license. [Halo License](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/LICENSE)

## GRPO gate

The cookbook supplies Gemma examples for online and environment GRPO and the compatibility matrix distinguishes trainer and rollout layouts. Gemma 4 has no routing replay on either engine. Environmental recipes use chunked log probabilities with the 262K vocabulary, and trainer and rollout log probabilities can differ even on identical weights. GRPO adds GPU residency for rollouts and synchronization. Consider it once SFT, held-out evaluation, and artifact reload are stable and quota remains. A project reward should score defensive labels, evidence and schema with deterministic checks on static fixtures. [Halo cookbook](https://whitecircle.com/halo/docs/cookbooks/halo-gemma4-moe-cookbook) · [Matrix](https://whitecircle.com/halo/docs/supported-matrix) · [Gemma notes](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/agent-docs/models/gemma4.md)
