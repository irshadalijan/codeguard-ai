"""Prepare preassigned train/dev artifacts without exporting a private holdout."""

import platform
import re
import subprocess
from dataclasses import asdict
from importlib.metadata import version
from ipaddress import ip_address
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from codeguard.data.io import sha256_file, write_json, write_jsonl
from codeguard.data.split import check_disjoint, split_records
from codeguard.data.validation import Audit, near_duplicates
from codeguard.formatting.gemma import (
    ASSET_SPECS,
    ASSISTANT_MARKER,
    MASK_PROVENANCE,
    MODEL_ID,
    REVISION,
    GemmaAssets,
    summarize_lengths,
)
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import Record
from codeguard.schemas.manifest import EvaluationProvenance, PhaseConfig, RunManifest


class PreparationRejected(ValueError):
    def __init__(self, message: str, issues: list[dict]):
        super().__init__(message)
        self.issues = issues


def build_manifest(
    config: PhaseConfig,
    *,
    checksums: dict[str, str],
    split_ids: list[str],
    settings: dict,
    artifacts: dict[str, str],
    artifact_paths: dict[str, str] | None = None,
    dataset_artifacts: dict[str, str] | None = None,
    provenance: EvaluationProvenance | None = None,
) -> RunManifest:
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], text=True, capture_output=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain"], text=True, capture_output=True, check=True
    ).stdout
    return RunManifest(
        codeguard_commit=revision,
        codeguard_dirty=bool(dirty),
        halo_revision=config.halo_revision,
        base_model_id=config.base_model_id,
        base_model_revision=config.base_model_revision,
        tokenizer_revision=config.tokenizer_revision,
        dataset_checksums=checksums,
        split_ids=split_ids,
        seed=config.seed,
        configuration=config.model_dump(mode="json"),
        evaluation_settings=settings,
        environment={
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pydantic": version("pydantic"),
        },
        artifact_checksums=artifacts,
        artifact_paths=artifact_paths or {},
        dataset_artifacts=dataset_artifacts or {},
        evaluation_provenance=provenance,
    )


def require_valid(audit: Audit) -> None:
    if audit.rejections:
        raise ValueError("dataset rejected by validation; run codeguard validate for row details")


def select_records(audit: Audit, *, allow_pending: bool) -> list[Record]:
    eligible = {"approved", "pending"} if allow_pending else {"approved"}
    rows = [row for row in audit.records if row.verification.status in eligible]
    if not rows:
        raise ValueError("no eligible records; human approval is required outside a dry run")
    return rows


def _provenance_pinned(row: Record) -> bool:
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


def prepare(
    audit: Audit,
    output: Path,
    config: PhaseConfig,
    *,
    allow_pending: bool,
    blind: Audit | None = None,
    assets_dir: Path | None = None,
    max_length: int = 2048,
    datasetdict: bool = False,
) -> RunManifest:
    if audit.rejections:
        raise PreparationRejected(
            "dataset rejected by validation", [asdict(issue) for issue in audit.rejections]
        )
    if output.exists():
        raise ValueError("prepare requires a new output directory")
    if max_length < 1:
        raise ValueError("max length must be positive")
    allowed = {"approved", "pending"} if allow_pending else {"approved"}
    quarantine = [
        {"id": row.id, "code": "review_" + row.verification.status}
        for row in audit.records
        if row.verification.status not in allowed
    ]
    if len(quarantine) == len(audit.records):
        raise PreparationRejected("no eligible records for export", quarantine)
    eligible = select_records(audit, allow_pending=allow_pending)
    if not allow_pending:
        unresolved = [
            {"id": row.id, "code": "unresolved_provenance"}
            for row in eligible
            if not _provenance_pinned(row)
        ]
        if unresolved:
            raise PreparationRejected(
                "approved records have unresolved provenance", quarantine + unresolved
            )
        if assets_dir is None:
            raise PreparationRejected(
                "regular exports require pinned tokenizer assets",
                quarantine + [{"code": "tokenizer_required"}],
            )
    eligible_ids = {row.id for row in eligible}
    assigned = split_records(
        audit.records,
        seed=config.seed,
        dev_fraction=config.dev_fraction,
        related=audit.near_duplicates,
    )
    splits = {
        name: [row for row in rows if row.id in eligible_ids] for name, rows in assigned.items()
    }
    if not all(splits.values()):
        raise PreparationRejected(
            "each preassigned split needs eligible rows",
            quarantine + [{"code": "empty_eligible_split"}],
        )
    checksums = {"source": audit.checksum}
    if blind is not None:
        if blind.rejections:
            raise PreparationRejected(
                "private holdout rejected by validation",
                [
                    {
                        "code": "invalid_private_holdout",
                        "rejected_rows": len({issue.line for issue in blind.rejections}),
                    }
                ],
            )
        try:
            check_disjoint({"source": audit.records, "blind": blind.records})
        except ValueError as error:
            raise PreparationRejected(
                "private holdout overlaps the source corpus", [{"code": "private_holdout_overlap"}]
            ) from error
        blind_ids = {row.id for row in blind.records}
        for pair in near_duplicates(audit.records + blind.records, config.near_duplicate_threshold):
            if (pair.first_id in blind_ids) != (pair.second_id in blind_ids):
                raise PreparationRejected(
                    "near-duplicate content crosses pilot and private holdout",
                    [{"code": "private_holdout_near_duplicate"}],
                )
        checksums["private_holdout"] = blind.checksum

    if assets_dir is not None and (
        config.base_model_id != MODEL_ID or config.tokenizer_revision != REVISION
    ):
        raise ValueError("configuration does not match the supported pinned Gemma assets")
    assets = GemmaAssets(assets_dir) if assets_dir is not None else None
    splits_report = {}
    over_budget = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        package = Path(temporary) / "package"
        package.mkdir()
        for name, rows in splits.items():
            messages = [halo_conversation(row) for row in rows]
            encoded = [assets.encode(row["messages"]) for row in messages] if assets else []
            excess = [
                {
                    "id": row.id,
                    "code": "token_budget_exceeded",
                    "tokens": len(item.input_ids),
                    "limit": max_length,
                }
                for row, item in zip(rows, encoded, strict=assets is not None)
                if len(item.input_ids) > max_length
            ]
            over_budget.extend(excess)
            splits_report[name] = {
                "record_ids": [row.id for row in rows],
                "family_count": len({row.fixture_family_id for row in rows}),
                "token_lengths": summarize_lengths(
                    [len(item.input_ids) for item in encoded], limit=max_length
                )
                if assets
                else None,
                "over_limit_ids": [issue["id"] for issue in excess],
            }
            write_jsonl(
                package / f"{name}.records.jsonl", (row.model_dump(mode="json") for row in rows)
            )
            write_jsonl(package / f"{name}.messages.jsonl", messages)
        if over_budget and not allow_pending:
            raise PreparationRejected(
                "approved records exceed the token budget", quarantine + over_budget
            )
        if datasetdict:
            try:
                from datasets import Dataset, DatasetDict
            except ModuleNotFoundError as error:
                raise ValueError("install the datasetdict extra for Hugging Face export") from error
            DatasetDict(
                {
                    halo_name: Dataset.from_list([halo_conversation(row) for row in splits[split]])
                    for halo_name, split in (("train", "train"), ("validation", "dev"))
                }
            ).save_to_disk(str(package / "halo-dataset"))
            write_json(
                package / "halo-data-settings.json",
                {
                    "dataset": "./halo-dataset",
                    "conversation_field": "messages",
                    "test_size": None,
                    "train_on_completions_only": True,
                    "assistant_message_template": ASSISTANT_MARKER,
                },
            )
        write_json(
            package / "splits.json",
            {
                "dry_run": allow_pending,
                "training_eligible": not allow_pending,
                "reference_mask": MASK_PROVENANCE if assets else "not_run",
                "halo_collator_verified": False,
                "splits": splits_report,
            },
        )
        write_json(
            package / "quality.json",
            {
                "training_eligible": not allow_pending,
                "notice": "Dry-run artifacts are unsuitable for training."
                if allow_pending
                else "Approved and token-budget checked.",
                "quarantined": quarantine,
                "over_budget": over_budget,
            },
        )
        artifact_hashes = {
            path.relative_to(package).as_posix(): sha256_file(path)
            for path in sorted(package.rglob("*"))
            if path.is_file()
        }
        checksums.update({name: artifact_hashes[f"{name}.records.jsonl"] for name in splits})
        manifest = build_manifest(
            config,
            checksums=checksums,
            split_ids=list(splits),
            settings={
                "dry_run": allow_pending,
                "training_eligible": not allow_pending,
                "reference_token_limit": max_length,
                "halo_collator_verified": False,
                "tokenizer_asset_checksums": {
                    name: sha256_file(assets_dir / name) for name in ASSET_SPECS
                }
                if assets_dir is not None
                else {},
            },
            artifacts=artifact_hashes,
            dataset_artifacts={name: f"{name}.records.jsonl" for name in splits},
        )
        write_json(package / "manifest.json", manifest.model_dump(mode="json"))
        package.rename(output)
    return manifest
