"""The local dataset and benchmark entry points."""

import argparse
import hashlib
import logging
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from codeguard.data.diagnostics import diagnose
from codeguard.data.frozen_splits import FrozenSplit, freeze_split, resolve_frozen, split_statistics
from codeguard.data.integrity import verify_integrity
from codeguard.data.io import (
    canonical_json,
    decode_json,
    json_document,
    jsonl_rows,
    sha256_file,
    write_json,
    write_jsonl,
)
from codeguard.data.prepare import (
    PreparationRejected,
    build_manifest,
    prepare,
    require_valid,
    select_records,
)
from codeguard.data.qualification import qualification_report, qualify_families
from codeguard.data.review import write_review_batches, write_review_report
from codeguard.data.split import check_holdout
from codeguard.data.validation import Audit, apply_reviews, audit_dataset, record_checksum
from codeguard.data.verification import selective_review, verify_dataset
from codeguard.evaluation.assessment import (
    MockAssessmentProvider,
    assess_split,
    freeze_reference,
    measure_reference,
)
from codeguard.evaluation.comparison import verify_development_comparison
from codeguard.evaluation.orchestration import measured_inputs, plan_development_run, run_inference
from codeguard.evaluation.providers import MockGenerationProvider, StoredPredictions
from codeguard.evaluation.scoring import evaluate, evaluate_provider
from codeguard.formatting.gemma import GemmaAssets, fetch_assets
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import ReviewDecision
from codeguard.schemas.inference import GenerationSettings, Prompt
from codeguard.schemas.manifest import EvaluationProvenance, PhaseConfig, RunManifest
from codeguard.schemas.verification import AssessmentReference, AssessmentRun

LOGGER = logging.getLogger("codeguard")


def event(name: str, **fields: Any) -> None:
    LOGGER.info("%s", canonical_json({"event": name, **fields}))


def _read(path: Path) -> Any:
    return decode_json(path.read_bytes())


def _write_report(path: Path | None, report: Any) -> None:
    if path is None:
        print(canonical_json(report))
    else:
        write_json(path, report)


def _distinct(paths: list[Path | None]) -> None:
    supplied = [path.resolve() for path in paths if path is not None]
    if len(set(supplied)) != len(supplied):
        raise ValueError("input and output paths must be distinct")


def _validate(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.config, args.report, args.rejects])
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    _write_report(args.report, audit.report())
    issues = [asdict(issue) for issue in audit.rejections]
    if args.rejects is not None:
        write_jsonl(args.rejects, issues)
    elif issues:
        event("dataset_rejections", issues=issues)
    event(
        "dataset_validated",
        valid=len(audit.records),
        rejected=len({i.line for i in audit.rejections}),
    )
    return int(bool(audit.rejections))


def _review(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.decisions, args.output, args.report])
    audit = audit_dataset(args.dataset)
    require_valid(audit)
    if args.decisions is None:
        write_jsonl(
            args.output,
            (
                {
                    "id": row.id,
                    "record_sha256": record_checksum(row),
                    "verification": {"status": "pending"},
                }
                for row in audit.records
                if row.verification.status == "pending"
            ),
        )
        if args.report is not None:
            write_review_report(args.report, audit.records)
        event("review_queue_written")
    else:
        if args.report is not None:
            raise ValueError("request a report when generating the review queue")
        if args.output.exists():
            raise ValueError("review decisions must write a new dataset snapshot")
        decisions = [
            ReviewDecision.model_validate(decode_json(raw)) for _, raw in jsonl_rows(args.decisions)
        ]
        if not decisions:
            raise ValueError("empty review decisions")
        updated = apply_reviews(audit.records, decisions)
        write_jsonl(args.output, (record.model_dump(mode="json") for record in updated))
        event("human_review_decisions_applied", decisions=len(decisions))
    return 0


def _split_document(path: Path | None) -> tuple[FrozenSplit | None, str | None]:
    if path is None:
        return None, None
    data = path.read_bytes()
    return FrozenSplit.model_validate(decode_json(data)), hashlib.sha256(data).hexdigest()


def _assessment_runs(paths: list[Path]) -> tuple[AssessmentRun, ...]:
    return tuple(AssessmentRun.model_validate(_read(path)) for path in paths)


def _prepare(args: argparse.Namespace) -> int:
    _distinct(
        [
            args.dataset,
            args.config,
            args.output,
            args.blind,
            args.rejects,
            args.split_manifest,
            *args.assessments,
        ]
    )
    if args.rejects is not None and args.rejects.resolve().is_relative_to(args.output.resolve()):
        raise ValueError("rejection report must be outside the package directory")
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    blind = (
        audit_dataset(args.blind, threshold=config.near_duplicate_threshold) if args.blind else None
    )
    frozen, split_digest = _split_document(args.split_manifest)
    if any(path.resolve().is_relative_to(args.output.resolve()) for path in args.assessments):
        raise ValueError("assessment inputs must be outside the export directory")
    try:
        manifest = prepare(
            audit,
            args.output,
            config,
            allow_pending=args.allow_pending,
            blind=blind,
            assets_dir=args.assets,
            max_length=args.max_length,
            datasetdict=args.datasetdict,
            frozen=frozen,
            complete_families=args.complete_families,
            human_only=args.human_only,
            split_sha256=split_digest,
            assessments=_assessment_runs(args.assessments),
        )
    except (ValueError, OSError) as error:
        issues = (
            error.issues
            if isinstance(error, PreparationRejected)
            else [{"code": "preparation_failed"}]
        )
        if args.rejects is not None:
            write_jsonl(args.rejects, issues)
        event("dataset_preparation_rejected", issues=issues, detail=str(error))
        return 2
    if args.rejects is not None:
        quality = _read(args.output / "quality.json")
        write_jsonl(args.rejects, quality["quarantined"] + quality["over_budget"])
    event("dataset_prepared", split_ids=manifest.split_ids, dry_run=args.allow_pending)
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    _distinct(
        [args.dataset, args.predictions, args.output, args.config, args.manifest, args.provenance]
    )
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset)
    require_valid(audit)
    if args.dry_run:
        if args.manifest is not None or args.provenance is not None:
            raise ValueError("a dry run does not take inference provenance or produce a manifest")
        family = audit.records[0].fixture_family_id
        rows = [row for row in audit.records if row.fixture_family_id == family]
        # Exercise correct, malformed and missing output without using any live model.
        mock_values = [halo_conversation(rows[0])["messages"][-1]["content"], "invalid JSON"]
        predictions = {row.id: value for row, value in zip(rows, mock_values, strict=False)}
        result = evaluate(rows, predictions, seed=config.seed)
        report = {
            "kind": "evaluator_test_only",
            "records_exercised": result["overall"]["counts"]["samples"],
            "invalid_outputs_exercised": result["overall"]["counts"]["invalid"],
            "missing_predictions_exercised": result["overall"]["counts"]["missing"],
            "observed_model_performance": False,
        }
    else:
        if args.manifest is not None and args.output is None:
            raise ValueError("an evaluation manifest requires an output report file")
        if args.provenance is not None and args.manifest is None:
            raise ValueError("inference provenance requires an evaluation manifest")
        provenance = (
            EvaluationProvenance.model_validate(_read(args.provenance)) if args.provenance else None
        )
        report_path = (
            args.output.resolve().relative_to(args.manifest.parent.resolve()).as_posix()
            if args.manifest is not None
            else None
        )
        rows = select_records(audit, allow_pending=False)
        provider = StoredPredictions(args.predictions)
        report = evaluate_provider(rows, provider, bootstrap=args.bootstrap, seed=config.seed)
        report["kind"] = "stored_predictions"
        report["prediction_provenance"] = "user_supplied"
        report["inference_provenance_recorded"] = provenance is not None
        report["observed_model_performance"] = False
    manifest = None
    if not args.dry_run and args.manifest is not None:
        rendered = json_document(report)
        manifest = build_manifest(
            config,
            checksums={"evaluation": audit.checksum},
            split_ids=[args.split_id],
            settings={
                "provider": "stored_predictions",
                "bootstrap": args.bootstrap,
                "predictions_sha256": provider.checksum,
            },
            artifacts={
                "evaluation_report": hashlib.sha256((rendered + "\n").encode("utf-8")).hexdigest()
            },
            artifact_paths={"evaluation_report": report_path},
            provenance=provenance,
        )
    _write_report(args.output, report)
    if manifest is not None:
        write_json(args.manifest, manifest.model_dump(mode="json"))
    event("evaluation_finished", kind=report["kind"])
    return 0


def _fetch(args: argparse.Namespace) -> int:
    fetch_assets(args.directory)
    event("pinned_tokenizer_assets_ready")
    return 0


def _manifest(args: argparse.Namespace) -> int:
    RunManifest.model_validate(_read(args.path))
    event("manifest_validated")
    return 0


def _integrity(args: argparse.Namespace) -> int:
    manifest = RunManifest.model_validate(_read(args.path))
    datasets = {}
    for entry in args.dataset:
        name, sep, path = entry.partition("=")
        if not sep or not name or not path or name in datasets:
            raise ValueError("dataset references use distinct NAME=PATH entries")
        datasets[name] = Path(path)
    _distinct([args.path, args.report, args.predictions, *datasets.values()])
    root = args.root or args.path.parent
    if args.report is not None:
        packaged = {
            manifest.artifact_paths.get(name, name) for name in manifest.artifact_checksums
        } | set(manifest.dataset_artifacts.values())
        destination = args.report.resolve()
        for name in packaged:
            try:
                checked = (root / name).resolve()
            except (OSError, RuntimeError):
                continue  # The verifier reports unsafe or inaccessible paths.
            if destination == checked:
                raise ValueError("integrity report must not overwrite a checked artifact")
    result = verify_integrity(manifest, root, datasets=datasets, predictions=args.predictions)
    _write_report(args.report, result)
    return int(
        result["status"] == "failed" or (args.require_complete and result["status"] == "partial")
    )


def _diagnose(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.config, args.report])
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    require_valid(audit)
    _write_report(args.report, diagnose(audit, min_support=args.min_support, limit=args.limit))
    return 0


def _review_batches(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.notes, args.output])
    audit = audit_dataset(args.dataset)
    require_valid(audit)
    notes = _read(args.notes) if args.notes else {}
    write_review_batches(args.output, audit, size=args.families_per_batch, notes=notes)
    event("review_batches_written")
    return 0


def _freeze_split(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.config, args.parent, args.output, args.report])
    if args.output.exists():
        raise ValueError("split output must be a new path")
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    parent = FrozenSplit.model_validate(_read(args.parent)) if args.parent else None
    frozen = freeze_split(
        audit, config, args.version, parent=parent, replacement_reason=args.reason
    )
    report = split_statistics(resolve_frozen(audit, frozen))
    write_json(args.output, frozen.model_dump(mode="json"))
    _write_report(args.report, report)
    return 0


def _qualification(args: argparse.Namespace) -> int:
    _distinct(
        [
            args.dataset,
            args.config,
            args.split_manifest,
            args.report,
            args.review_queue,
            *args.assessments,
        ]
    )
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    frozen, digest = _split_document(args.split_manifest)
    assigned = resolve_frozen(audit, frozen) if frozen else None
    if args.human_only and (args.assessments or args.review_queue):
        raise ValueError("assessment receipts and selective review require evidence qualification")
    evidence = (
        None
        if args.human_only
        else verify_dataset(
            audit,
            assigned=assigned,
            split_sha256=digest,
            assessments=_assessment_runs(args.assessments),
        )
    )
    results = evidence.results if evidence else None
    assets = GemmaAssets(args.assets) if args.assets else None
    report = qualification_report(
        audit,
        threshold=config.near_duplicate_threshold,
        assets=assets,
        max_length=args.max_length,
        verification=results,
    )
    eligible = {row.id for row in qualify_families(audit.records, results).records}
    if assigned:
        report["splits"] = split_statistics(assigned)
        report["qualified_splits"] = split_statistics(
            {name: [row for row in rows if row.id in eligible] for name, rows in assigned.items()}
        )
    if evidence:
        queue = selective_review(
            audit.records, evidence, eligible, sample_rate=args.qc_rate, seed=args.qc_seed
        )
        report["verification"] = evidence.report(eligible)
        report["human_review_queue"] = {
            "records": len(queue),
            "family_count": len({item["family"] for item in queue}),
            "by_priority": dict(Counter(item["priority"] for item in queue)),
            "qc_rate": args.qc_rate,
            "qc_seed": args.qc_seed,
        }
        if args.review_queue:
            write_jsonl(args.review_queue, queue)
    _write_report(args.report, report)
    return 0


def _assess_mock(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.split_manifest, args.output])
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    run = assess_split(audit, frozen, digest, args.scope, MockAssessmentProvider())
    write_json(args.output, run.model_dump(mode="json"))
    event("assessment_mock_only", records=len(run.entries))
    return 0


def _freeze_reference(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.split_manifest, args.output])
    if args.output.exists():
        raise ValueError("reference output must be a new path")
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    reference = freeze_reference(audit, frozen, digest)
    write_json(args.output, reference.model_dump(mode="json"))
    return 0


def _measure_reference(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.split_manifest, args.reference, args.assessment, args.report])
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    reference = AssessmentReference.model_validate(_read(args.reference))
    run = AssessmentRun.model_validate(_read(args.assessment))
    _write_report(args.report, measure_reference(reference, run, audit, frozen, digest))
    return 0


def _check_holdout(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.config, args.report, *args.against])
    config = PhaseConfig.model_validate(_read(args.config))
    threshold = config.near_duplicate_threshold
    private = audit_dataset(args.dataset, threshold=threshold)
    digests = []
    for source in args.against:
        audit = audit_dataset(source, threshold=threshold)
        check_holdout(audit, private, threshold)
        digests.append(audit.checksum)
    _write_report(
        args.report,
        {
            "private_sha256": private.checksum,
            "against_sha256": digests,
            "threshold": threshold,
            "records": len(private.records),
        },
    )
    return 0


def _inference_source(dataset: Path, manifest: Path) -> tuple[Audit, FrozenSplit, str]:
    data = manifest.read_bytes()
    frozen = FrozenSplit.model_validate(decode_json(data))
    audit = audit_dataset(dataset, threshold=frozen.near_duplicate_threshold)
    return audit, frozen, hashlib.sha256(data).hexdigest()


def _mock_inference(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.split_manifest, args.prompt, args.output])
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    prompt = Prompt.model_validate(_read(args.prompt))
    provider = MockGenerationProvider()
    run, requests = plan_development_run(
        audit,
        frozen,
        digest,
        prompt=prompt,
        view=args.view,
        identity=provider.identity,
        settings=GenerationSettings(
            context_length=args.context_length,
            max_output_tokens=args.max_output_tokens,
            decoding={"do_sample": False},
        ),
    )
    run_inference(run, requests, provider, args.output, retry_errors=args.retry_errors)
    event(
        "mock_inference_finished",
        kind="mock",
        observed_model_performance=False,
        requests=len(requests),
    )
    return 0


def _measured_evaluation(args: argparse.Namespace) -> int:
    _distinct(
        [args.dataset, args.split_manifest, args.run, args.config, args.output, args.manifest]
    )
    config = PhaseConfig.model_validate(_read(args.config))
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    run_files = {
        "run": args.run / "run.json",
        "completion": args.run / "completion.json",
        "outcomes": args.run / "outcomes.json",
        "errors": args.run / "errors.jsonl",
        "predictions": args.run / "predictions.jsonl",
    }
    _distinct([args.output, args.manifest, args.dataset, args.split_manifest, *run_files.values()])
    relative = {
        f"inference_{name}": path.resolve().relative_to(args.manifest.parent.resolve()).as_posix()
        for name, path in run_files.items()
        if name != "predictions"
    }
    relative["evaluation_report"] = (
        args.output.resolve().relative_to(args.manifest.parent.resolve()).as_posix()
    )
    rows, predictions, evidence = measured_inputs(args.run, audit, frozen, digest)
    report = evaluate(rows, predictions, bootstrap=args.bootstrap, seed=config.seed)
    report.update(
        kind="measured_model",
        observed_model_performance=True,
        prediction_errors=len(rows) - len(predictions),
        evaluated_record_ids=[entry.id for entry in evidence.run.roster],
        prediction_sha256=evidence.seal.predictions_sha256,
    )
    seal = evidence.seal
    manifest = build_manifest(
        config,
        checksums={"evaluation": audit.checksum, "frozen_split": digest},
        split_ids=[evidence.run.split],
        settings={
            "provider": "measured_model",
            "bootstrap": args.bootstrap,
            "predictions_sha256": seal.predictions_sha256,
        },
        artifacts={
            "evaluation_report": hashlib.sha256(
                (json_document(report) + "\n").encode()
            ).hexdigest(),
            "inference_run": seal.run_sha256,
            "inference_outcomes": seal.outcomes_sha256,
            "inference_errors": seal.errors_sha256,
            "inference_completion": sha256_file(run_files["completion"]),
        },
        artifact_paths=relative,
        measured=evidence,
    )
    _write_report(args.output, report)
    write_json(args.manifest, manifest.model_dump(mode="json"))
    event("evaluation_finished", kind=report["kind"])
    return 0


def _verify_comparison(args: argparse.Namespace) -> int:
    directories = (args.arm_a, args.arm_b, args.arm_c)
    _distinct(
        [
            args.dataset,
            args.split_manifest,
            args.baseline_prompt,
            args.task_prompt,
            args.report,
            *directories,
        ]
    )
    if args.report is not None and any(
        args.report.resolve().is_relative_to(directory.resolve()) for directory in directories
    ):
        raise ValueError("comparison report must be outside the sealed run directories")
    audit, frozen, digest = _inference_source(args.dataset, args.split_manifest)
    report = verify_development_comparison(
        audit,
        frozen,
        digest,
        directories,
        baseline_prompt=Prompt.model_validate(_read(args.baseline_prompt)),
        task_prompt=Prompt.model_validate(_read(args.task_prompt)),
    )
    _write_report(args.report, report)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="codeguard")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, handler: Any, *, dataset: bool = False, config: bool = False):
        item = commands.add_parser(name)
        item.set_defaults(handler=handler)
        if dataset:
            item.add_argument("dataset", type=Path)
        if config:
            item.add_argument("--config", type=Path, default=Path("configs/phase1.json"))
        return item

    validate = command("validate", _validate, dataset=True, config=True)
    validate.add_argument("--report", type=Path)
    validate.add_argument("--rejects", type=Path)
    review = command("review", _review, dataset=True)
    review.add_argument("--output", type=Path, required=True)
    review.add_argument("--decisions", type=Path)
    review.add_argument("--report", type=Path)
    batches = command("review-batches", _review_batches, dataset=True)
    batches.add_argument("--output", type=Path, required=True)
    batches.add_argument("--notes", type=Path)
    batches.add_argument("--families-per-batch", type=int, default=6)
    freeze = command("freeze-split", _freeze_split, dataset=True, config=True)
    freeze.add_argument("--output", type=Path, required=True)
    freeze.add_argument("--version", required=True)
    freeze.add_argument("--parent", type=Path)
    freeze.add_argument("--reason", help="Explicitly replace the parent with a new split version")
    freeze.add_argument("--report", type=Path)
    qualification = command("qualify", _qualification, dataset=True, config=True)
    qualification.add_argument("--split-manifest", type=Path)
    qualification.add_argument("--assets", type=Path)
    qualification.add_argument("--max-length", type=int, default=2048)
    qualification.add_argument("--report", type=Path)
    qualification.add_argument("--human-only", action="store_true")
    qualification.add_argument(
        "--assessment", dest="assessments", type=Path, action="append", default=[]
    )
    qualification.add_argument("--review-queue", type=Path)
    qualification.add_argument("--qc-rate", type=float, default=0.2)
    qualification.add_argument("--qc-seed", type=int, default=3407)
    assess = command("assess-mock", _assess_mock, dataset=True)
    assess.add_argument("--split-manifest", type=Path, required=True)
    assess.add_argument("--scope", choices=("train", "dev"), default="dev")
    assess.add_argument("--output", type=Path, required=True)
    reference = command("freeze-assessment-reference", _freeze_reference, dataset=True)
    reference.add_argument("--split-manifest", type=Path, required=True)
    reference.add_argument("--output", type=Path, required=True)
    calibration = command("measure-assessment", _measure_reference, dataset=True)
    calibration.add_argument("--split-manifest", type=Path, required=True)
    calibration.add_argument("--reference", type=Path, required=True)
    calibration.add_argument("--assessment", type=Path, required=True)
    calibration.add_argument("--report", type=Path)
    holdout = command("check-holdout", _check_holdout, dataset=True, config=True)
    holdout.add_argument("--against", type=Path, action="append", required=True)
    holdout.add_argument("--report", type=Path)
    export = command("prepare", _prepare, dataset=True, config=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--blind", type=Path)
    export.add_argument("--assets", type=Path)
    export.add_argument("--max-length", type=int, default=2048)
    export.add_argument("--allow-pending", action="store_true")
    export.add_argument("--datasetdict", action="store_true")
    export.add_argument("--split-manifest", type=Path)
    export.add_argument("--complete-families", action="store_true")
    export.add_argument("--human-only", action="store_true")
    export.add_argument("--assessment", dest="assessments", type=Path, action="append", default=[])
    export.add_argument("--rejects", type=Path)
    benchmark = command("evaluate", _evaluate, dataset=True, config=True)
    source = benchmark.add_mutually_exclusive_group(required=True)
    source.add_argument("--predictions", type=Path)
    source.add_argument("--dry-run", action="store_true")
    benchmark.add_argument("--output", type=Path)
    benchmark.add_argument("--manifest", type=Path)
    benchmark.add_argument("--provenance", type=Path)
    benchmark.add_argument("--split-id", default="dev")
    benchmark.add_argument("--bootstrap", type=int, default=0)
    mock = command("infer-mock", _mock_inference, dataset=True)
    mock.add_argument("--split-manifest", type=Path, required=True)
    mock.add_argument("--prompt", type=Path, required=True)
    mock.add_argument("--view", choices=("full", "code-only", "context-only"), default="full")
    mock.add_argument("--context-length", type=int, default=4096)
    mock.add_argument("--max-output-tokens", type=int, default=256)
    mock.add_argument("--output", type=Path, required=True)
    mock.add_argument("--retry-errors", action="store_true")
    measured = command("evaluate-measured", _measured_evaluation, dataset=True, config=True)
    measured.add_argument("--split-manifest", type=Path, required=True)
    measured.add_argument("--run", type=Path, required=True)
    measured.add_argument("--output", type=Path, required=True)
    measured.add_argument("--manifest", type=Path, required=True)
    measured.add_argument("--bootstrap", type=int, default=0)
    comparison = command("verify-comparison", _verify_comparison, dataset=True)
    comparison.add_argument("--split-manifest", type=Path, required=True)
    comparison.add_argument("--baseline-prompt", type=Path, required=True)
    comparison.add_argument("--task-prompt", type=Path, required=True)
    comparison.add_argument("--arm-a", type=Path, required=True)
    comparison.add_argument("--arm-b", type=Path, required=True)
    comparison.add_argument("--arm-c", type=Path, required=True)
    comparison.add_argument("--report", type=Path)
    command("fetch-tokenizer", _fetch).add_argument("directory", type=Path)
    command("validate-manifest", _manifest).add_argument("path", type=Path)
    integrity = command("verify-integrity", _integrity)
    integrity.add_argument("path", type=Path)
    integrity.add_argument("--root", type=Path)
    integrity.add_argument("--dataset", action="append", default=[], metavar="NAME=PATH")
    integrity.add_argument("--predictions", type=Path)
    integrity.add_argument("--report", type=Path)
    integrity.add_argument("--require-complete", action="store_true")
    diagnostics = command("diagnose", _diagnose, dataset=True, config=True)
    diagnostics.add_argument("--min-support", type=int, default=3)
    diagnostics.add_argument("--limit", type=int, default=25)
    diagnostics.add_argument("--report", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _parser().parse_args(argv)
    try:
        return args.handler(args)
    except ValidationError as error:
        event(
            "schema_error",
            errors=error.errors(include_input=False, include_context=False, include_url=False),
        )
    except (OSError, ValueError, subprocess.CalledProcessError, RecursionError) as error:
        event("command_failed", detail=str(error))
    return 2
