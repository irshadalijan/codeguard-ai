"""Reproducibility metadata for a local artifact or a future measured run."""

from typing import Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from codeguard.schemas.dataset import SHA256, Contract, GitRevision, Identifier, Text, relative_path
from codeguard.schemas.inference import MeasuredInference

_SHA256 = TypeAdapter(SHA256)


class EvaluationProvenance(Contract):
    """Operator-supplied identity of a completed inference run."""

    model_id: Text
    model_revision: Text
    adapter_id: Text | None = None
    adapter_revision: Text | None = None
    inference_engine: Text
    prompt_sha256: SHA256
    decoding_parameters: dict[str, JsonValue]
    context_length: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0)
    dataset_revision: Text
    checkpoint_identity: Text

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.adapter_id is None) != (self.adapter_revision is None):
            raise ValueError("adapter ID and revision must be provided together")
        if self.max_output_tokens > self.context_length:
            raise ValueError("output token limit exceeds context length")
        return self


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
    artifact_paths: dict[str, str] = Field(default_factory=dict)
    dataset_artifacts: dict[str, str] = Field(default_factory=dict)
    evaluation_provenance: EvaluationProvenance | None = None
    measured_inference: MeasuredInference | None = None

    @model_validator(mode="after")
    def unique_splits(self) -> Self:
        if len(set(self.split_ids)) != len(self.split_ids):
            raise ValueError("split identifiers must be unique")
        if self.artifact_paths.keys() - self.artifact_checksums.keys():
            raise ValueError("artifact path aliases need matching checksums")
        if self.dataset_artifacts.keys() - self.dataset_checksums.keys():
            raise ValueError("embedded dataset paths need matching checksums")
        if "predictions_sha256" in self.evaluation_settings:
            _SHA256.validate_python(self.evaluation_settings["predictions_sha256"], strict=True)
        measured = self.measured_inference
        if measured is not None:
            run, seal = measured.run, measured.seal
            if (
                self.evaluation_settings.get("provider") != "measured_model"
                or self.evaluation_settings.get("predictions_sha256") != seal.predictions_sha256
                or self.dataset_checksums.get("evaluation") != run.dataset_sha256
                or self.dataset_checksums.get("frozen_split") != run.split_sha256
                or self.split_ids != [run.split]
                or self.evaluation_provenance is not None
                or any(
                    self.artifact_checksums.get(f"inference_{name}")
                    != getattr(seal, f"{name}_sha256")
                    for name in ("run", "outcomes", "errors")
                )
                or not {"evaluation_report", "inference_completion"}
                <= self.artifact_checksums.keys()
            ):
                raise ValueError("measured manifest must bind the complete inference evidence")
        elif self.evaluation_settings.get("provider") == "measured_model":
            raise ValueError("measured report requires complete measured inference provenance")
        for name in (
            *self.artifact_checksums,
            *self.artifact_paths.values(),
            *self.dataset_artifacts.values(),
        ):
            relative_path(name)
        return self


class PhaseConfig(Contract):
    base_model_id: Text
    base_model_revision: GitRevision
    tokenizer_revision: GitRevision
    halo_revision: GitRevision
    seed: int = Field(ge=0)
    dev_fraction: float = Field(gt=0, lt=1)
    near_duplicate_threshold: float = Field(gt=0, le=1)
