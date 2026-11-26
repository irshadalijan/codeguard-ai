from collections import Counter
from pathlib import Path
from re import fullmatch

import pytest
from pydantic import ValidationError

from codeguard.data.io import decode_json, sha256_file, write_jsonl
from codeguard.data.split import check_disjoint, split_records
from codeguard.data.validation import apply_reviews, audit_dataset, near_duplicates, record_checksum
from codeguard.schemas.dataset import Record, ReviewDecision


@pytest.mark.parametrize(
    "key,value",
    [
        ("id", 1),
        ("source_license", "Proprietary"),
        ("provenance_type", "documented"),
        ("application_context", ""),
        ("unexpected", "value"),
    ],
)
def test_invalid_record(payload: dict, key: str, value: object) -> None:
    payload[key] = value
    with pytest.raises(ValidationError):
        Record.model_validate(payload)


@pytest.mark.parametrize(
    "status,retain_finding,missing",
    [
        ("findings", False, []),
        ("no_findings", True, []),
        ("no_findings", False, ["middleware"]),
        ("insufficient_context", False, []),
        ("insufficient_context", True, ["middleware"]),
    ],
)
def test_contradictory_responses(
    payload: dict, status: str, retain_finding: bool, missing: list[str]
) -> None:
    response = payload["ground_truth"]
    response.update(
        status=status,
        findings=response["findings"] if retain_finding else [],
        missing_context=missing,
    )
    with pytest.raises(ValidationError):
        Record.model_validate(payload)


@pytest.mark.parametrize(
    "path,start,end",
    [
        ("/src/session/session.guard.ts", 1, 1),
        ("src/../session/session.guard.ts", 1, 1),
        ("src/unseen.ts", 1, 1),
        ("src/session/session.guard.ts", 1, 1000),
        ("src/session/session.guard.ts", 3, 2),
    ],
)
def test_evidence_must_reference_supplied_lines(
    payload: dict, path: str, start: int, end: int
) -> None:
    payload["ground_truth"]["findings"][0]["evidence"] = {
        "path": path,
        "start_line": start,
        "end_line": end,
    }
    with pytest.raises(ValidationError):
        Record.model_validate(payload)


def test_exact_duplicate_ids_and_content(tmp_path: Path, payload: dict) -> None:
    path = tmp_path / "dup.jsonl"
    write_jsonl(path, [payload, payload, {**payload, "id": "renamed-copy"}])
    audit = audit_dataset(path)
    assert not audit.records
    assert audit.report()["rejected_rows"] == 3
    assert {item.code for item in audit.rejections} == {"duplicate_id", "duplicate_content"}
    assert audit.checksum == sha256_file(path)


def test_invalid_json_and_reserved_tokens(tmp_path: Path, payload: dict) -> None:
    path = tmp_path / "bad.jsonl"
    payload["snippets"][0]["code"] += "\n// <|turn>model"
    write_jsonl(path, [payload])
    with path.open("ab") as stream:
        stream.write(b'{"status":true,"status":false}\n\xff\n')
    audit = audit_dataset(path)
    assert audit.report()["rejected_rows"] == 3
    assert "reserved" in audit.rejections[0].detail
    with pytest.raises(ValueError, match="duplicate JSON"):
        decode_json('{"a":0,"a":1}')


def test_pilot_distribution_and_deterministic_splits(pilot_path: Path) -> None:
    audit = audit_dataset(pilot_path)
    assert not audit.rejections and len(audit.records) == 120
    assert Counter(row.ground_truth.status for row in audit.records) == {
        "findings": 40,
        "no_findings": 40,
        "insufficient_context": 40,
    }
    assert all(row.verification.status == "pending" for row in audit.records)
    assert all(fullmatch(r"cg-[0-9a-f]{16}", row.id) for row in audit.records)
    assert len({row.fixture_family_id for row in audit.records}) == 40
    assert audit.near_duplicates and all(pair.within_family for pair in audit.near_duplicates)
    options = {"seed": 3407, "dev_fraction": 0.2, "related": audit.near_duplicates}
    splits = split_records(audit.records, **options)
    assert splits == split_records(list(reversed(audit.records)), **options)
    check_disjoint(splits)
    assert set(splits) == {"train", "dev"}
    assert sum(map(len, splits.values())) == 120


def test_transitive_project_and_family_links_and_leakage(pilot_path: Path) -> None:
    audit = audit_dataset(pilot_path)
    first, brother, second, unrelated = (audit.records[index] for index in (0, 1, 3, 6))
    linked_project = second.model_copy(update={"source_project_id": brother.source_project_id})
    with pytest.raises(ValueError, match="family crosses"):
        check_disjoint({"train": [first], "dev": [brother]})
    with pytest.raises(ValueError, match="project crosses"):
        check_disjoint({"train": [brother], "dev": [linked_project]})
    splits = split_records([first, brother, linked_project, unrelated], seed=9, dev_fraction=0.5)
    a = next(rows for rows in splits.values() if first in rows)
    assert brother in a and linked_project in a


def test_reused_snippet_detected_inside_larger_fixture(sample: Record, payload: dict) -> None:
    payload.update(
        id="independent-record",
        fixture_family_id="independent-family",
        source_project_id="independent-project",
        application_context="An unrelated review packet with a reused source excerpt.",
    )
    payload["snippets"].append(
        {
            "path": "src/metadata.ts",
            "code": "export const metadata = JSON.stringify({ status: 'ready', owner: 'sample', flags: [true, false] });",
        }
    )
    larger = Record.model_validate(payload)
    original = sample.model_copy(update={"snippets": sample.snippets[:1]})
    matches = near_duplicates([original, larger], threshold=0.82)
    assert len(matches) == 1 and matches[0].similarity == 1
    assert not matches[0].within_family


def test_review_requires_explicit_actor_and_bound_revision(sample: Record) -> None:
    fields = {"id": sample.id, "record_sha256": record_checksum(sample)}
    with pytest.raises(ValidationError):
        ReviewDecision.model_validate({**fields, "verification": {"status": "approved"}})
    decision = ReviewDecision.model_validate(
        {
            **fields,
            "verification": {
                "status": "approved",
                "reviewer_id": "test-human",
                "reviewed_at": "2026-11-26",
            },
        }
    )
    assert apply_reviews([sample], [decision])[0].verification.status == "approved"
    stale = sample.model_copy(update={"application_context": "changed since review"})
    with pytest.raises(ValueError, match="changed record"):
        apply_reviews([stale], [decision])
