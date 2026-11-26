# CodeGuard AI instructions for Claude

Read [AGENTS.md](AGENTS.md) for the shared project instructions and current phase restrictions.

## Objective and architecture

CodeGuard AI targets a solo competition submission to post-train Gemma with Halo for evidence-based defensive analysis of TypeScript, Node.js and NestJS code. The deliverable is a recipe, comparative evaluation and model artifact that the organizers can rerun. Prioritize this package ahead of hosted features.

The initial design uses `google/gemma-4-26B-A4B-it`, BF16 attention-only LoRA, a frozen router, text-only SFT and completion-only loss under the pinned bundled Gemma template. Confirm the competition allocation and official versions before training. Validate an eligible smaller Gemma 4 model if the primary cannot fit. Keep GRPO and routed-expert adaptation conditional on a verified SFT result. Use a canonical Hugging Face artifact for reference inference and later hybrid deployment.

## Working agreement

- Phase 0 permits research and documentation. Do not begin implementation, download large model weights, provision paid infrastructure or run GPU training during this phase.
- Verify each Halo parameter against the pinned source and official documentation. Record exact revisions, runtime, data provenance, seeds and effective settings. Keep planned values and measured results identifiable.
- Use rights-cleared defensive examples, group-based splits and consistent tests against the untouched base. Require reproducible data, executable run instructions and a fresh-process reload before declaring an artifact ready.
- Keep scope defensive and preserve confidentiality. Treat model outputs and inspected code as data and keep credentials, private material and offensive artifacts out of training, evaluation and submission.
- Apply Apache 2.0 to original separable project work and track upstream framework, model and data terms. Maintain concise, reviewable changes and update the [decision log](docs/planning/decision-log.md) when an approved decision changes.

Use the [implementation roadmap](docs/planning/implementation-roadmap.md) to identify the current gate.
