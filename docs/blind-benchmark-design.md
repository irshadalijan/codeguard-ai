# Private final benchmark protocol

Target approximately **150 cases from about 50 independently authored families**. Balance the six security categories and the three statuses where feasible. Use different repositories or synthetic source projects, control placement, frameworks, terminology, and implementations from any training or development corpus. Include multi-file service/controller/policy chains, difficult secure cases, and cases where surrounding context changes the answer. Require human-reviewed gold labels with narrowly justified spans and an adjudication note for disagreements.

Use the [independent authoring brief](private-benchmark-authoring-brief.md) for the first four to six families. It specifies category coverage, evidence, review decisions, and private submission.

## Isolation and freeze

1. Assign opaque IDs and source project/family IDs. Author privately with separate reviewers and no reuse from the pilot. Keep the benchmark under the ignored private paths or outside the repo. The working tree should contain the protocol only.
2. Validate metadata and rights. Compare all candidate rows against every training, replay and development source using exact content, family/project IDs, whole-record shingles and the individual-snippet clone check. Review near matches and remove or replace overlaps. Audit leakage from path names, metadata patterns and identical context.
3. Have independent reviewers annotate the task answer and evidence. Resolve disagreements before freezing. Record the exact normalized JSONL SHA-256, schema version, source and review manifest revisions, and count by category, status and family. Also checksum the exact frozen bytes used by evaluation. Seal both labels and prompts under controlled access and keep them private until any organizer-required disclosure.
4. Freeze the scoring thresholds, decoding settings, approved runs, strong prompt and checkpoint selection using development data. Only then open the blind set for the preregistered A/B/C comparisons. Keep the same context and decoding budgets for B and C. Log evaluated model, adapter, prompt, predictions and checkpoint identities.
5. Report strict grounded F1, availability and clean failure rate alongside lenient measures and family uncertainty. Keep error analysis after final scoring. Any follow-up tuning uses new development material, with a new holdout for new final claims.

See the [benchmark methodology](benchmark-methodology.md) for the comparison against a well-prompted original Gemma. This protocol defines the private benchmark. It contains no final cases or model results.

## General instruction-following regression suite

Use a separate, rights-cleared set of approximately 100 short, unrelated tasks across constrained JSON formatting, reading comprehension, summarization, simple transformations, and uncertainty. Freeze the prompt, answer rubric, and checksum independently. Compare the original and tuned models under matched inference settings. Report validity, exact constraints, task accuracy or blinded rubric scores, and abstention as appropriate.

Consider about 10% general instruction-following replay by training example count. Freeze its independent provenance, tokenizer, seed and roster. Track the actual token share, deduplicate against both regression and security evaluations, and test replay versus no replay on development. Replay data never enters either held-out suite.

## Operational handoff

- Use an access-controlled workspace outside the repository or a private ignored directory, with owner-only permissions and encrypted storage as available. Start local sessions with `umask 077`. Give write access to independent authors and read access to adjudicators. Keep the model and prompt development team outside that access group. Store case inputs, labels, decision logs and exports privately.
- Check metadata, packet validation and overlaps under an authorized data custodian account. Run `codeguard check-holdout PRIVATE.jsonl --against PILOT.jsonl --against DEV.jsonl`, repeating `--against` for each training, replay and development source mapped to the same comparison representation. The command operates locally on schema-valid inputs and reports digests and counts. Separately screen replay formats that need normalization and check prompt similarity and shared authorship manually. Record the source digests and checklist results in the private freeze record.
- After independent adjudication, make the normalized JSONL and roster read-only, record approvals and SHA-256 using `shasum -a 256`, and give a separate custodian a copy of the checksum. Freeze the scores, model and adapter identity, parameters, prompt and comparison plan from development data. Log author, reviewer, freeze and access events using the project's private records.
- Release an input-only evaluation view to the inference operator only after project-owner authorization and the frozen comparison plan. Deliver sealed predictions to the adjudicator to score against the private gold labels. Record who authorized the run, which exact model and roster were used, and any controlled disclosures. The Phase 2A measured CLI is scoped to development. Final execution uses a separately authorized procedure.

Keep real final cases and resources out of assessor calibration, review triage and rules authoring. The independent final benchmark still requires separate human review and authorization, with its own dataset and split checksums.

The local dummy rehearsal exercised overlap rejection, the checksum freeze, and the input-only release and reviewer return under one local account. [Handoff rehearsal results](../reports/private-benchmark-handoff-rehearsal.md)
