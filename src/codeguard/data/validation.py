"""Validate, de-duplicate and describe an immutable source dataset."""

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from ipaddress import ip_address
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from codeguard.data.io import decode_json, jsonl_rows, sha256_json
from codeguard.formatting.messages import ReservedControl, check_reserved
from codeguard.schemas.dataset import Record, ReviewDecision


@dataclass(frozen=True)
class Rejection:
    line: int
    code: str
    detail: str


@dataclass(frozen=True)
class NearDuplicate:
    first_id: str
    second_id: str
    similarity: float
    within_family: bool


@dataclass
class Audit:
    checksum: str
    records: list[Record] = field(default_factory=list)
    rejections: list[Rejection] = field(default_factory=list)
    near_duplicates: list[NearDuplicate] = field(default_factory=list)
    threshold: float = 0.82

    def report(self) -> dict:
        return {
            "dataset_sha256": self.checksum,
            "valid_records": len(self.records),
            "rejected_rows": len({item.line for item in self.rejections}),
            "fixture_families": len({row.fixture_family_id for row in self.records}),
            "source_projects": len({row.source_project_id for row in self.records}),
            "by_category": dict(Counter(row.security_category for row in self.records)),
            "by_status": dict(Counter(row.ground_truth.status for row in self.records)),
            "by_framework": dict(Counter(row.framework for row in self.records)),
            "by_provenance": dict(Counter(row.provenance_type for row in self.records)),
            "by_license": dict(Counter(row.source_license for row in self.records)),
            "by_review": dict(Counter(row.verification.status for row in self.records)),
            "missing_context_records": sum(
                bool(row.ground_truth.missing_context) for row in self.records
            ),
            "missing_context_items": sum(
                len(row.ground_truth.missing_context) for row in self.records
            ),
            "missing_context_by_category": dict(
                Counter(
                    row.security_category
                    for row in self.records
                    if row.ground_truth.missing_context
                )
            ),
            "near_duplicate_pairs": [asdict(pair) for pair in self.near_duplicates],
        }


def record_checksum(record: Record) -> str:
    return sha256_json(record.model_dump(mode="json", exclude={"verification"}))


def _clean(value: str) -> str:
    return "\n".join(line.rstrip() for line in value.splitlines()).strip()


def content_checksum(record: Record) -> str:
    return sha256_json(
        {
            "snippets": sorted(_clean(snippet.code) for snippet in record.snippets),
            "context": _clean(record.application_context),
        }
    )


def _shingles(tokens: list[str]) -> set[tuple[str, ...]]:
    if len(tokens) < 5:
        return {tuple(tokens)}
    return {tuple(tokens[index : index + 5]) for index in range(len(tokens) - 4)}


def _fingerprint(record: Record) -> tuple[set[tuple[str, ...]], list[set[tuple[str, ...]]]]:
    whole: set[tuple[str, ...]] = set()
    files = []
    for snippet in record.snippets:
        tokens = re.findall(r"[A-Za-z_$][\w$]*|\d+|[^\s]", snippet.code)
        grams = _shingles(tokens)
        whole.update(grams)
        if len(tokens) >= 12:
            files.append(grams)
    return whole, files


def _jaccard(a: set[tuple[str, ...]], b: set[tuple[str, ...]]) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def near_duplicates(records: list[Record], threshold: float) -> list[NearDuplicate]:
    fingerprints = [
        (record, _fingerprint(record)) for record in sorted(records, key=lambda row: row.id)
    ]
    result = []
    for (first, (a, a_files)), (second, (b, b_files)) in combinations(fingerprints, 2):
        similarity = _jaccard(a, b)
        if similarity < threshold and (len(first.snippets) > 1 or len(second.snippets) > 1):
            similarity = max(
                similarity,
                max((_jaccard(left, right) for left in a_files for right in b_files), default=0.0),
            )
        if similarity >= threshold:
            result.append(
                NearDuplicate(
                    first.id,
                    second.id,
                    round(similarity, 6),
                    first.fixture_family_id == second.fixture_family_id,
                )
            )
    return result


def audit_dataset(path: Path, *, threshold: float = 0.82) -> Audit:
    if not 0 < threshold <= 1:
        raise ValueError("near-duplicate threshold must be in (0, 1]")
    checksum = hashlib.sha256()
    audit = Audit(checksum="", threshold=threshold)
    valid = {}
    ids: dict[str, list[int]] = defaultdict(list)
    contents: dict[str, list[int]] = defaultdict(list)
    for line, raw in jsonl_rows(path):
        checksum.update(raw)
        try:
            row = Record.model_validate(decode_json(raw))
            check_reserved(row.model_dump(mode="json"))
        except ValidationError as error:
            detail = ", ".join(
                ".".join(map(str, issue["loc"])) + " (" + issue["type"] + ")"
                for issue in error.errors(include_input=False, include_url=False)
            )
            audit.rejections.append(Rejection(line, "schema", detail))
        except (ValueError, RecursionError) as error:
            detail = (
                "found a reserved model-control token"
                if isinstance(error, ReservedControl)
                else "expected strict UTF-8 JSON"
            )
            audit.rejections.append(Rejection(line, "content", detail))
        else:
            valid[line] = row
            ids[row.id].append(line)
            contents[content_checksum(row)].append(line)
    audit.checksum = checksum.hexdigest()
    if not valid and not audit.rejections:
        audit.rejections.append(Rejection(0, "empty", "dataset contains no records"))
    for code, groups in (("duplicate_id", ids), ("duplicate_content", contents)):
        for peers in groups.values():
            if len(peers) > 1:
                detail = "conflicting rows " + ", ".join(map(str, peers))
                audit.rejections.extend(Rejection(line, code, detail) for line in peers)
    rejected = {item.line for item in audit.rejections}
    audit.records = [row for line, row in valid.items() if line not in rejected]
    audit.rejections.sort(key=lambda item: (item.line, item.code))
    audit.near_duplicates = near_duplicates(audit.records, threshold)
    return audit


def pinned_source_metadata(row: Record) -> bool:
    if row.provenance_type == "synthetic":
        return True
    if not row.source_url or not re.fullmatch(
        r"[0-9a-f]{40}|[0-9a-f]{64}", row.source_revision or ""
    ):
        return False
    host = (urlsplit(row.source_url).hostname or "").rstrip(".")
    try:
        return ip_address(host).is_global
    except ValueError:
        return "." in host and not host.endswith(
            (".localhost", ".local", ".internal", ".test", ".invalid", ".example")
        )


def apply_reviews(records: list[Record], decisions: list[ReviewDecision]) -> list[Record]:
    available = {row.id: row for row in records}
    reviewed = {}
    for decision in decisions:
        row = available.get(decision.id)
        if row is None or decision.id in reviewed:
            raise ValueError("review decisions require distinct existing record IDs")
        if row.verification.status != "pending" or record_checksum(row) != decision.record_sha256:
            raise ValueError(f"review targets a non-pending or changed record: {row.id}")
        payload = row.model_dump(mode="json")
        payload["verification"] = decision.verification.model_dump(mode="json")
        updated = Record.model_validate(payload)
        check_reserved(updated.model_dump(mode="json"))
        reviewed[row.id] = updated
    return [reviewed.get(row.id, row) for row in records]
