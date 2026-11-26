"""The local dataset and benchmark entry points."""

import argparse
import hashlib
import logging
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from codeguard.data.diagnostics import diagnose
from codeguard.data.integrity import verify_integrity
from codeguard.data.io import (
    canonical_json,
    decode_json,
    json_document,
    jsonl_rows,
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
from codeguard.data.review import write_review_report
from codeguard.data.validation import apply_reviews, audit_dataset, record_checksum
from codeguard.evaluation.providers import StoredPredictions
from codeguard.evaluation.scoring import evaluate, evaluate_provider
from codeguard.formatting.gemma import fetch_assets
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import ReviewDecision
from codeguard.schemas.manifest import EvaluationProvenance, PhaseConfig, RunManifest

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
        decisions = [
            ReviewDecision.model_validate(decode_json(raw)) for _, raw in jsonl_rows(args.decisions)
        ]
        if not decisions:
            raise ValueError("empty review decisions")
        updated = apply_reviews(audit.records, decisions)
        write_jsonl(args.output, (record.model_dump(mode="json") for record in updated))
        event("human_review_decisions_applied", decisions=len(decisions))
    return 0


def _prepare(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.config, args.output, args.blind, args.rejects])
    if args.rejects is not None and args.rejects.resolve().is_relative_to(args.output.resolve()):
        raise ValueError("rejection report must be outside the package directory")
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    blind = (
        audit_dataset(args.blind, threshold=config.near_duplicate_threshold) if args.blind else None
    )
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
    export = command("prepare", _prepare, dataset=True, config=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--blind", type=Path)
    export.add_argument("--assets", type=Path)
    export.add_argument("--max-length", type=int, default=2048)
    export.add_argument("--allow-pending", action="store_true")
    export.add_argument("--datasetdict", action="store_true")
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
