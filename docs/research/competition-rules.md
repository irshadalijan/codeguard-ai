# Competition rules and submission requirements

Verified on November 26, 2026 against White Circle’s public competition page, its terms dated November 20, 2026, and its linked event listing. [Competition page](https://whitecircle.com/halo/competition) · [Competition terms](https://whitecircle.com/halo/competition/terms) · [Official event listing](https://luma.com/ykoj0t48)

## Confirmed public requirements

| Item | Public rule |
| --- | --- |
| Track | Google DeepMind’s **Best Gemma post-train** calls for post-training Gemma with Halo for a task of the entrant’s choice. |
| Entry | Participation is free and acceptance is discretionary. Solo entry is allowed. Teams may have up to four individually accepted participants. The terms also set age, residence, sanctions and conflict-of-interest eligibility conditions. |
| Calendar | Applications close November 30. Competition starts December 1 and submissions close December 10. The public schedule lists December 11–17 for reruns and judging and December 18 for results. All dates are in 2026. |
| Compute | The page advertises pooled compute and API credits for accepted participants and names AWS GPUs for training and verification. The terms make credits limited and subject to applicable provider terms. |
| Entry materials | Submit through the competition platform, in the format and with the Halo version prescribed by the track rules, using the partner’s technology. Attribute third-party materials and list the model and datasets with versions. Existing work is allowed subject to its license. |
| Verification | The terms say White Circle and the track partner judge post-train submissions under track criteria, and White Circle reruns leading recipes. The landing page describes the rerun window more broadly. Prepare for a clean organizer rerun. |
| Fair play | Use the actual workload and the model produced by the submitted recipe. Respect the isolation of hidden evaluation data. Report actual measurements and follow the platform’s rules for good-faith use. |
| Publication | The final submission is public. Separable original code, configs and recipes use Apache 2.0. Halo derivatives use the Halo License. Third-party materials and trained model artifacts follow their source licenses. Entrants retain ownership and grant White Circle and the partner the rights in §6. |
| Prize follow-up | Winners have 14 days from White Circle’s request to supply the required verification and payment materials, publish the winning submission and publish a short write-up. |

[Organizer track list and timeline](https://whitecircle.com/halo/competition#tracks) · [Competition terms §§1–8](https://whitecircle.com/halo/competition/terms)

The event listing gives December 10 at 17:00 UTC as the event end. The organizer's public `competition` branch instructions give the final code cutoff as **December 10 at 22:59 UTC (December 11 at 03:59 PKT)**. The December 1 update removed the earlier December 8 milestone for the public fork. The fork and GitHub App installation are due before the final cutoff. CodeGuard AI’s packaging milestone is December 9. Confirm any track-specific instructions during onboarding. [Competition branch updates](https://github.com/whitecircle/halo/blob/competition/README.md#changes-since-dec-1) · [Official event listing](https://luma.com/ykoj0t48)

## Public submission workflow

- The public starting point is Halo 1.3.0 on the `competition` branch. The setup workflow creates a private working copy and records its upstream `base_commit`. The final submission goes to a public fork on a branch descended from `competition`. The organizer's GitHub App records pushes from the selected repositories. [Competition setup](https://github.com/whitecircle/halo/blob/competition/README.md#set-up)
- Use track ID `ft-gemma`, fill the organizer's `competition/submission.yaml` and `competition/SUBMISSION.md`, and set `final_review: true` for the final submission. Link the actual Halo training recipe and command, public Hugging Face training dataset and checkpoint or adapter, evaluation command and data, signed-out write-up on a Hugging Face Space or Lovable, and X post about the entry. Record actual same-base results and their settings. The manifest calls for an evaluation run over three seeds and a one-node rerun without credentials or extra package installation. [Submission instructions](https://github.com/whitecircle/halo/blob/competition/README.md#submit) · [Manifest template](https://github.com/whitecircle/halo/blob/competition/competition/submission.yaml)
- Confirm how to supply the independent benchmark for judging while protecting its labels from development and respecting the manifest's evaluation data requirement. Keep its private authoring artifacts and the smoke reload requests out of any released training corpus. [Manifest template](https://github.com/whitecircle/halo/blob/competition/competition/submission.yaml) · [Blind benchmark design](../blind-benchmark-design.md)

## Track details to confirm on acceptance

- Allowed Gemma checkpoints and revisions, including 26B-A4B-it and the dense fallback sizes. Confirm permitted methods, adapter-only delivery and any constraints on tokenizer or template changes.
- Required Halo version or commit, trainer image and digest, GPU model and count, host architecture, quota, scratch and checkpoint persistence, wall time, jobs and network or offline constraints.
- Judging rubric, scoring metrics, compute limits, submission portal, hard cutoff and time zone, repository and model visibility, mandatory artifacts and their size limits, and whether a demo or write-up is required at submission.
- How organizers obtain training data and the base checkpoint for a clean rerun, and whether preprocessing and artifact upload count toward limits.

No separate Gemma technical rule sheet was linked in the public materials reviewed. Record the official answers and source in the [decision log](../planning/decision-log.md) when onboarding details are available. [Competition page](https://whitecircle.com/halo/competition) · [Terms §§2.4, 3 and 4](https://whitecircle.com/halo/competition/terms)

## Proposed submission bundle

A public Git revision with the license and notices, one-command run and evaluation instructions, exact environment and checkpoint pins, data provenance and split manifests, and the resolved Halo recipe. Include the produced adapter or required standalone model, its model card and checksums, a compact results table against the same base model, and resource measurements with units and environment. Keep the demo optional until the rubric says otherwise. See the [implementation roadmap](../planning/implementation-roadmap.md).
