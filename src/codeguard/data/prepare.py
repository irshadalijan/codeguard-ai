"""Prepare preassigned train/dev artifacts without exporting a private holdout."""

import platform
import subprocess
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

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
from codeguard.schemas.manifest import PhaseConfig, RunManifest


def build_manifest(
    config: PhaseConfig,
    *,
    checksums: dict[str, str],
    split_ids: list[str],
    settings: dict,
    artifacts: dict[str, str],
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
    require_valid(audit)
    if output.exists():
        raise ValueError("prepare requires a new output directory")
    if max_length < 1:
        raise ValueError("max length must be positive")
    eligible_ids = {row.id for row in select_records(audit, allow_pending=allow_pending)}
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
        raise ValueError("each preassigned split needs eligible rows")
    checksums = {"source": audit.checksum}
    if blind is not None:
        require_valid(blind)
        check_disjoint({"source": audit.records, "blind": blind.records})
        blind_ids = {row.id for row in blind.records}
        for pair in near_duplicates(audit.records + blind.records, config.near_duplicate_threshold):
            if (pair.first_id in blind_ids) != (pair.second_id in blind_ids):
                raise ValueError("near-duplicate content crosses pilot and private holdout")
        checksums["private_holdout"] = blind.checksum

    if assets_dir is not None and (
        config.base_model_id != MODEL_ID or config.tokenizer_revision != REVISION
    ):
        raise ValueError("configuration does not match the supported pinned Gemma assets")
    assets = GemmaAssets(assets_dir) if assets_dir is not None else None
    splits_report = {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        package = Path(temporary) / "package"
        package.mkdir()
        for name, rows in splits.items():
            messages = [halo_conversation(row) for row in rows]
            encoded = [assets.encode(row["messages"]) for row in messages] if assets else []
            splits_report[name] = {
                "record_ids": [row.id for row in rows],
                "family_count": len({row.fixture_family_id for row in rows}),
                "token_lengths": summarize_lengths(
                    [len(item.input_ids) for item in encoded], limit=max_length
                )
                if assets
                else None,
                "over_limit_ids": [
                    row.id
                    for row, item in zip(rows, encoded, strict=True)
                    if len(item.input_ids) > max_length
                ]
                if assets
                else [],
            }
            write_jsonl(
                package / f"{name}.records.jsonl", (row.model_dump(mode="json") for row in rows)
            )
            write_jsonl(package / f"{name}.messages.jsonl", messages)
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
                "reference_mask": MASK_PROVENANCE if assets else "not_run",
                "halo_collator_verified": False,
                "splits": splits_report,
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
                "reference_token_limit": max_length,
                "halo_collator_verified": False,
                "tokenizer_asset_checksums": {
                    name: sha256_file(assets_dir / name) for name in ASSET_SPECS
                }
                if assets_dir is not None
                else {},
            },
            artifacts=artifact_hashes,
        )
        write_json(package / "manifest.json", manifest.model_dump(mode="json"))
        package.rename(output)
    return manifest
