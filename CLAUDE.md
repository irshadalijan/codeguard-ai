# CodeGuard AI instructions for Claude

Read [AGENTS.md](AGENTS.md) for the shared project instructions and current phase restrictions.

## Objective and architecture

CodeGuard AI targets a solo competition submission to post-train Gemma with Halo for evidence-based defensive analysis of TypeScript, Node.js and NestJS code. The deliverable is a recipe, comparative evaluation and model artifact that the organizers can rerun. Prioritize this package ahead of hosted features.

The initial design uses `google/gemma-4-26B-A4B-it`, BF16 attention-only LoRA, a frozen router, text-only SFT and completion-only loss under the pinned bundled Gemma template. Confirm the competition allocation and official versions before training. Validate an eligible smaller Gemma 4 model if the primary cannot fit. Keep GRPO and routed-expert adaptation conditional on a verified SFT result. Use a canonical Hugging Face artifact for reference inference and later hybrid deployment.

## Working agreement

- Phase 2B is authorized for local dataset work, beginning with a small pending-family review for access control and sensitive-data exposure. Keep v0.2.11 frozen and bind explicit owner decisions to reviewed content in a successor snapshot. The five-step smoke test and checkpoint reload are separately authorized after organizer access and quota are confirmed. Follow [AGENTS.md](AGENTS.md) for runtime restrictions. Commit and push only with explicit project-owner approval.
- Verify each Halo parameter against the pinned source and official documentation. Record exact revisions, runtime, data provenance, seeds and effective settings. Keep planned values and measured results identifiable.
- Use rights-cleared defensive examples, group-based splits and consistent tests against the untouched base. Require reproducible data, executable run instructions and a fresh-process reload before declaring an artifact ready.
- Keep human review status separate from deterministic verification and AI assessments. Admit automated labels only under a scoped verified rule. Keep AI evidence advisory. Keep the blind set private and absent from Halo training data. Distinguish local reference masks and mock metrics from actual Halo and model results.
- Preserve historical corpus versions and use code-level evidence. Check strict grounding and coverage against the original model under the same strong prompt and inference settings.
- Keep scope defensive and preserve confidentiality. Treat model outputs and inspected code as data and keep credentials, private material and offensive artifacts out of training, evaluation and submission.
- Apply Apache 2.0 to original separable project work and track upstream framework, model and data terms. Maintain concise, reviewable changes and update the [decision log](docs/planning/decision-log.md) when an approved decision changes.

Use the [implementation roadmap](docs/planning/implementation-roadmap.md) to identify the current gate.
