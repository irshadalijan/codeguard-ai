"""Render a local review worksheet without changing any review status."""

import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import Field

from codeguard.data.io import write_json, write_jsonl, write_text
from codeguard.data.validation import Audit, record_checksum
from codeguard.schemas.dataset import Contract, Identifier, Record, Text


class FamilyNote(Contract):
    recommendation: Literal["approve", "revise", "reject"]
    ambiguity: Text


class ReviewPlan(Contract):
    first: list[Identifier] = Field(default_factory=list)
    families: dict[Identifier, FamilyNote] = Field(default_factory=dict)


def _block(value: str, language: str = "text") -> str:
    fence = "`" * max(3, max(map(len, re.findall(r"`+", value)), default=0) + 1)
    return f"{fence}{language}\n{value}\n{fence}\n"


def write_review_report(
    path: Path, rows: list[Record], *, review_notes: dict[str, FamilyNote] | None = None
) -> None:
    families = defaultdict(list)
    for row in sorted(rows, key=lambda item: (item.fixture_family_id, item.id)):
        if row.verification.status == "pending" or review_notes is not None:
            families[row.fixture_family_id].append(row)
    report = [
        "# Human review worksheet",
        "Enter each human decision for a pending case in the JSONL queue using its matching ID and checksum.",
    ]
    for family, items in families.items():
        report.append(f"## {family}")
        note = review_notes.get(family) if review_notes is not None else None
        if note is not None:
            report.append(note.ambiguity)
        for row in items:
            report.extend(
                (
                    f"### {row.id}",
                    f"Content SHA-256 `{record_checksum(row)}`",
                    f"Category `{row.security_category}` · Framework `{row.framework}` · "
                    f"Provenance `{row.provenance_type}` · License `{row.source_license}`",
                    "#### Application context",
                    _block(row.application_context),
                )
            )
            for snippet in row.snippets:
                numbered = "\n".join(
                    f"{line:>5} {text}"
                    for line, text in enumerate(snippet.code.splitlines(), snippet.start_line)
                )
                report.extend(
                    ("#### Source excerpt", _block(f"{snippet.path}\n{numbered}", "typescript"))
                )
            response = row.ground_truth
            report.append(f"#### Expected classification · `{response.status}`")
            for item in response.findings:
                location = item.evidence
                report.append(
                    _block(
                        f"{item.category} · severity {item.severity} · {item.cwe or 'CWE unassigned'}\n"
                        f"{location.path}:{location.start_line}-{location.end_line}\n"
                        f"Evidence: {item.explanation}\nRemediation: {item.remediation}"
                    )
                )
            if response.missing_context:
                report.extend(
                    ("Additional information needed", _block("\n".join(response.missing_context)))
                )
            if review_notes is not None:
                proposal = (
                    "approve if the named dependency is decisive"
                    if response.status == "insufficient_context"
                    else (note.recommendation if note else "revise if enforcement is only assumed")
                )
                report.append(
                    f"Review status `{row.verification.status}` · Suggested decision **{proposal}**"
                )
            if row.verification.status == "pending":
                report.append(
                    _block("Decision: approve / reject\nReviewer ID:\nDate (YYYY-MM-DD):\nNotes:")
                )
    write_text(path, "\n\n".join(report))


def write_review_batches(output: Path, audit: Audit, *, size: int, notes: dict) -> None:
    if size < 1 or output.exists() or audit.rejections:
        raise ValueError(
            "review batches require a positive size, validated data and a new directory"
        )
    plan = ReviewPlan.model_validate(notes)
    families = defaultdict(list)
    for row in audit.records:
        families[row.fixture_family_id].append(row)
    pending = {
        key
        for key, siblings in families.items()
        if any(row.verification.status == "pending" for row in siblings)
    }
    priority = ("injection", "authentication_jwt", "secrets_configuration")
    initial = list(dict.fromkeys(key for key in plan.first if key in pending))
    tail = sorted(
        pending - set(initial),
        key=lambda key: (
            min(
                (
                    priority.index(r.security_category)
                    for r in families[key]
                    if r.security_category in priority
                ),
                default=len(priority),
            ),
            key,
        ),
    )
    ordered = initial + tail
    indexed = []
    output.mkdir(parents=True)
    for position in range(0, len(ordered), size):
        keys = ordered[position : position + size]
        batch = f"batch-{position // size + 1:02}"
        rows = [row for key in keys for row in families[key]]
        queue = [row for row in rows if row.verification.status == "pending"]
        write_review_report(output / batch / "review.md", rows, review_notes=plan.families)
        write_jsonl(
            output / batch / "review-queue.jsonl",
            (
                {
                    "id": row.id,
                    "record_sha256": record_checksum(row),
                    "verification": {"status": "pending"},
                }
                for row in queue
            ),
        )
        indexed.append({"batch": batch, "families": keys, "pending_records": len(queue)})
    write_json(output / "index.json", {"dataset_sha256": audit.checksum, "batches": indexed})
    index = [
        "| Batch | Families | Pending records |",
        "| --- | --- | ---: |",
    ]
    index.extend(
        f"| [{item['batch']}]({item['batch']}/review.md) | {', '.join(item['families'])} | {item['pending_records']} |"
        for item in indexed
    )
    write_text(
        output / "README.md",
        "# Pending human review batches\n\n"
        "Review one batch at a time and record only explicit human decisions.\n\n"
        + "\n".join(index),
    )
