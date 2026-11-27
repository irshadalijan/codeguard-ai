# Revised Phase 2A verification report

The original pilot versions and human approvals are unchanged. The evidence workflow was evaluated locally against [pilot v0.2.2](../datasets/fixtures/pilot-v0.2.2.jsonl) and the existing [frozen pilot-v1 split](../configs/pilot-v0.2.2-split-v1.json). The dataset has 162 records in 54 families and a 129 train / 33 development split.

| Measure | Result |
| --- | ---: |
| Human-approved records and fully approved families | 21 / 7 |
| Automatically qualified records and families | 3 / 1 |
| Qualified train / development records | 15 / 9 |
| Pending human review status | 141 |
| Unverified records requiring semantic evidence or review | 138 |
| Additional QC records at the default family sampling rate | 3 |
| Expected total review workload with current evidence and sampling | 141 records / 47 families |
| Model assessments received | 0 |

The one automatic family is Bookmobile stops. The rule establishes its stated integer timetable contract. Human attribution is unchanged. The default 20% family sample rounds up to one family, so the initial pilot workload does not shrink. Lower workload requires additional reusable semantic rules with independently reviewed evidence or additional human adjudication. Agreement between AI assessors does not change this gate. See [policy and reference-set limitations](../docs/automated-verification.md).

The qualified development set still has three independent families and no injection, authentication or sensitive data exposure records. Mock assessment exercised the nine owner-reviewed reference records, without quality or calibration figures. The reference seed needs independent expansion before any reliability claim. Authoring a final benchmark or executing any live, remote or trained model work requires separate authorization.

## Local reproduction

```bash
DATA=datasets/fixtures/pilot-v0.2.2.jsonl
SPLIT=configs/pilot-v0.2.2-split-v1.json
REF=configs/pilot-v0.2.2-assessment-reference.json
WORK=$(mktemp -d)
uv run --locked codeguard assess-mock "$DATA" --split-manifest "$SPLIT" --output "$WORK/mock.json"
uv run --locked codeguard qualify "$DATA" --split-manifest "$SPLIT" --assessment "$WORK/mock.json" --review-queue "$WORK/review.jsonl" --report "$WORK/qualification.json"
uv run --locked codeguard measure-assessment "$DATA" --split-manifest "$SPLIT" --reference "$REF" --assessment "$WORK/mock.json"
```

The machine report records policy, Python and validation library versions, implementation and input digests, supporting checks, receipt identities and disagreement denominators. The default split retains 12 human-approved train and nine human-approved development records. The three automatically qualified train records add coverage in input validation. A training or model-quality recommendation requires unresolved coverage and evaluation gates to be addressed.

The locked suite passed 82 tests. Ruff lint and formatting passed. Two local complete-family DatasetDict dry runs produced 18 byte-identical files across different hash seeds and passed artifact integrity verification. They retained the existing 129 train and 33 development source assignments and exported 15 and 9 qualified records, respectively.
