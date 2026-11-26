"""Reproducibility metadata for a local artifact or a future measured run."""

from typing import Self

from pydantic import Field, JsonValue, model_validator

from codeguard.schemas.dataset import SHA256, Contract, GitRevision, Identifier, Text


class RunManifest(Contract):
    schema_version: int = Field(default=1, ge=1, le=1)
    codeguard_commit: GitRevision
    codeguard_dirty: bool
    halo_revision: GitRevision
    base_model_id: Text
    base_model_revision: GitRevision
    tokenizer_revision: GitRevision
    dataset_checksums: dict[str, SHA256] = Field(min_length=1)
    split_ids: list[Identifier] = Field(min_length=1)
    seed: int = Field(ge=0)
    configuration: dict[str, JsonValue]
    evaluation_settings: dict[str, JsonValue]
    environment: dict[str, Text] = Field(min_length=1)
    artifact_checksums: dict[str, SHA256]

    @model_validator(mode="after")
    def unique_splits(self) -> Self:
        if len(set(self.split_ids)) != len(self.split_ids):
            raise ValueError("split identifiers must be unique")
        return self


class PhaseConfig(Contract):
    base_model_id: Text
    base_model_revision: GitRevision
    tokenizer_revision: GitRevision
    halo_revision: GitRevision
    seed: int = Field(ge=0)
    dev_fraction: float = Field(gt=0, lt=1)
    near_duplicate_threshold: float = Field(gt=0, le=1)
