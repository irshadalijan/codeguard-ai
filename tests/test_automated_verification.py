import hashlib
import json
from pathlib import Path

import pytest

from codeguard.cli.main import main
from codeguard.data.frozen_splits import FrozenSplit, freeze_split, resolve_frozen
from codeguard.data.io import canonical_json, sha256_file, sha256_json, write_jsonl
from codeguard.data.qualification import qualify_families
from codeguard.data.validation import audit_dataset, record_checksum
from codeguard.data.verification import selective_review, verify_dataset
from codeguard.evaluation.assessment import (
    MockAssessmentProvider,
    assess_split,
    assessment_input,
    freeze_reference,
    measure_reference,
)
from codeguard.schemas.manifest import PhaseConfig
from codeguard.schemas.verification import (
    AssessmentAnswer,
    AssessmentEntry,
    AssessmentIdentity,
    AssessmentRun,
)

SOURCE = Path("datasets/fixtures/pilot-v0.2.2.jsonl")
SPLIT = Path("configs/pilot-v0.2.2-split-v1.json")
REFERENCE = Path("configs/pilot-v0.2.2-assessment-reference.json")
CONFIG = PhaseConfig.model_validate_json(Path("configs/phase1.json").read_bytes())
AUTO = "bookmobile-stops"


@pytest.fixture(scope="module")
def pilot():
    audit = audit_dataset(SOURCE)
    frozen = FrozenSplit.model_validate_json(SPLIT.read_bytes())
    return audit, frozen, resolve_frozen(audit, frozen), sha256_file(SPLIT)


def test_objective_verification_and_unchanged_human_attribution(pilot):
    audit, _, assigned, digest = pilot
    book = {row.id for row in audit.records if row.fixture_family_id == AUTO}
    batch = verify_dataset(audit, assigned=assigned, split_sha256=digest)
    assert {
        key for key, item in batch.results.items() if item.state == "deterministically_verified"
    } == book
    assert all(batch.results[key].review_status == "pending" for key in book)
    assert all(batch.results[key].human_review_sha256 is None for key in book)
    for row in audit.records:
        result = batch.results[row.id]
        if row.verification.status == "approved":
            assert result.human_review_sha256 == sha256_json(
                row.verification.model_dump(mode="json")
            )
            assert result.state == "human_reviewed"
    report = qualify_families(audit.records, batch.results).report()
    assert report["qualified_families"] == 8
    assert report["qualified_automatic_records"] == 3
    assert report["individually_approved_records"] == 21
    assert report["individually_approved_excluded"] == 0


def copy_with_change(audit, tmp_path, selected, edit):
    values = []
    for row in audit.records:
        data = row.model_dump(mode="json")
        if row.id == selected:
            edit(data)
        values.append(data)
    path = tmp_path / "modified.jsonl"
    write_jsonl(path, values)
    result = audit_dataset(path)
    assert not result.rejections
    return result


def test_unsupported_static_rule_excludes_whole_family(pilot, tmp_path):
    audit, *_ = pilot
    row = next(
        r
        for r in audit.records
        if r.fixture_family_id == AUTO and r.ground_truth.status == "no_findings"
    )

    def edit(value):
        value["snippets"][0]["code"] = value["snippets"][0]["code"].replace(
            "return published.some((slot) => slot === minutes);", "return policy(minutes);"
        )

    revised = copy_with_change(audit, tmp_path, row.id, edit)
    batch = verify_dataset(revised)
    assert batch.results[row.id].state == "unverified"
    qualified = qualify_families(revised.records, batch.results)
    assert len(qualified.records) == 21
    queue = selective_review(
        revised.records, batch, {r.id for r in qualified.records}, sample_rate=0, seed=42
    )
    assert sum(item["family"] == AUTO for item in queue) == 3
    assert any("ineligible_sibling" in item["reasons"] for item in queue if item["family"] == AUTO)


def test_scoped_expected_label_disagreement_is_not_qualified(pilot, tmp_path):
    audit, *_ = pilot
    row = next(
        r
        for r in audit.records
        if r.fixture_family_id == AUTO and r.ground_truth.status == "findings"
    )

    def edit(value):
        value["ground_truth"]["findings"][0]["severity"] = "high"

    revised = copy_with_change(audit, tmp_path, row.id, edit)
    batch = verify_dataset(revised)
    assert batch.results[row.id].reasons == [
        "deterministic_disagreement",
        "semantic_evidence_required",
    ]
    assert batch.results[row.id].state == "disputed"
    assert len(qualify_families(revised.records, batch.results).records) == 21


def test_family_contract_drift_fails_closed(pilot, tmp_path):
    audit, *_ = pilot
    row = next(
        r
        for r in audit.records
        if r.fixture_family_id == AUTO and r.ground_truth.status == "no_findings"
    )

    def edit(value):
        value["snippets"][0]["code"] = value["snippets"][0]["code"].replace("540", "541")

    revised = copy_with_change(audit, tmp_path, row.id, edit)
    results = verify_dataset(revised).results
    assert all(
        "contrastive_contract_mismatch" in results[item.id].reasons
        for item in revised.records
        if item.fixture_family_id == AUTO
    )
    assert len(qualify_families(revised.records, results).records) == 21


def assessment_receipt(pilot, row, *, provider="test-double", agrees=True):
    audit, _, assigned, digest = pilot
    scope = next(split for split, values in assigned.items() if row in values)
    answer = (
        row.ground_truth.model_dump(mode="json")
        if agrees
        else {"status": "insufficient_context", "findings": [], "missing_context": ["test-only"]}
    )
    result = AssessmentAnswer.model_validate(
        {
            "answer": answer,
            "evidence_quality": "supported",
            "uncertainty_handling": "appropriate",
            "remediation_relevance": "relevant",
            "confidence": 0.7,
        }
    )
    return AssessmentRun(
        identity=AssessmentIdentity(
            kind="model",
            provider=provider,
            tool_version="test-only",
            model_id="test-only",
            model_revision="a" * 40,
            rubric_version="test",
            prompt_sha256="b" * 64,
        ),
        dataset_sha256=audit.checksum,
        split_sha256=digest,
        scope=scope,
        entries=[
            AssessmentEntry(
                id=row.id,
                record_sha256=record_checksum(row),
                input_sha256=sha256_json(assessment_input(row).model_dump(mode="json")),
                result=result,
                response_sha256=hashlib.sha256(
                    canonical_json(result.model_dump(mode="json")).encode()
                ).hexdigest(),
            )
        ],
    )


def test_assessor_agreement_cannot_promote_and_duplicate_provenance_fails(pilot):
    audit, _, assigned, digest = pilot
    row = next(r for r in assigned["dev"] if r.verification.status == "pending")
    first = assessment_receipt(pilot, row)
    second = assessment_receipt(pilot, row, provider="another-test-double")
    args = {"assigned": assigned, "split_sha256": digest}
    with pytest.raises(ValueError, match="duplicate assessment"):
        verify_dataset(audit, **args, assessments=(first, first))
    batch = verify_dataset(audit, **args, assessments=(first, second))
    assert batch.results[row.id].state == "ai_assessed"
    assert not batch.results[row.id].admissible
    assert len(qualify_families(audit.records, batch.results).records) == 24
    assert all(
        item["comparison_denominator"] == 1 and item["disagreements"] == 0
        for item in batch.assessments
    )


def test_dispute_routes_auto_family_but_does_not_rewrite_human_approval(pilot):
    audit, _, assigned, digest = pilot
    book = next(
        row
        for row in assigned["train"]
        if row.fixture_family_id == AUTO and row.ground_truth.status == "findings"
    )
    human = next(
        row
        for row in assigned["dev"]
        if row.verification.status == "approved" and row.ground_truth.status == "findings"
    )
    runs = tuple(assessment_receipt(pilot, row, agrees=False) for row in (book, human))
    batch = verify_dataset(audit, assigned=assigned, split_sha256=digest, assessments=runs)
    assert not batch.results[book.id].admissible
    assert batch.results[human.id].state == "disputed"
    assert batch.results[human.id].admissible
    assert batch.results[human.id].review_status == "approved"
    qualified = qualify_families(audit.records, batch.results)
    assert len(qualified.records) == 21
    queue = selective_review(
        audit.records, batch, {r.id for r in qualified.records}, sample_rate=0, seed=42
    )
    assert {entry["id"] for entry in queue if entry["priority"] == "dispute"} == {book.id, human.id}
    assert all(item["disagreement_rate"] == 1 for item in batch.assessments)


def test_assessment_request_has_no_label_and_invalid_outputs_fail_closed(pilot):
    audit, frozen, assigned, digest = pilot

    class BadProvider(MockAssessmentProvider):
        def assess(self, request):
            keys = set(request.model_dump(mode="json"))
            assert keys == {"id", "language", "framework", "snippets", "application_context"}
            # Looks structured but cites a file that was not supplied.
            return (
                '{"answer":{"status":"findings","findings":[{"category":"input_validation","cwe":null,'
                '"severity":"medium","evidence":{"path":"unknown.ts","start_line":1,"end_line":1},'
                '"explanation":"test-only","remediation":"test-only"}]},"evidence_quality":"supported",'
                '"uncertainty_handling":"appropriate","remediation_relevance":"relevant"}'
            )

    run = assess_split(audit, frozen, digest, "dev", BadProvider())
    assert all(entry.error == "invalid_response" and entry.response_sha256 for entry in run.entries)
    valid_run = assess_split(audit, frozen, digest, "dev", MockAssessmentProvider())
    first, *tail = valid_run.entries
    stale = valid_run.model_copy(
        update={"entries": [first.model_copy(update={"record_sha256": "f" * 64}), *tail]}
    )
    with pytest.raises(ValueError, match="stale"):
        verify_dataset(audit, assigned=assigned, split_sha256=digest, assessments=(stale,))


def test_qc_sample_and_reference_are_disjoint_from_training_and_model_metrics(pilot):
    audit, frozen, assigned, digest = pilot
    batch = verify_dataset(audit)
    ids = {row.id for row in qualify_families(audit.records, batch.results).records}
    basic = selective_review(audit.records, batch, ids, sample_rate=0, seed=3407)
    sampled = selective_review(audit.records, batch, ids, sample_rate=0.2, seed=3407)
    assert len(basic) == 138
    assert [row["family"] for row in sampled if row["priority"] == "quality_control"] == [AUTO] * 3
    assert sampled == selective_review(
        list(reversed(audit.records)), batch, ids, sample_rate=0.2, seed=3407
    )
    reference = freeze_reference(audit, frozen, digest)
    assert reference == reference.model_validate_json(REFERENCE.read_bytes())
    assert len(reference.entries) == 9
    assert {item.id for item in reference.entries}.isdisjoint(row.id for row in assigned["train"])
    run = assess_split(audit, frozen, digest, "dev", MockAssessmentProvider())
    report = measure_reference(reference, run, audit, frozen, digest)
    assert report["kind"] == "mock_reference_plumbing"
    assert not report["model_execution_verified"]
    assert "confidence_bins" not in report and "status_matches" not in report


def test_historical_assignments_survive_explicit_new_version_and_seed(pilot):
    audit, frozen, *_ = pilot
    replacement = freeze_split(
        audit,
        CONFIG.model_copy(update={"seed": 999, "dev_fraction": 0.5}),
        "pilot-v2",
        parent=frozen,
        replacement_reason="test documented policy revision",
    )
    assert replacement.projects == frozen.projects and replacement.families == frozen.families


def test_cli_export_and_assessment_evidence_integrity(tmp_path, fake_gemma_assets):
    mock = tmp_path / "mock.json"
    assert (
        main(["assess-mock", str(SOURCE), "--split-manifest", str(SPLIT), "--output", str(mock)])
        == 0
    )
    report = tmp_path / "qualification.json"
    queue = tmp_path / "queue.jsonl"
    assert (
        main(
            [
                "qualify",
                str(SOURCE),
                "--split-manifest",
                str(SPLIT),
                "--assessment",
                str(mock),
                "--report",
                str(report),
                "--review-queue",
                str(queue),
            ]
        )
        == 0
    )
    qualification = json.loads(report.read_text())
    assert qualification["qualification"]["qualified_records"] == 24
    assert qualification["verification"]["assessments"][0]["disagreements"] is None
    out = tmp_path / "export"
    assert (
        main(
            [
                "prepare",
                str(SOURCE),
                "--split-manifest",
                str(SPLIT),
                "--assessment",
                str(mock),
                "--output",
                str(out),
                "--complete-families",
                "--assets",
                str(fake_gemma_assets),
            ]
        )
        == 0
    )
    family_counts = json.loads((out / "splits.json").read_text())["statistics"]
    assert {key: value["records"] for key, value in family_counts.items()} == {
        "train": 15,
        "dev": 9,
    }
    assert (
        main(
            [
                "verify-integrity",
                str(out / "manifest.json"),
                "--dataset",
                f"source={SOURCE}",
                "--require-complete",
            ]
        )
        == 0
    )
    assert (out / "assessments/01.json").is_file()


def test_assessment_calibration_roster_and_denominators_use_reference_only(pilot):
    audit, frozen, assigned, digest = pilot
    reference = freeze_reference(audit, frozen, digest)
    first = next(row for row in assigned["dev"] if row.id == reference.entries[0].id)
    receipt = assessment_receipt(pilot, first)
    result = measure_reference(reference, receipt, audit, frozen, digest)
    assert result["model_execution_verified"] is False
    assert result["valid_assessments"] == 1 and result["invalid_or_missing_assessments"] == 8
    assert result["status_and_exact_finding_matches"] == 1
    assert result["confidence_samples"] == 1
    assert result["confidence_bins"][1]["n"] == 1
    assert result["brier_score"] == pytest.approx(0.09)
    assert result["by_category"][first.security_category]["status_and_exact_finding_matches"] == 1
    forged = reference.model_copy(update={"entries": reference.entries[1:]})
    with pytest.raises(ValueError, match="frozen human-reviewed development roster"):
        measure_reference(forged, receipt, audit, frozen, digest)
