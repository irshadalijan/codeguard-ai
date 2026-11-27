"""Select whole reviewed contrastive families and audit excluded families."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from codeguard.data.diagnostics import diagnose
from codeguard.data.io import sha256_json
from codeguard.data.validation import Audit, near_duplicates
from codeguard.formatting.gemma import GemmaAssets, summarize_lengths
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import STATUSES, Record
from codeguard.schemas.verification import RecordVerification


@dataclass(frozen=True)
class Qualification:
    records: list[Record]
    individually_approved: int
    families: int
    excluded: list[dict]

    def report(self) -> dict:
        human_qualified = sum(row.verification.status == "approved" for row in self.records)
        return {
            "families": self.families,
            "qualified_families": self.families - len(self.excluded),
            "qualified_records": len(self.records),
            "individually_approved_records": self.individually_approved,
            "individually_approved_excluded": self.individually_approved - human_qualified,
            "qualified_human_approved_records": human_qualified,
            "qualified_automatic_records": len(self.records) - human_qualified,
            "excluded_families": self.excluded,
        }


def qualify_families(
    records: list[Record], verification: dict[str, RecordVerification] | None = None
) -> Qualification:
    families = defaultdict(list)
    for row in records:
        families[row.fixture_family_id].append(row)

    excluded = []
    qualified = set()
    for key, rows in sorted(families.items()):
        missing = sorted(set(STATUSES) - {row.ground_truth.status for row in rows})
        counts = Counter(row.verification.status for row in rows)
        ineligible = [
            row.id
            for row in rows
            if not (
                verification[row.id].admissible
                if verification is not None
                else row.verification.status == "approved"
            )
        ]
        if missing or ineligible:
            excluded.append(
                {
                    "family": key,
                    "missing_statuses": missing,
                    "review_counts": dict(counts),
                    "ineligible_record_ids": sorted(ineligible),
                    "excluded_record_ids": sorted(row.id for row in rows),
                }
            )
        else:
            qualified.add(key)
    return Qualification(
        [row for row in records if row.fixture_family_id in qualified],
        sum(row.verification.status == "approved" for row in records),
        len(families),
        excluded,
    )


def qualification_report(
    audit: Audit,
    *,
    threshold: float,
    assets: GemmaAssets | None,
    max_length: int,
    verification: dict[str, RecordVerification] | None = None,
) -> dict:
    if audit.rejections or max_length < 1:
        raise ValueError("qualification needs a valid dataset and positive token budget")
    subsets = {}
    for status in ("approved", "pending", "rejected"):
        rows = [row for row in audit.records if row.verification.status == status]
        if not rows:
            continue
        subset = Audit(
            sha256_json([row.model_dump(mode="json") for row in rows]),
            records=rows,
            near_duplicates=near_duplicates(rows, threshold),
            threshold=threshold,
        )
        spans = [
            f.evidence.end_line - f.evidence.start_line + 1
            for row in rows
            for f in row.ground_truth.findings
        ]
        lengths = (
            {
                row.id: len(assets.encode(halo_conversation(row)["messages"]).input_ids)
                for row in rows
            }
            if assets
            else {}
        )
        group_lengths = defaultdict(list)
        for row in rows:
            group_lengths[row.fixture_family_id].append(
                (
                    row.ground_truth.status,
                    sum(len(snippet.code.splitlines()) for snippet in row.snippets),
                )
            )
        triplets = [
            dict(group)
            for group in group_lengths.values()
            if len(group) == len(STATUSES) and {status for status, _ in group} == set(STATUSES)
        ]
        subsets[status] = {
            "validation": subset.report(),
            "subset_checksum_encoding": "canonical_json_array",
            "shortcut_diagnostics": diagnose(subset),
            "abstention_length_cue": {
                "complete_triplets": len(triplets),
                "shorter_than_both_siblings": sum(
                    group["insufficient_context"] < min(group["findings"], group["no_findings"])
                    for group in triplets
                ),
            },
            "evidence_span_lines": dict(sorted(Counter(spans).items())),
            "token_lengths": summarize_lengths(list(lengths.values()), limit=max_length)
            if assets
            else None,
            "over_budget_ids": sorted(
                row_id for row_id, size in lengths.items() if size > max_length
            ),
        }
    review_by_id = {row.id: row.verification.status for row in audit.records}
    return {
        "dataset_sha256": audit.checksum,
        "qualification": qualify_families(audit.records, verification).report(),
        "subsets": subsets,
        "cross_review_near_duplicates": sum(
            review_by_id[pair.first_id] != review_by_id[pair.second_id]
            for pair in audit.near_duplicates
        ),
    }
