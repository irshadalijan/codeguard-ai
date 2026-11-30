# CodeGuard-Bench independent authoring brief

Commission six independently authored fixture families for the first private batch, one per security category. Each family contributes one `findings`, one `no_findings`, and one `insufficient_context` record, for 18 cases if all pass review. If the first review window can support four families, start with authentication and JWT, access control, injection, and sensitive-data exposure. Fill the input-validation and configuration slots in the next batch. This is the first batch toward the private benchmark target. [Private benchmark protocol](blind-benchmark-design.md)

## Category coverage

| Category | Evidence the author should make reviewable |
| --- | --- |
| Authentication and JWT | Trace a trusted authentication decision into the service or route that uses it. Supply the effective verification policy and the origin of identity or claims where those facts determine the result. |
| Access control | Trace the verified actor, the resource's actual owner or scope, and the authorization decision at the read or update boundary. |
| Injection | Show where a static consumer distinguishes input data from syntax or structure. Use inert plans or binding metadata with no execution adapter. |
| Input validation | State the expected type, domain, bound, or relationship between fields. Show what the application accepts or rejects at the consumer. |
| Sensitive-data exposure | Trace a restricted field into the projection or serialization boundary and identify the audience permitted to receive it. |
| Secrets and configuration | Trace an effective setting or symbolic secret reference into the consumer. Use fictitious values and offline policy descriptors. |

Select different domains and control placements from the development pilot. Target at least four multi-file families in the six-family batch, with excerpts that trace a control into the boundary that applies it. Give protected siblings realistic distractors, such as a safe helper whose purpose becomes clear at its caller. Preserve the same relevant business contract across siblings. Vary excerpt lengths without adding filler. Avoid file names, comments, and phrasing that signal the answer. [Fixture standards](fixture-engineering-guidelines.md)

## Evidence and submission

- Create original static TypeScript or JavaScript excerpts from independently chosen scenarios under the supported schema. Assign an opaque ID to each record. Give each family its own family and source-project IDs, shared by its siblings. Document author, license, and provenance in a private source manifest. Supply a pinned source revision and rights evidence for any reused material. Keep live targets, real credentials, personal data, exploit payloads, and runnable vulnerable integrations out of the packet. [Dataset contract](dataset-specification.md)
- Supply a contract the reviewer can apply from the case itself. State the authorized actor, audience, input constraints, or policy that matters. Trace enough surrounding code to show that the control reaches the read, write, admission, serialization, or configuration decision. Use normalized relative paths and original line coordinates. Keep unrelated changes stable across siblings.
- For `findings`, cite the smallest inclusive range that supports each distinct finding inside a supplied excerpt. Explain the causal link to the consumer and give a defensive fix. Assign severity to the demonstrated impact and include a CWE when the root cause supports it. For `no_findings`, provide enough evidence to establish the protection at the named boundary and leave both finding and missing-context lists empty. For `insufficient_context`, retain the surrounding code and omit the specific control needed to decide. Name that missing artifact and why it is decisive. [Labeling guide](labeling-guidelines.md)
- Submit the case inputs, proposed labels, and private source manifest to the custodian. The custodian normalizes them into schema-valid JSONL with pending review status. Keep the proposed answers apart from the input packet used for independent annotation. Human decisions bind to the exact reviewed row checksum.

## Independent review rubric

The reviewer writes a classification from the inputs before seeing the author's proposed answer, then checks the three siblings together. Compare the decisions and adjudicate any disagreement before freezing the family.

| Criterion | Pass condition |
| --- | --- |
| Scope and provenance | The source is rights-cleared, safe to handle, and independently authored. The app contract and permitted actor or audience are explicit where needed. |
| Enforced behavior | The supplied excerpts establish the actual behavior at the reviewed boundary, or the withheld detail makes either outcome plausible. The finding and protected cases support different conclusions under the same contract. |
| Evidence and remedy | Each finding points to the narrow decisive line or range. Severity matches the shown effect, CWE fits when supplied, and the remedy addresses the cause without breaking the legitimate path. |
| Contrastive integrity | One sibling supports each of the three statuses. The protected case retains the relevant behavior and protections. The abstention names a precise missing artifact. Names, prose, and formatting carry no obvious label cue. |
| Corpus isolation | The custodian finds no shared record, family or project IDs, exact content, or unaddressed near matches against training, development, historical pilots, or replay. The reviewer checks semantic reuse that token-based overlap checks can miss. |

**Approve** when every criterion passes for all three siblings. **Revise** when evidence, severity, wording, or a sibling can be corrected without changing the scenario's independence. Bind a new decision to the revised row checksum. **Reject** when rights, safety, or independence cannot be established, or the family cannot support a single defensible label per sibling. Keep reasons and attributed decisions in the private adjudication log.

## Custody and freeze

1. Keep the authoring and adjudication folders access-controlled outside Git. Give the independent reviewer input access before revealing the author's proposal. Give model and prompt development staff neither examples nor labels. Use the frozen v0.2.18 training and development data for development work. The smoke test continues to use frozen v0.2.11.
2. Run `codeguard validate` on the normalized candidate. Run `codeguard check-holdout` against the public pilot versions and each effective training, development, and replay corpus in compatible schema. Record all comparison digests and resolve any overlap before approval. The existing check covers IDs, exact content, and code similarity. [Verified rehearsal](../reports/private-benchmark-handoff-rehearsal.md)
3. After all siblings are approved, seal the normalized JSONL and ordered roster with SHA-256. Record schema version, provenance and review revisions, approval records, category and status totals, and the exact bytes in the private custody log. Release only the input packet after the comparison plan is frozen and the owner authorizes evaluation. The adjudicator retains the labels and joins sealed predictions by opaque ID. [Scoring and preregistration](benchmark-methodology.md)
