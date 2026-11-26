import json
from pathlib import Path

import pytest

from codeguard.cli.main import main
from codeguard.data.io import sha256_file, write_jsonl
from codeguard.evaluation.providers import StoredPredictions
from codeguard.formatting.messages import Message


def test_validate_writes_redacted_rejections(tmp_path: Path) -> None:
    source = tmp_path / "bad.jsonl"
    rejection = tmp_path / "rejects.jsonl"
    write_jsonl(source, [{"id": 123, "example": "never echo this value"}])
    assert main(["validate", str(source), "--rejects", str(rejection)]) == 1
    assert json.loads(rejection.read_text())["code"] == "schema"
    assert "never echo this value" not in rejection.read_text()


def test_prepare_default_requires_review(tmp_path: Path, pilot_path: Path) -> None:
    output = tmp_path / "prepared"
    assert main(["prepare", str(pilot_path), "--output", str(output)]) == 2
    assert not output.exists()
    assert main(["prepare", str(pilot_path), "--output", str(output), "--allow-pending"]) == 0
    manifest = json.loads((output / "manifest.json").read_text())
    split_doc = json.loads((output / "splits.json").read_text())
    assert split_doc["dry_run"] and not split_doc["halo_collator_verified"]
    assert split_doc["reference_mask"] == "not_run"
    assert set(split_doc["splits"]) == {"train", "dev"}
    assert manifest["dataset_checksums"]["source"] == sha256_file(pilot_path)
    assert manifest["artifact_checksums"]["train.messages.jsonl"] == sha256_file(
        output / "train.messages.jsonl"
    )
    assert main(["validate-manifest", str(output / "manifest.json")]) == 0


def test_approval_does_not_reassign_records(
    tmp_path: Path, pilot_path: Path, fake_gemma_assets: Path
) -> None:
    dry = tmp_path / "dry"
    approved = tmp_path / "approved.jsonl"
    output = tmp_path / "filtered"
    assert main(["prepare", str(pilot_path), "--output", str(dry), "--allow-pending"]) == 0
    original = json.loads((dry / "splits.json").read_text())["splits"]
    expected = {
        "train": original["train"]["record_ids"][:8],
        "dev": original["dev"]["record_ids"][:2],
    }
    ids = set(expected["train"] + expected["dev"])
    rows = [json.loads(line) for line in pilot_path.read_text().splitlines()]
    for row in rows:
        if row["id"] in ids:
            row["verification"] = {
                "status": "approved",
                "reviewer_id": "test-human",
                "reviewed_at": "2026-11-26",
            }
    write_jsonl(approved, rows)
    assert (
        main(
            ["prepare", str(approved), "--output", str(output), "--assets", str(fake_gemma_assets)]
        )
        == 0
    )
    released = json.loads((output / "splits.json").read_text())["splits"]
    assert {name: values["record_ids"] for name, values in released.items()} == expected


def test_blind_leakage_aborts_before_writing(
    tmp_path: Path, pilot_path: Path, payload: dict
) -> None:
    blind = tmp_path / "blind.jsonl"
    output = tmp_path / "output"
    payload["id"] = "private-id"
    write_jsonl(blind, [payload])
    assert (
        main(
            [
                "prepare",
                str(pilot_path),
                "--output",
                str(output),
                "--blind",
                str(blind),
                "--allow-pending",
            ]
        )
        == 2
    )
    assert not output.exists()


def test_dry_run_is_not_model_evaluation(pilot_path: Path, capsys) -> None:
    assert main(["evaluate", str(pilot_path), "--dry-run"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == {
        "kind": "evaluator_test_only",
        "records_exercised": 3,
        "invalid_outputs_exercised": 1,
        "missing_predictions_exercised": 1,
        "observed_model_performance": False,
    }


def test_stored_predictions_manifest_for_approved_rows(
    tmp_path: Path, payload: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "approved.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    report = tmp_path / "report.json"
    manifest = tmp_path / "manifest.json"
    payload["verification"] = {
        "status": "approved",
        "reviewer_id": "test-human",
        "reviewed_at": "2026-11-26",
    }
    write_jsonl(source, [payload])
    write_jsonl(
        predictions, [{"id": payload["id"], "response": json.dumps(payload["ground_truth"])}]
    )
    expected_checksum = sha256_file(predictions)
    original_predict = StoredPredictions.predict

    def replace_after_read(
        provider: StoredPredictions, requests: dict[str, list[Message]]
    ) -> dict[str, str]:
        result = original_predict(provider, requests)
        predictions.write_text("")
        return result

    monkeypatch.setattr(StoredPredictions, "predict", replace_after_read)
    assert (
        main(
            [
                "evaluate",
                str(source),
                "--predictions",
                str(predictions),
                "--output",
                str(report),
                "--manifest",
                str(manifest),
                "--split-id",
                "dev",
            ]
        )
        == 0
    )
    stored = json.loads(report.read_text())
    captured = json.loads(manifest.read_text())
    assert stored["prediction_provenance"] == "user_supplied"
    assert stored["overall"]["counts"]["tp"] == 1
    assert captured["artifact_checksums"]["evaluation_report"] == sha256_file(report)
    assert captured["evaluation_settings"]["predictions_sha256"] == expected_checksum
    assert sha256_file(predictions) != expected_checksum


def test_datasetdict_excludes_independent_blind_rows(
    tmp_path: Path, pilot_path: Path, payload: dict
) -> None:
    datasets = pytest.importorskip("datasets")
    blind = tmp_path / "private.jsonl"
    output = tmp_path / "package"
    payload.update(
        id="private-case",
        fixture_family_id="private-family",
        source_project_id="private-source",
        snippets=[{"path": "src/status.ts", "code": "export const monitored = 4;"}],
        application_context="An independent sample with a reviewed boundary.",
        ground_truth={"status": "no_findings", "findings": []},
    )
    write_jsonl(blind, [payload])
    assert (
        main(
            [
                "prepare",
                str(pilot_path),
                "--allow-pending",
                "--blind",
                str(blind),
                "--datasetdict",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    result = datasets.load_from_disk(str(output / "halo-dataset"))
    assert set(result) == {"train", "validation"}
    assert len(result["train"]) + len(result["validation"]) == 120
    assert result["train"].column_names == ["messages"]
    settings = json.loads((output / "halo-data-settings.json").read_text())
    assert settings["dataset"] == "./halo-dataset"
    assert settings["test_size"] is None and settings["train_on_completions_only"]
    assert json.loads((output / "manifest.json").read_text())["dataset_checksums"][
        "private_holdout"
    ] == sha256_file(blind)
    assert "private-case" not in (output / "splits.json").read_text()
