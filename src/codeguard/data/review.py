"""Render a local review worksheet without changing any review status."""

import re
from collections import defaultdict
from pathlib import Path

from codeguard.data.io import write_text
from codeguard.data.validation import record_checksum
from codeguard.schemas.dataset import Record


def _block(value: str, language: str = "text") -> str:
    fence = "`" * max(3, max(map(len, re.findall(r"`+", value)), default=0) + 1)
    return f"{fence}{language}\n{value}\n{fence}\n"


def write_review_report(path: Path, rows: list[Record]) -> None:
    families = defaultdict(list)
    for row in sorted(rows, key=lambda item: (item.fixture_family_id, item.id)):
        if row.verification.status == "pending":
            families[row.fixture_family_id].append(row)
    report = [
        "# Human review worksheet",
        "Pending cases only. Enter each human decision in the JSONL queue using the matching ID and checksum.",
    ]
    for family, items in families.items():
        report.append(f"## {family}")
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
            report.append(
                _block("Decision: approve / reject\nReviewer ID:\nDate (YYYY-MM-DD):\nNotes:")
            )
    write_text(path, "\n\n".join(report))
