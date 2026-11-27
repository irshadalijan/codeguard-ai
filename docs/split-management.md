# Frozen pilot splits

Use the split manifest paired with the exact source JSONL. The immutable source hash covers code, labels and review metadata. The manifest records each record's family, source project, provenance digest, content digest and approval indicator, the split for each family and project, the splitting policy, and the parent manifest digest. The parent digest is computed over its canonical JSON object. Inference and standalone integrity checks use the SHA-256 of the actual split file bytes.

The Phase 2A pilot starts from the previously published v0.2.1 assignments. The v0.2.2 manifest extends the same `pilot-v1` split version and retains every prior record assignment. Both have 129 train and 33 development records. Files are versioned per dataset snapshot even when the assignment version stays constant.

| Change | Procedure |
| --- | --- |
| New approvals or corrected content on existing IDs | Write a new JSONL snapshot, then extend its parent split. Existing family, project and provenance membership stays fixed. Freeze corrected content as pending before applying a new checksum-bound approval. An extension rejects changed content marked approved. |
| New independent records or families | Extend the parent using the same policy and version. Related components inherit any existing split. The seeded splitter proposes assignments for independent components. Record category and status coverage after extension. |
| Newly discovered cross-split relationship | Hold the candidate snapshot for review. A near-duplicate link across historical assignments, a conflicting membership, or an exact duplicate prevents extension. |
| Intentional full repartition | Record the reason, provide the prior manifest and choose a distinct version. A derived version can change the policy for new independent groups while retaining all historical assignments. Requalify the candidate under the new policy. |

The exact dataset hash and membership checks apply when loading a frozen split. Re-audit at the threshold in that manifest. Main corpus exports require `--complete-families --split-manifest` and inference uses qualified development families from a verified split. The legacy individual-record workflow is still available for earlier development artifacts.

```bash
uv run --locked codeguard freeze-split datasets/fixtures/pilot-v0.2.2.jsonl \
  --parent configs/pilot-v0.2.1-split-v1.json --version pilot-v1 \
  --output "$WORK/pilot-v0.2.2-split-v1.json" --report "$WORK/split-coverage.json"
```

For a replacement, use a new output path, a new `--version`, the prior `--parent`, and an explicit `--reason`. Do not use a historical development case for training in a comparison that relied on its prior held-out status. The private final benchmark has a separate freeze and approval process. [Final benchmark protocol](blind-benchmark-design.md)
