# Pilot v0.2.1 human review checkpoint

Recorded November 26, 2026. The [v0.2.1 snapshot](../datasets/fixtures/pilot-v0.2.1.jsonl) contains 162 synthetic records in 54 families. Seven families have explicit project-owner approval for all three records, for 21 approved labels. The remaining 141 are pending. Review decisions were checked against the record content digests. The public snapshot includes the approval status, reviewer alias and review date. Local worksheets and decision files stay in the ignored review directory.

| Review batch | Approved families | Pending families in the batch |
| --- | --- | --- |
| 01 | Hiking map, Parcel tracking, Locker session, Museum loan, Station locker | None |
| 02 | Cafeteria menu, Library renewals | Greenhouse tablet, Commissary audit, Bike diagnostics |

Museum loan now shows the profile feeding the JWT verifier that gates the loan-register update. Station locker now shows a server-owned grant lookup tied to the authenticated operator and the decision that gates dispatch. Each family still has an abstention record with its decisive function omitted. Both sets of revised records were approved after their content changed.

## Pending classifications

**Greenhouse tablet.** The extra factor of 1,000 in `src/greenhouse/freshness.ts:47` stretches the five-minute reauthentication window for settings edits to 83 hours and 20 minutes. The draft retains the medium finding and leaves CWE unassigned. MITRE deprecated CWE-613, and CWE-1463 describes expiration of the authenticated session itself. The shown predicate governs freshness for one operation. Enforcement on the settings mutation path would establish the impact. Two other pending draft findings, in Orchard shift and Studio workshop, still carry the deprecated CWE-613 and need separate review. [CWE-613](https://cwe.mitre.org/data/definitions/613.html) · [CWE-1463](https://cwe.mitre.org/data/definitions/1463.html)

| Pending family | Sink evidence needed | How it resolves the proposed labels |
| --- | --- | --- |
| Commissary audit | The consumer of `prepareAdjustment()`, the formatter selected by `raw-line` and `json-fields`, and the writer or collector that defines one record boundary. Provide a synthetic pre- and post-format trace showing whether the operator-entered `reason` stays inside a single encoded record. | CWE-117 is supported if the effective line writer fails to neutralize record delimiters in external fields. If the writer encodes such fields in both modes, reassess the finding. The protected case is supported when `json-fields` retains each input as data within one record. Confirm that the abstention input omits the format selection. [CWE-117](https://cwe.mitre.org/data/definitions/117.html) |
| Bike diagnostics | The logger call consuming `materializeRepairEvent()`, the effective formatter and redaction rules, and the output after those rules. Use fictitious field values and identify who can read the operations log. | Assess the technician diagnostic and customer contact fields separately. A CWE-532 finding is supported for each restricted field that reaches the log. Redaction before the write resolves that field. The protected case is supported if the sink receives only the intended job and event metadata. Confirm that the abstention input omits the projection. [CWE-532](https://cwe.mitre.org/data/definitions/532.html) |

## Verification and lineage

- The [v0.2 baseline](../datasets/fixtures/pilot-v0.2.jsonl) from Phase 1.1 remains byte-identical. Its SHA-256 is `cce72845d45cb4b46e20c425fb7215d31f7c82e2983e8c1158b9ea1a3fba76bc`. The v0.2.1 SHA-256 is `6e0479eac03032597dd0efee201d918450fa2c6eea68da462b169a9af614aafb`. The six Museum loan and Station locker revisions and the single Greenhouse tablet label change are the seven content changes. All record, family and source-project IDs are preserved.
- Train and development membership stays at 129 and 33 records with identical assignments. Of these, 12 training and 9 development labels are approved. All 147 flagged near matches are within families. The validator reported zero rejected rows and TypeScript 5.9.3 parsed all 309 supplied excerpts.
- All 55 tests and Ruff checks passed. Two tokenizer-backed dry runs with different hash seeds produced 15 byte-identical files and passed complete integrity verification. Both are marked unsuitable for training. No Phase 2 work, training or model measurement has begun.

Run from the repository root with the locked dependencies, the `tokens` and `datasetdict` extras, and the pinned tokenizer assets. [Setup](phase-1.1-review.md#reproduce)

```bash
PILOT=datasets/fixtures/pilot-v0.2.1.jsonl
RUN=$(mktemp -d)
uv run --locked codeguard validate "$PILOT" --report "$RUN/audit.json"
uv run --locked codeguard review "$PILOT" --output "$RUN/review-queue.jsonl" --report "$RUN/review.md"
uv run --locked --extra tokens --extra datasetdict codeguard prepare "$PILOT" --allow-pending --datasetdict --assets .cache/codeguard/gemma --output "$RUN/dry"
uv run --locked codeguard verify-integrity "$RUN/dry/manifest.json" --dataset "source=$PILOT" --require-complete
```
