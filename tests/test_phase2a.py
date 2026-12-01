import json
import logging
from dataclasses import replace
from pathlib import Path

import pytest

from codeguard.cli.main import main
from codeguard.data.frozen_splits import FrozenSplit, freeze_split, resolve_frozen
from codeguard.data.io import sha256_file, write_jsonl
from codeguard.data.qualification import qualify_families
from codeguard.data.split import check_holdout
from codeguard.data.validation import audit_dataset
from codeguard.evaluation.orchestration import (
    generation_messages,
    load_completed,
    measured_inputs,
    plan_development_run,
    run_inference,
)
from codeguard.evaluation.providers import MockGenerationProvider
from codeguard.schemas.dataset import Record
from codeguard.schemas.inference import GenerationSettings, InferenceIdentity, Prompt
from codeguard.schemas.manifest import PhaseConfig, RunManifest

SOURCE = Path("datasets/fixtures/pilot-v0.2.2.jsonl")
BASE = Path("datasets/fixtures/pilot-v0.2.1.jsonl")
SPLIT = Path("configs/pilot-v0.2.2-split-v1.json")
CONFIG = PhaseConfig.model_validate_json(Path("configs/phase1.json").read_bytes())


@pytest.fixture(scope="module")
def pilot():
    audit = audit_dataset(SOURCE)
    assert not audit.rejections
    return audit, FrozenSplit.model_validate_json(SPLIT.read_bytes())


def run_args(pilot, provider=None, *, context=8192):
    audit, frozen = pilot
    return plan_development_run(
        audit,
        frozen,
        sha256_file(SPLIT),
        prompt=Prompt(variant="unit-test", system="Review the supplied input."),
        view="full",
        settings=GenerationSettings(
            context_length=context, max_output_tokens=32, decoding={"do_sample": False}
        ),
        identity=(provider or MockGenerationProvider()).identity,
    )


def test_qualification_rejects_partial_and_missing_family_statuses(pilot):
    audit, _ = pilot
    records = qualify_families(audit.records).records
    groups = sorted({row.fixture_family_id for row in records})
    partial = groups[0]
    incomplete = groups[1]
    changed = []
    for row in records:
        if row.ground_truth.status == "insufficient_context":
            if row.fixture_family_id == incomplete:
                continue
            if row.fixture_family_id == partial:
                data = row.model_dump(mode="json")
                data["verification"] = {"status": "pending"}
                row = Record.model_validate(data)
        changed.append(row)
    result = qualify_families(changed)
    assert result.individually_approved == 19
    assert len(result.records) == 15
    by_family = {item["family"]: item for item in result.excluded}
    assert by_family[partial]["review_counts"] == {"approved": 2, "pending": 1}
    assert by_family[incomplete]["missing_statuses"] == ["insufficient_context"]


def test_snapshot_preserves_published_approvals_and_split(pilot):
    audit, frozen = pilot
    earlier = audit_dataset(BASE)
    old = freeze_split(earlier, CONFIG, "pilot-v1")
    assert frozen == freeze_split(audit, CONFIG, "pilot-v1", parent=old)
    assert len(qualify_families(audit.records).records) == 21
    assert {key: [r.id for r in rows] for key, rows in resolve_frozen(audit, frozen).items()} == {
        key: [r.id for r in rows] for key, rows in resolve_frozen(earlier, old).items()
    }
    assert [row for row in audit.records if row.verification.status == "approved"] == [
        row for row in earlier.records if row.verification.status == "approved"
    ]


def add_case(source, tmp_path, *, bridge=False):
    audit, frozen = source
    assigned = resolve_frozen(audit, frozen)
    base = assigned["train"][0]
    data = base.model_dump(mode="json")
    data.update(
        id="test-added",
        fixture_family_id="test-new-family",
        source_project_id=assigned["dev"][0].source_project_id if bridge else "test-new-project",
        application_context="A separate synthetic fixture written for split tests.",
        verification={"status": "pending"},
        ground_truth={"status": "no_findings", "findings": [], "missing_context": []},
    )
    if not bridge:
        data["snippets"] = [
            {"path": "src/example.ts", "start_line": 1, "code": "export const status = 42;"}
        ]
    source_path = tmp_path / "new-source.jsonl"
    write_jsonl(source_path, [*(row.model_dump(mode="json") for row in audit.records), data])
    return audit_dataset(source_path)


def test_append_does_not_move_historical_assignments(pilot, tmp_path):
    _, frozen = pilot
    appended = add_case(pilot, tmp_path)
    extended = freeze_split(appended, CONFIG, "pilot-v1", parent=frozen)
    assert frozen.families.items() <= extended.families.items()
    assert frozen.projects.items() <= extended.projects.items()
    assert len(extended.records) == len(frozen.records) + 1
    assert sum(map(len, resolve_frozen(appended, extended).values())) == 163
    with pytest.raises(ValueError, match="checksum"):
        resolve_frozen(appended, frozen)
    with pytest.raises(ValueError, match="distinct split version"):
        freeze_split(appended, CONFIG, "pilot-v1", parent=frozen, replacement_reason="test")
    assert (
        freeze_split(
            appended, CONFIG, "pilot-v2", parent=frozen, replacement_reason="test rationale"
        ).replacement_reason
        == "test rationale"
    )


def test_cross_split_clone_bridge_is_rejected(pilot, tmp_path):
    _, frozen = pilot
    appended = add_case(pilot, tmp_path, bridge=True)
    assert not appended.rejections and any(
        "test-added" in (pair.first_id, pair.second_id) for pair in appended.near_duplicates
    )
    with pytest.raises(ValueError, match="joins historical"):
        freeze_split(appended, CONFIG, "pilot-v1", parent=frozen)


def test_changed_provenance_or_membership_is_rejected(pilot):
    audit, frozen = pilot
    first, *tail = audit.records
    data = first.model_dump(mode="json")
    data["source_project_id"] = "changed-project"
    changed = replace(audit, records=[Record.model_validate(data), *tail])
    with pytest.raises(ValueError, match="family, project or provenance"):
        freeze_split(changed, CONFIG, "pilot-v1", parent=frozen)


def test_private_holdout_requires_independent_groups(pilot, tmp_path):
    audit, _ = pilot
    path = tmp_path / "private.jsonl"
    row = audit.records[0].model_dump(mode="json")
    row["id"] = "unrelated-id"
    write_jsonl(path, [row])
    with pytest.raises(ValueError, match="holdout overlaps"):
        check_holdout(audit, audit_dataset(path), CONFIG.near_duplicate_threshold)


def test_complete_family_mode_uses_frozen_assignments(tmp_path, fake_gemma_assets):
    package = tmp_path / "qualified"
    assert (
        main(
            [
                "prepare",
                str(SOURCE),
                "--output",
                str(package),
                "--complete-families",
                "--human-only",
                "--assets",
                str(fake_gemma_assets),
                "--split-manifest",
                str(SPLIT),
            ]
        )
        == 0
    )
    quality = json.loads((package / "quality.json").read_text())
    assert quality["family_qualification"]["qualified_families"] == 7
    output = json.loads((package / "splits.json").read_text())
    assert {key: row["records"] for key, row in output["statistics"].items()} == {
        "train": 12,
        "dev": 9,
    }


def test_review_batch_queue_never_creates_human_decisions(tmp_path):
    output = tmp_path / "reviews"
    assert (
        main(
            [
                "review-batches",
                str(SOURCE),
                "--notes",
                "configs/phase2a-review-notes.json",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    index = json.loads((output / "index.json").read_text())
    assert len(index["batches"]) == 8
    assert index["batches"][0]["families"][0] == "commissary-audit"
    queue = [
        json.loads(line)
        for batch in output.glob("batch-*")
        for line in (batch / "review-queue.jsonl").read_text().splitlines()
    ]
    assert len(queue) == len({item["id"] for item in queue}) == 141
    assert all(item["verification"] == {"status": "pending"} for item in queue)


def test_inference_views_expose_only_public_input(pilot):
    audit, _ = pilot
    row = audit.records[0]
    prompt = Prompt(variant="test", system="Analysis only")
    for view, inputs in (
        ("full", {"snippets", "application_context"}),
        ("code-only", {"snippets"}),
        ("context-only", {"application_context"}),
    ):
        messages = generation_messages(row, prompt, view)
        assert [message["role"] for message in messages] == ["system", "user"]
        assert set(json.loads(messages[1]["content"])) == {"language", "framework"} | inputs
        assert row.id not in messages[1]["content"]


def test_interrupted_run_resumes_without_duplicate_predictions(pilot, tmp_path):
    class Interrupted(MockGenerationProvider):
        def __init__(self):
            self.attempts = []
            self.interrupt = True

        def generate(self, record_id, messages, settings):
            self.attempts.append(record_id)
            if len(self.attempts) == 2 and self.interrupt:
                raise KeyboardInterrupt
            return " raw response  "

    provider = Interrupted()
    run, requests = run_args(pilot, provider)
    directory = tmp_path / "run"
    with pytest.raises(KeyboardInterrupt):
        run_inference(run, requests, provider, directory)
    assert not (directory / "completion.json").exists()
    assert len(json.loads((directory / "outcomes.json").read_text())) == 1
    provider.interrupt = False
    seal = run_inference(run, requests, provider, directory)
    assert run_inference(run, requests, provider, directory) == seal
    _, predictions, _ = load_completed(directory)
    ids = list(requests)
    assert provider.attempts == [ids[0], ids[1], *ids[1:]]
    assert set(predictions.values()) == {" raw response  "}
    assert list(predictions) == ids
    changed = run.model_copy(update={"view": "context-only"})
    with pytest.raises(ValueError, match="same frozen"):
        run_inference(changed, requests, provider, directory)


def test_errors_are_budgeted_recorded_and_explicitly_retried(pilot, tmp_path):
    class ErrorOnce(MockGenerationProvider):
        def __init__(self):
            self.calls = 0

        def generate(self, record_id, messages, settings):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("private runtime details")
            return "mock"

    provider = ErrorOnce()
    run, requests = run_args(pilot, provider)
    directory = tmp_path / "errors"
    run_inference(run, requests, provider, directory)
    logged = (directory / "errors.jsonl").read_text()
    assert "RuntimeError" in logged and "private runtime details" not in logged
    assert provider.calls == len(requests)
    run_inference(run, requests, provider, directory, retry_errors=True)
    assert provider.calls == len(requests) + 1
    assert (directory / "errors.jsonl").read_text() == ""
    too_short, requests = run_args(pilot, provider, context=33)
    other = tmp_path / "budget"
    run_inference(too_short, requests, provider, other)
    assert provider.calls == len(requests) + 1
    assert all(
        json.loads(line)["error"] == "context_budget"
        for line in (other / "errors.jsonl").read_text().splitlines()
    )


def test_measured_path_refuses_mock_and_detects_changed_bytes(pilot, tmp_path):
    audit, frozen = pilot
    provider = MockGenerationProvider()
    run, requests = run_args(pilot, provider)
    directory = tmp_path / "mock"
    run_inference(run, requests, provider, directory)
    with pytest.raises(ValueError, match="mock run"):
        measured_inputs(directory, audit, frozen, sha256_file(SPLIT))
    (directory / "predictions.jsonl").write_text('{"id":"forged","response":"mock"}\n')
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_completed(directory)


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        (None, None),
        ("prompt", "pinned task prompt"),
        ("settings", "identical deterministic generation settings"),
        ("model", "share the base revision"),
        ("tokenizer", "share the base revision"),
        ("checkpoint", "same base checkpoint hash"),
        ("adapter", "arm C requires an adapter"),
        ("roster", "exact frozen roster"),
        ("view", "full view for all arms"),
        ("mock", "mock run cannot supply measured inference provenance"),
        ("tampered", "artifact checksum mismatch"),
        ("report", "outside the sealed run directories"),
    ],
)
def test_verify_comparison_checks_sealed_development_runs(pilot, tmp_path, caplog, problem, error):
    # Synthetic identities exercise provenance checks through the CLI without a model run.
    class TestTransport(MockGenerationProvider):
        def __init__(self, identity: InferenceIdentity):
            self.identity = identity

    audit, frozen = pilot
    baseline = Prompt(variant="test-baseline", system="Review the code.")
    task = Prompt(variant="test-task", system="Review the code and cite evidence.")
    baseline_path, task_path = tmp_path / "baseline.json", tmp_path / "task.json"
    baseline_path.write_text(baseline.model_dump_json())
    task_path.write_text(task.model_dump_json())
    identity = InferenceIdentity(
        kind="model",
        engine="test-transport",
        engine_version="0",
        model_id="test-only",
        model_revision="a" * 40,
        tokenizer_revision="b" * 40,
        checkpoint_sha256="c" * 64,
    )
    adapted = identity.model_copy(
        update={
            "adapter_id": "test-adapter",
            "adapter_revision": "d" * 40,
            "checkpoint_sha256": "e" * 64,
        }
    )
    if problem == "checkpoint":
        base_b = identity.model_copy(update={"checkpoint_sha256": "f" * 64})
    else:
        base_b = identity
    if problem == "model":
        adapted = adapted.model_copy(update={"model_revision": "f" * 40})
    if problem == "tokenizer":
        adapted = adapted.model_copy(update={"tokenizer_revision": "f" * 40})
    if problem == "adapter":
        adapted = identity
    if problem == "mock":
        adapted = MockGenerationProvider.identity
    selected = (
        Prompt(variant="test-other", system="Use a different prompt.")
        if problem == "prompt"
        else task
    )
    directories = [tmp_path / arm for arm in ("a", "b", "c")]
    for i, (directory, prompt, run_identity) in enumerate(
        zip(directories, (baseline, task, selected), (identity, base_b, adapted), strict=True)
    ):
        transport = TestTransport(run_identity)
        run, requests = plan_development_run(
            audit,
            frozen,
            sha256_file(SPLIT),
            prompt=prompt,
            view="code-only" if i == 2 and problem == "view" else "full",
            settings=GenerationSettings(
                context_length=8192,
                max_output_tokens=64 if i == 2 and problem == "settings" else 32,
                decoding={"do_sample": False},
            ),
            identity=run_identity,
        )
        if i == 2 and problem == "roster":
            requests.pop(run.roster[0].id)
            run = run.model_copy(update={"roster": run.roster[1:]})
        run_inference(run, requests, transport, directory)

    if problem == "tampered":
        (directories[2] / "predictions.jsonl").write_text("modified\n")
    report_path = (directories[2] if problem == "report" else tmp_path) / "comparison.json"
    argv = [
        "verify-comparison",
        str(SOURCE),
        "--split-manifest",
        str(SPLIT),
        "--baseline-prompt",
        str(baseline_path),
        "--task-prompt",
        str(task_path),
        "--arm-a",
        str(directories[0]),
        "--arm-b",
        str(directories[1]),
        "--arm-c",
        str(directories[2]),
        "--report",
        str(report_path),
    ]
    if error is not None:
        caplog.set_level(logging.INFO, logger="codeguard")
        assert main(argv) == 2 and error in caplog.text
        assert not report_path.exists()
        return

    assert main(argv) == 0
    report = json.loads(report_path.read_bytes())
    assert report["status"] == "verified" and report["record_count"] == 9
    assert report["arms"]["B"]["prompt_sha256"] == report["arms"]["C"]["prompt_sha256"]
    assert report["arms"]["C"]["identity"]["adapter_id"] == "test-adapter"


def test_missing_model_revision_adapter_revision_and_measured_evidence(tmp_path):
    identity = {
        "kind": "model",
        "engine": "transformers",
        "engine_version": "test",
        "model_id": "test-model",
        "tokenizer_revision": "1" * 40,
        "checkpoint_sha256": "2" * 64,
    }
    with pytest.raises(ValueError, match="immutable model"):
        InferenceIdentity.model_validate(identity)
    with pytest.raises(ValueError, match="adapter requires"):
        InferenceIdentity.model_validate(
            {**identity, "model_revision": "3" * 40, "adapter_id": "test-adapter"}
        )
    package = tmp_path / "dry"
    assert main(["prepare", str(SOURCE), "--allow-pending", "--output", str(package)]) == 0
    manifest = json.loads((package / "manifest.json").read_text())
    manifest["evaluation_settings"] = {"provider": "measured_model", "predictions_sha256": "b" * 64}
    with pytest.raises(ValueError, match="complete measured inference"):
        RunManifest.model_validate(manifest)


def test_infer_mock_cli_runs_all_three_qualified_views(tmp_path):
    for view in ("full", "code-only", "context-only"):
        output = tmp_path / view
        args = [
            "infer-mock",
            str(SOURCE),
            "--split-manifest",
            str(SPLIT),
            "--prompt",
            "configs/prompt-task.json",
            "--view",
            view,
            "--output",
            str(output),
        ]
        assert main(args) == 0
        assert main(args) == 0
        run, predictions, _ = load_completed(output)
        assert run.identity.kind == "mock" and run.view == view
        assert len(predictions) == len(run.roster) == 9


def test_edited_approved_record_must_return_to_pending(pilot, tmp_path):
    audit, frozen = pilot
    target = qualify_families(audit.records).records[0]
    records = []
    for row in audit.records:
        data = row.model_dump(mode="json")
        if row.id == target.id:
            data["application_context"] += " This is an edited review input."
        records.append(data)
    source = tmp_path / "edited.jsonl"
    write_jsonl(source, records)
    with pytest.raises(ValueError, match="revised content as pending"):
        freeze_split(audit_dataset(source), CONFIG, "pilot-v1", parent=frozen)
    for data in records:
        if data["id"] == target.id:
            data["verification"] = {"status": "pending"}
    write_jsonl(source, records)
    assert (
        not freeze_split(audit_dataset(source), CONFIG, "pilot-v1", parent=frozen)
        .records[target.id]
        .approved
    )


def test_measured_evidence_binds_all_artifacts_in_test_fixture(pilot, tmp_path):
    # A test double drives the contract with synthetic identities. No model is executed.
    class TestTransport:
        identity = InferenceIdentity(
            kind="model",
            engine="test-transport",
            engine_version="0",
            model_id="test-only",
            model_revision="a" * 40,
            tokenizer_revision="b" * 40,
            checkpoint_sha256="c" * 64,
        )

        def count_input_tokens(self, messages):
            return 32

        def generate(self, record_id, messages, settings):
            return '{"status":"no_findings","findings":[],"missing_context":[]}'

    transport = TestTransport()
    run, requests = run_args(pilot, transport)
    directory = tmp_path / "run"
    run_inference(run, requests, transport, directory)
    report = tmp_path / "test-report.json"
    manifest = tmp_path / "manifest.json"
    args = [
        "evaluate-measured",
        str(SOURCE),
        "--split-manifest",
        str(SPLIT),
        "--run",
        str(directory),
        "--output",
        str(report),
        "--manifest",
        str(manifest),
    ]
    assert main(args) == 0
    document = RunManifest.model_validate_json(manifest.read_bytes())
    assert document.measured_inference.run.roster == run.roster
    assert document.dataset_checksums["frozen_split"] == sha256_file(SPLIT)
    assert (
        main(
            [
                "verify-integrity",
                str(manifest),
                "--dataset",
                f"evaluation={SOURCE}",
                "--dataset",
                f"frozen_split={SPLIT}",
                "--predictions",
                str(directory / "predictions.jsonl"),
                "--require-complete",
            ]
        )
        == 0
    )
    (directory / "outcomes.json").unlink()
    assert main(args) == 2
