import json
from pathlib import Path

import pytest

from codeguard.data.io import write_jsonl
from codeguard.data.validation import audit_dataset
from codeguard.evaluation.providers import StoredPredictions
from codeguard.evaluation.scoring import evaluate, evaluate_provider, score_record
from codeguard.formatting.messages import Message
from codeguard.schemas.dataset import Record


def test_expected_metrics_invalid_missing_duplicate_and_extra(pilot_path: Path) -> None:
    a, clean, abstain, b, clean_b, abstain_b = audit_dataset(pilot_path).records[:6]
    copied = a.ground_truth.model_dump(mode="json")
    copied["findings"].append(dict(copied["findings"][0]))
    copied["findings"][0] = {**copied["findings"][0], "severity": "low"}
    predictions = {
        a.id: json.dumps(copied),
        clean.id: a.ground_truth.model_dump_json(),
        abstain.id: "invalid-json",
        b.id: '{"status":"insufficient_context","findings":[],"missing_context":["policy"]}',
        clean_b.id: clean_b.ground_truth.model_dump_json(),
        "not-in-eval": clean_b.ground_truth.model_dump_json(),
    }
    rows = [a, clean, abstain, b, clean_b, abstain_b]
    report = evaluate(rows, predictions, bootstrap=40, seed=7)
    counts, rates = [report["overall"][key] for key in ("counts", "metrics")]
    assert counts["tp"] == 1 and counts["fp"] == 2 and counts["fn"] == 1
    assert counts["invalid"] == counts["missing"] == counts["duplicate_findings"] == 1
    assert rates["finding_precision"]["value"] == pytest.approx(1 / 3)
    assert rates["finding_recall"]["value"] == 0.5
    assert rates["finding_f1"]["value"] == 0.4
    assert rates["clean_false_positive_rate"]["value"] == 0.5
    assert rates["structured_output_validity"]["value"] == pytest.approx(4 / 6)
    assert rates["vulnerability_category_accuracy"]["value"] == 0.5
    assert rates["evidence_location_accuracy"]["value"] == 1
    assert rates["severity_accuracy"]["value"] == 0
    assert rates["insufficient_context_recall"]["value"] == 0
    assert report["per_status"]["findings"]["counts"]["samples"] == 2
    assert report["overall"]["status_confusion"]["insufficient_context"]["invalid"] == 1
    assert report["unknown_prediction_ids"] == 1
    assert report["contrastive"]["consistency"] == {"numerator": 0, "denominator": 2, "value": 0}
    assert report == evaluate(list(reversed(rows)), predictions, bootstrap=40, seed=7)


def test_complete_family_scores_separately(pilot_path: Path) -> None:
    rows = audit_dataset(pilot_path).records[:3]
    predictions = {row.id: row.ground_truth.model_dump_json() for row in rows}
    report = evaluate(rows, predictions, bootstrap=20)
    assert report["contrastive"]["consistency"] == {"numerator": 1, "denominator": 1, "value": 1}
    assert not report["bootstrap"]["intervals_95_percent"]


def test_wrong_and_overlapping_evidence(sample: Record) -> None:
    answer = sample.ground_truth.model_dump(mode="json")
    evidence = answer["findings"][0]["evidence"]
    evidence["end_line"] += 1
    overlap = score_record(sample, json.dumps(answer))
    assert overlap.counts["tp"] == 1 and overlap.counts["exact_evidence"] == 0
    evidence["path"] = "src/unseen.ts"
    outcome = score_record(sample, json.dumps(answer))
    assert outcome.counts["unsupported_evidence"] == 1 and outcome.counts["tp"] == 0
    assert outcome.counts["fp"] == outcome.counts["fn"] == 1


def test_multiple_findings_get_maximum_cardinality(payload: dict) -> None:
    first = payload["ground_truth"]["findings"][0]
    second = {**first, "evidence": {**first["evidence"], "start_line": 4, "end_line": 4}}
    payload["ground_truth"]["findings"].append(second)
    record = Record.model_validate(payload)
    broad = {**first, "evidence": {**first["evidence"], "end_line": 4}}
    narrow = first
    prediction = {"status": "findings", "findings": [broad, narrow]}
    matched = score_record(record, json.dumps(prediction))
    assert matched.counts["tp"] == 2


def test_stored_prediction_duplicate_id_errors(tmp_path: Path) -> None:
    path = tmp_path / "predictions.jsonl"
    write_jsonl(path, [{"id": "a", "response": "opaque"}] * 2)
    with pytest.raises(ValueError, match="duplicate prediction ID"):
        StoredPredictions(path).predict({})


def test_inference_provider_receives_no_labels(sample: Record) -> None:
    class StaticProvider:
        def predict(self, requests: dict[str, list[Message]]) -> dict[str, str]:
            assert list(requests) == [sample.id]
            assert [item["role"] for item in requests[sample.id]] == ["system", "user"]
            assert "ground_truth" not in requests[sample.id][1]["content"]
            return {sample.id: sample.ground_truth.model_dump_json()}

    report = evaluate_provider([sample], StaticProvider())
    assert report["overall"]["counts"]["tp"] == 1
