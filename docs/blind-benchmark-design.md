# Private final benchmark protocol

Target approximately **150 cases from about 50 independently authored families**. Balance the six security categories and the three statuses where feasible. Use different repositories or synthetic source projects, control placement, frameworks, terminology, and implementations from any training or development corpus. Include multi-file service/controller/policy chains, difficult secure cases, and cases where surrounding context changes the answer. Require human-reviewed gold labels with narrowly justified spans and an adjudication note for disagreements.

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
