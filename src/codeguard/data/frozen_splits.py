"""Versioned, appendable train/development assignments."""

from collections import Counter
from typing import Literal, Self

from pydantic import Field, model_validator

from codeguard.data.io import sha256_json
from codeguard.data.split import check_disjoint, related_components, split_records
from codeguard.data.validation import Audit, record_checksum
from codeguard.schemas.dataset import SHA256, Contract, Identifier, Record, Text
from codeguard.schemas.manifest import PhaseConfig

SplitName = Literal["train", "dev"]


class Membership(Contract):
    family: Identifier
    project: Identifier
    provenance_sha256: SHA256
    content_sha256: SHA256
    approved: bool


class FrozenSplit(Contract):
    schema_version: Literal[1] = 1
    split_version: Identifier
    dataset_sha256: SHA256
    seed: int = Field(ge=0)
    dev_fraction: float = Field(gt=0, lt=1)
    near_duplicate_threshold: float = Field(gt=0, le=1)
    parent_sha256: SHA256 | None = None
    replacement_reason: Text | None = None
    families: dict[Identifier, SplitName]
    projects: dict[Identifier, SplitName]
    records: dict[Identifier, Membership]

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.replacement_reason is not None and self.parent_sha256 is None:
            raise ValueError("a replacement reason requires a parent manifest")
        if set(self.families) != {row.family for row in self.records.values()} or set(
            self.projects
        ) != {row.project for row in self.records.values()}:
            raise ValueError("split manifest must cover exactly the recorded families and projects")
        if set(self.families.values()) != {"train", "dev"}:
            raise ValueError("a frozen split must have nonempty train and dev")
        if any(
            self.families[row.family] != self.projects[row.project] for row in self.records.values()
        ):
            raise ValueError("conflicting family and project assignments")
        return self


def _membership(row: Record) -> Membership:
    return Membership(
        family=row.fixture_family_id,
        project=row.source_project_id,
        provenance_sha256=sha256_json(
            row.model_dump(
                mode="json",
                include={"provenance_type", "source_revision", "source_license", "source_url"},
            )
        ),
        content_sha256=record_checksum(row),
        approved=row.verification.status == "approved",
    )


def resolve_frozen(audit: Audit, manifest: FrozenSplit) -> dict[str, list[Record]]:
    if audit.rejections or audit.checksum != manifest.dataset_sha256:
        raise ValueError("split manifest must match the validated dataset checksum")
    if audit.threshold != manifest.near_duplicate_threshold:
        raise ValueError("audit must use the frozen near-duplicate threshold")
    if {row.id: _membership(row) for row in audit.records} != manifest.records:
        raise ValueError("split manifest record roster, membership or provenance does not match")
    result: dict[str, list[Record]] = {"train": [], "dev": []}
    for row in sorted(audit.records, key=lambda row: row.id):
        result[manifest.families[row.fixture_family_id]].append(row)
    check_disjoint(result)
    owner = {row.id: split for split, rows in result.items() for row in rows}
    if any(owner[pair.first_id] != owner[pair.second_id] for pair in audit.near_duplicates):
        raise ValueError("a near-duplicate relationship crosses frozen splits")
    return result


def freeze_split(
    audit: Audit,
    config: PhaseConfig,
    version: str,
    *,
    parent: FrozenSplit | None = None,
    replacement_reason: str | None = None,
) -> FrozenSplit:
    if audit.rejections:
        raise ValueError("cannot freeze a rejected dataset")
    if replacement_reason is not None and (parent is None or version == parent.split_version):
        raise ValueError("replacement requires a parent and a distinct split version")
    records = {row.id: _membership(row) for row in audit.records}
    extend = parent is not None and replacement_reason is None
    manifest_settings = {
        "seed": config.seed,
        "dev_fraction": config.dev_fraction,
        "near_duplicate_threshold": config.near_duplicate_threshold,
    }
    if parent is not None:
        if extend and (
            version != parent.split_version
            or any(value != getattr(parent, name) for name, value in manifest_settings.items())
        ):
            raise ValueError("extension must preserve the frozen version and splitting policy")
        for key, old in parent.records.items():
            current = records.get(key)
            if current is None or (current.family, current.project, current.provenance_sha256) != (
                old.family,
                old.project,
                old.provenance_sha256,
            ):
                raise ValueError(
                    "extension removed a record or changed its family, project or provenance"
                )
            if current.approved and current.content_sha256 != old.content_sha256:
                raise ValueError(
                    "freeze revised content as pending before extending with its approval"
                )
    preferred = {
        row.id: split
        for split, rows in split_records(
            audit.records,
            seed=config.seed,
            dev_fraction=config.dev_fraction,
            related=audit.near_duplicates,
        ).items()
        for row in rows
    }
    families = {}
    projects = {}
    for group in related_components(audit.records, audit.near_duplicates):
        anchors = set()
        if parent is not None:
            anchors.update(
                parent.families[row.fixture_family_id]
                for row in group
                if row.fixture_family_id in parent.families
            )
            anchors.update(
                parent.projects[row.source_project_id]
                for row in group
                if row.source_project_id in parent.projects
            )
        if len(anchors) > 1:
            raise ValueError("new relationship joins historical train and dev assignments")
        chosen = next(iter(anchors), preferred[group[0].id])
        families.update((row.fixture_family_id, chosen) for row in group)
        projects.update((row.source_project_id, chosen) for row in group)

    manifest = FrozenSplit.model_validate(
        {
            **manifest_settings,
            "split_version": version,
            "dataset_sha256": audit.checksum,
            "parent_sha256": sha256_json(parent.model_dump(mode="json")) if parent else None,
            "replacement_reason": replacement_reason,
            "families": families,
            "projects": projects,
            "records": records,
        }
    )
    resolve_frozen(audit, manifest)
    return manifest


def split_statistics(splits: dict[str, list[Record]]) -> dict:
    return {
        name: {
            "records": len(rows),
            "families": len({row.fixture_family_id for row in rows}),
            "by_category": dict(Counter(row.security_category for row in rows)),
            "by_status": dict(Counter(row.ground_truth.status for row in rows)),
            "by_review": dict(Counter(row.verification.status for row in rows)),
        }
        for name, rows in splits.items()
    }
