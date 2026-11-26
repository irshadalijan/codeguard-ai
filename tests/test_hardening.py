import json
from pathlib import Path

import pytest

from codeguard.cli.main import main
from codeguard.data.io import sha256_file, write_jsonl
from codeguard.data.split import check_disjoint, split_records
from codeguard.data.validation import audit_dataset, record_checksum
from codeguard.evaluation.scoring import evaluate, score_record
from codeguard.schemas.dataset import Record


def test_grounding_penalizes_whole_file_and_unsupported_spans(sample: Record) -> None:
    payload = sample.ground_truth.model_dump(mode="json")
    assert score_record(sample, json.dumps(payload)).counts["grounded_tp"] == 1
    span = payload["findings"][0]["evidence"]
    span["end_line"] += 1
    partial = evaluate([sample], {sample.id: json.dumps(payload)})["overall"]
    assert partial["metrics"]["finding_f1"]["value"] == 1
    assert partial["grounding"]["evidence_span_precision"]["value"] == 0.5
    assert partial["grounding"]["evidence_span_recall"]["value"] == 1
    assert partial["grounding"]["evidence_span_iou"]["value"] == 0.5
    assert partial["grounding"]["strict_grounded_finding_f1"]["value"] == 0
    file = sample.snippets[0]
    span.update(start_line=file.start_line, end_line=file.end_line)
    outcome = score_record(sample, json.dumps(payload))
    assert outcome.counts["tp"] == 1 and outcome.counts["grounded_fp"] == 1
    span["path"] = "src/different.ts"
    outcome = score_record(sample, json.dumps(payload))
    assert outcome.counts["unsupported_evidence"] == outcome.counts["grounded_fn"] == 1
    assert outcome.counts["evidence_overlap_lines"] == 0


def test_strict_matches_overlapping_findings_and_counts_duplicates(payload: dict) -> None:
    a = payload["ground_truth"]["findings"][0]
    b = {**a, "evidence": {**a["evidence"], "start_line": 4, "end_line": 4}}
    payload["ground_truth"]["findings"].append(b)
    row = Record.model_validate(payload)
    broad = {**a, "evidence": {**a["evidence"], "end_line": 4}}
    estimate = {"status": "findings", "findings": [broad, a, a, b]}
    counts = score_record(row, json.dumps(estimate)).counts
    assert counts["grounded_tp"] == 2 and counts["grounded_fp"] == 2
    assert counts["duplicate_findings"] == 1


def test_missing_invalid_and_abstention_are_failures(pilot_path: Path) -> None:
    finding, clean = audit_dataset(pilot_path).records[:2]
    assert score_record(finding, None).counts["grounded_fn"] == 1
    for prediction in (
        None,
        "broken",
        '{"status":"insufficient_context","findings":[],"missing_context":["policy"]}',
    ):
        counts = score_record(clean, prediction).counts
        assert counts["clean_failures"] == 1 and counts["grounded_case_success"] == 0


def test_integrity_distinguishes_schema_missing_tampered_and_symlink(
    tmp_path: Path, pilot_path: Path, capsys: pytest.CaptureFixture
) -> None:
    package = tmp_path / "package"
    assert main(["prepare", str(pilot_path), "--allow-pending", "--output", str(package)]) == 0
    manifest = package / "manifest.json"
    assert main(["validate-manifest", str(manifest)]) == 0
    assert main(["verify-integrity", str(manifest)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "partial"
    args = [
        "verify-integrity",
        str(manifest),
        "--dataset",
        f"source={pilot_path}",
        "--require-complete",
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "verified"
    report = package / "integrity.json"
    assert main(args + ["--report", str(report)]) == 0
    assert json.loads(report.read_text())["status"] == "verified"
    assert main(args + ["--report", str(package / "train.messages.jsonl")]) == 2
    (package / "train.messages.jsonl").write_text("tampered")
    (package / "dev.messages.jsonl").unlink()
    (package / "quality.json").unlink()
    (package / "quality.json").symlink_to(pilot_path)
    assert main(args) == 1
    findings = json.loads(capsys.readouterr().out)["failures"]
    assert {item["reason"] for item in findings} == {"modified", "missing", "unsafe_path"}
    payload = json.loads(manifest.read_text())
    payload["artifact_paths"]["train.messages.jsonl"] = "../outside"
    manifest.write_text(json.dumps(payload))
    assert main(["validate-manifest", str(manifest)]) == 2


def test_regular_export_rejects_unresolved_provenance_before_token_check(
    tmp_path: Path, payload: dict
) -> None:
    payload.update(
        provenance_type="documented", source_url="https://localhost/source", source_revision="main"
    )
    payload["verification"] = {
        "status": "approved",
        "reviewer_id": "test-only",
        "reviewed_at": "2026-11-26",
    }
    source = tmp_path / "source.jsonl"
    rejects = tmp_path / "reject.jsonl"
    write_jsonl(source, [payload])
    assert (
        main(
            [
                "prepare",
                str(source),
                "--output",
                str(tmp_path / "blocked"),
                "--rejects",
                str(rejects),
            ]
        )
        == 2
    )
    assert json.loads(rejects.read_text())["code"] == "unresolved_provenance"


def test_dry_run_keeps_over_budget_and_regular_requires_tokenizer_and_budget(
    tmp_path: Path, pilot_path: Path, fake_gemma_assets: Path
) -> None:
    approved = tmp_path / "approved.jsonl"
    rows = [json.loads(line) for line in pilot_path.read_text().splitlines()]
    for row in rows:
        row["verification"] = {
            "status": "approved",
            "reviewer_id": "test-only",
            "reviewed_at": "2026-11-26",
        }
    write_jsonl(approved, rows)
    output = tmp_path / "package"
    rejects = tmp_path / "reject.jsonl"
    command = ["prepare", str(approved), "--output", str(output), "--rejects", str(rejects)]
    assert main(command) == 2
    assert json.loads(rejects.read_text())["code"] == "tokenizer_required"
    parameters = ["--assets", str(fake_gemma_assets), "--max-length", "3"]
    assert main(command + parameters) == 2
    assert not output.exists()
    assert {json.loads(line)["code"] for line in rejects.read_text().splitlines()} == {
        "token_budget_exceeded"
    }
    assert main(command + parameters + ["--allow-pending"]) == 0
    quality = json.loads((output / "quality.json").read_text())
    assert not quality["training_eligible"] and len(quality["over_budget"]) == 120


def test_review_report_and_diagnostics_do_not_change_labels(
    tmp_path: Path, pilot_path: Path, sample: Record
) -> None:
    queue = tmp_path / "queue.jsonl"
    report = tmp_path / "review.md"
    digest = sha256_file(pilot_path)
    assert main(["review", str(pilot_path), "--output", str(queue), "--report", str(report)]) == 0
    text = report.read_text()
    for expected in (
        sample.id,
        record_checksum(sample),
        sample.ground_truth.findings[0].cwe,
        "Decision:",
    ):
        assert expected in text
    assert len(queue.read_text().splitlines()) == 120
    diagnostics = tmp_path / "diagnostics.json"
    assert main(["diagnose", str(pilot_path), "--report", str(diagnostics)]) == 0
    result = json.loads(diagnostics.read_text())
    assert result["label_correlated_context_phrases"]
    assert result["dataset_sha256"] == sha256_file(pilot_path) == digest


def test_evaluation_provenance_and_prediction_integrity(
    tmp_path: Path, payload: dict, capsys: pytest.CaptureFixture
) -> None:
    source = tmp_path / "source.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    manifest = tmp_path / "manifest.json"
    provenance = tmp_path / "inference.json"
    report = tmp_path / "scores.json"
    payload["verification"] = {
        "status": "approved",
        "reviewer_id": "test-only",
        "reviewed_at": "2026-11-26",
    }
    write_jsonl(source, [payload])
    write_jsonl(
        predictions, [{"id": payload["id"], "response": json.dumps(payload["ground_truth"])}]
    )
    provenance.write_text(
        json.dumps(
            {
                "model_id": "synthetic-example",
                "model_revision": "test-snapshot",
                "adapter_id": "synthetic-adapter",
                "adapter_revision": "test-adapter",
                "inference_engine": "fixture-only",
                "prompt_sha256": "a" * 64,
                "decoding_parameters": {"temperature": 0},
                "context_length": 100,
                "max_output_tokens": 20,
                "dataset_revision": "unit-test-only",
                "checkpoint_identity": "unit-test-only",
            }
        )
    )
    evaluate_args = [
        "evaluate",
        str(source),
        "--predictions",
        str(predictions),
        "--manifest",
        str(manifest),
        "--output",
        str(report),
        "--provenance",
        str(provenance),
    ]
    assert main(evaluate_args + ["--split-id", "../invalid"]) == 2
    assert not report.exists() and not manifest.exists()
    assert main(evaluate_args) == 0
    envelope = json.loads(manifest.read_text())
    assert envelope["evaluation_provenance"]["inference_engine"] == "fixture-only"
    args = [
        "verify-integrity",
        str(manifest),
        "--dataset",
        f"evaluation={source}",
        "--predictions",
        str(predictions),
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "verified"
    predictions.write_text("modified")
    assert main(args) == 1
    assert json.loads(capsys.readouterr().out)["failures"] == [
        {"kind": "predictions", "name": "predictions", "reason": "modified"}
    ]
    envelope["evaluation_settings"]["predictions_sha256"] = 42
    manifest.write_text(json.dumps(envelope))
    assert main(["validate-manifest", str(manifest)]) == 2
    assert main(["verify-integrity", str(manifest)]) == 2


def test_v02_contains_balanced_pending_families() -> None:
    root = Path(__file__).resolve().parents[1]
    audit = audit_dataset(root / "datasets/fixtures/pilot-v0.2.jsonl")
    assert not audit.rejections and len(audit.records) == 162
    assert all(row.verification.status == "pending" for row in audit.records)
    assert any(len(row.ground_truth.findings) > 1 for row in audit.records)
    assert all(pair.within_family for pair in audit.near_duplicates)
    splits = split_records(
        audit.records, seed=3407, dev_fraction=0.2, related=audit.near_duplicates
    )
    check_disjoint(splits)
    assert {name: len(rows) for name, rows in splits.items()} == {"train": 129, "dev": 33}
    families = {}
    for row in audit.records:
        families.setdefault(row.fixture_family_id, []).append(row)
    assert len(families) == 54
    assert (
        sum(all(len(row.snippets) >= 2 for row in siblings) for siblings in families.values()) >= 27
    )
    for siblings in families.values():
        assert {row.ground_truth.status for row in siblings} == {
            "findings",
            "no_findings",
            "insufficient_context",
        }
        assert len({row.application_context for row in siblings}) == 1
        vulnerable = next(row for row in siblings if row.ground_truth.status == "findings")
        protected = next(row for row in siblings if row.ground_truth.status == "no_findings")
        for finding in vulnerable.ground_truth.findings:
            evidence = finding.evidence
            before = next(
                snippet for snippet in vulnerable.snippets if snippet.path == evidence.path
            )
            after = next(snippet for snippet in protected.snippets if snippet.path == evidence.path)
            assert before.start_line == after.start_line
            a = evidence.start_line - before.start_line
            b = evidence.end_line - before.start_line + 1
            assert before.code.splitlines()[a:b] != after.code.splitlines()[a:b]
