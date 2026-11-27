# Dataset specification v0.1

One case per UTF-8 JSONL line. Models reject unknown fields, wrong JSON types, duplicate object keys and contradictory response states. `codeguard validate` reports line numbers and issue types. The historical [v0.1 pilot](../datasets/fixtures/pilot-v0.1.jsonl) and the code-grounded [v0.2 pilot](../datasets/fixtures/pilot-v0.2.jsonl) share the same wire schema. See the [fixture standards](fixture-engineering-guidelines.md).

The [v0.2.1 review snapshot](../datasets/fixtures/pilot-v0.2.1.jsonl) uses the same schema and IDs as v0.2 and records the first two rounds of human review. Use one revision per run. The [review report](../reports/pilot-v0.2-human-review.md) records both dataset digests.

| Field | Contract |
| --- | --- |
| `id`, `fixture_family_id`, `source_project_id` | Stable lowercase identifiers. Use opaque record IDs so prediction requests cannot infer the expected outcome from the ID. A family groups related fixtures. A project groups examples sharing source origin. |
| `source_revision`, `source_license`, `provenance_type`, `source_url` | Project-owned synthetic fixtures use Apache 2.0 and can use a null revision. Documented examples require a reusable license from the supported SPDX list, pinned source revision and public HTTPS source URL. A schema pass cannot establish legal rights or label accuracy. |
| `language`, `framework`, `security_category` | Supported languages are TypeScript and JavaScript. Frameworks are NestJS, Express, Fastify and Node.js. Categories are authentication/JWT, access control, injection, input validation, sensitive data exposure, and secrets/configuration. |
| `snippets`, `application_context` | Snippets have normalized project-relative POSIX paths, 1-based starting lines and nonblank code. Each path appears once per record. Context describes the effective controls and any omitted boundaries. |
| `verification`, `ground_truth` | Review metadata and a structured answer using the contract below. |

Example input with an incomplete security boundary:

```json
{
  "id": "example-session-uncertain",
  "fixture_family_id": "example-session",
  "source_project_id": "synthetic-example-session",
  "source_revision": null,
  "source_license": "Apache-2.0",
  "provenance_type": "synthetic",
  "language": "typescript",
  "framework": "nestjs",
  "security_category": "authentication_jwt",
  "snippets": [{"path": "src/session.ts", "start_line": 4, "code": "export type SessionPolicy = { issuer?: string };"}],
  "application_context": "The runtime issuer checks are absent from the review packet.",
  "verification": {"status": "pending"},
  "ground_truth": {
    "status": "insufficient_context",
    "findings": [],
    "missing_context": ["Runtime issuer verification policy"]
  }
}
```

A `findings` response has one or more findings and empty `missing_context`. Each finding carries a category, optional CWE, severity, inclusive evidence range, rationale, and remediation. Evidence must fall inside a supplied snippet. A `no_findings` response has empty findings and missing context. An `insufficient_context` response has empty findings and one or more specific missing items. Repeated ground-truth findings keyed by category, path, and range are rejected.

## Validation, splitting and replay

Exact duplicates use a SHA-256 of normalized snippet texts and application context, independent of row IDs, paths, and label. Validation rejects all rows participating in an exact-content or ID collision. Near-duplicates use Jaccard similarity over lexical five-token shingles of code, with a default threshold of 0.82. The check also compares individual snippets with at least 12 lexical tokens when either record spans multiple files, so extra files cannot hide a near match in a shared snippet. Audit the flagged pairs before using the data.

The seeded splitter assigns the full validated source before filtering by review status. This keeps connected components of family, source project and flagged near matches together, including links through ineligible rows, and preserves membership as approvals arrive. It chooses train and development sizes approximately while maintaining category coverage where groups permit. A regular export requires approved rows in each assigned split. Private holdout checks also reject shared record IDs, families, projects, exact content and flagged near matches. The holdout is checked separately and excluded from prepared outputs.

A regular export requires `--assets` and uses the pinned official tokenizer to enforce `--max-length` on each approved conversation after rendering. An approved record with unresolved documented provenance or an over-budget conversation aborts publication of the package. Documented provenance requires an immutable 40- or 64-hex revision and a public-style HTTPS source reference. Human reviewers still verify rights and source authenticity. Pending and rejected decisions are excluded and reported by record ID. Use `--rejects PATH` outside the export directory for a machine-readable rejection or quarantine report. Successful packages contain `quality.json`. Dry-run packages may include pending or over-budget records and carry `training_eligible: false`.

The optional Halo DatasetDict contains only `train` and `validation`. Its export includes `halo-data-settings.json`, a configuration fragment with the package-relative path `./halo-dataset`, `messages` conversation field, completion settings and `test_size: null`. Preserve the null split size when adapting the recipe. If Halo runs from another directory, resolve the dataset path against the exported package and use its mapped container path. [Inspected Halo loader](https://github.com/whitecircle/halo/blob/9f32a5f707f0580d5fa0ced4182c52706e817c9f/halo/data/sources/loading.py)

Later, consider roughly 10% general instruction-following replay by example count in the training split only. Pin its license, source revision, tokenizer and sampling seed, and audit overlap with all security splits. Report actual example and token shares and compare a development run with an otherwise identical no-replay baseline. Phase 1 adds no replay data.

## Phase 2A qualification and frozen membership

The [v0.2.2 candidate](../datasets/fixtures/pilot-v0.2.2.jsonl) preserves the same IDs and the 21 approved labels from v0.2.1. Main contrastive export requires at least one of each status and verified eligibility for every participating sibling. A valid human approval or a scoped deterministic semantic rule can establish eligibility. Incomplete or ineligible families are excluded and reported separately from individual approvals. AI assessments remain advisory. The separate verification document binds the exact snapshot and records methods without altering human attribution. [Automated verification](automated-verification.md) The individual workflow is retained for legacy artifacts. Main exports use `prepare --complete-families --split-manifest`.

Create a new JSONL snapshot when evidence or review metadata changes. Use the existing checksum-bound review workflow and extend the prior split manifest. Exact current dataset bytes and provenance must match the manifest used for export or inference. Hold out the independent final benchmark separately. [Split management](split-management.md) · [Qualification report](../reports/dataset-qualification-report.md)
