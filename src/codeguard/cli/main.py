"""The local dataset and benchmark entry points."""

import argparse
import logging
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from codeguard.data.io import (
    canonical_json,
    decode_json,
    jsonl_rows,
    sha256_file,
    write_json,
    write_jsonl,
)
from codeguard.data.prepare import build_manifest, prepare, require_valid, select_records
from codeguard.data.validation import apply_reviews, audit_dataset, record_checksum
from codeguard.evaluation.providers import StoredPredictions
from codeguard.evaluation.scoring import evaluate, evaluate_provider
from codeguard.formatting.gemma import fetch_assets
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import ReviewDecision
from codeguard.schemas.manifest import PhaseConfig, RunManifest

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
    _distinct([args.dataset, args.decisions, args.output])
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
        event("review_queue_written")
    else:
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
    _distinct([args.dataset, args.config, args.output, args.blind])
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset, threshold=config.near_duplicate_threshold)
    blind = (
        audit_dataset(args.blind, threshold=config.near_duplicate_threshold) if args.blind else None
    )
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
    event("dataset_prepared", split_ids=manifest.split_ids, dry_run=args.allow_pending)
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    _distinct([args.dataset, args.predictions, args.output, args.config, args.manifest])
    config = PhaseConfig.model_validate(_read(args.config))
    audit = audit_dataset(args.dataset)
    require_valid(audit)
    if args.dry_run:
        if args.manifest is not None:
            raise ValueError("a dry run does not produce an evaluation manifest")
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
        rows = select_records(audit, allow_pending=False)
        provider = StoredPredictions(args.predictions)
        report = evaluate_provider(rows, provider, bootstrap=args.bootstrap, seed=config.seed)
        report["kind"] = "stored_predictions"
        report["prediction_provenance"] = "user_supplied"
    _write_report(args.output, report)
    if not args.dry_run and args.manifest is not None:
        manifest = build_manifest(
            config,
            checksums={"evaluation": audit.checksum},
            split_ids=[args.split_id],
            settings={
                "provider": "stored_predictions",
                "bootstrap": args.bootstrap,
                "predictions_sha256": provider.checksum,
            },
            artifacts={"evaluation_report": sha256_file(args.output)},
        )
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
    export = command("prepare", _prepare, dataset=True, config=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--blind", type=Path)
    export.add_argument("--assets", type=Path)
    export.add_argument("--max-length", type=int, default=2048)
    export.add_argument("--allow-pending", action="store_true")
    export.add_argument("--datasetdict", action="store_true")
    benchmark = command("evaluate", _evaluate, dataset=True, config=True)
    source = benchmark.add_mutually_exclusive_group(required=True)
    source.add_argument("--predictions", type=Path)
    source.add_argument("--dry-run", action="store_true")
    benchmark.add_argument("--output", type=Path)
    benchmark.add_argument("--manifest", type=Path)
    benchmark.add_argument("--split-id", default="dev")
    benchmark.add_argument("--bootstrap", type=int, default=0)
    command("fetch-tokenizer", _fetch).add_argument("directory", type=Path)
    command("validate-manifest", _manifest).add_argument("path", type=Path)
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
