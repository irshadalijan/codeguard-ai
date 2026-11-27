"""Frozen inputs and byte identities for resumable inference."""

from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from codeguard.data.io import sha256_json
from codeguard.schemas.dataset import SHA256, Contract, GitRevision, Identifier, Text

InputView = Literal["full", "code-only", "context-only"]


class Prompt(Contract):
    variant: Identifier
    system: Text

    @property
    def digest(self) -> str:
        return sha256_json(self.model_dump(mode="json"))


class GenerationSettings(Contract):
    context_length: int = Field(gt=1)
    max_output_tokens: int = Field(gt=0)
    decoding: dict[str, JsonValue] = Field(min_length=1)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if self.max_output_tokens >= self.context_length:
            raise ValueError("context must leave room for input tokens")
        if type(self.decoding.get("do_sample")) is not bool:
            raise ValueError("decoding must explicitly specify do_sample")
        managed = {
            "max_new_tokens",
            "max_length",
            "min_new_tokens",
            "min_length",
            "input_ids",
            "attention_mask",
            "inputs",
            "inputs_embeds",
            "return_dict_in_generate",
            "num_return_sequences",
            "generation_config",
        }
        if managed & self.decoding.keys():
            raise ValueError("decoding parameters override managed generation settings")
        return self


class InferenceIdentity(Contract):
    kind: Literal["mock", "model"]
    engine: Text
    engine_version: Text
    model_id: Text | None = None
    model_revision: GitRevision | None = None
    tokenizer_revision: GitRevision | None = None
    adapter_id: Text | None = None
    adapter_revision: GitRevision | None = None
    checkpoint_sha256: SHA256 | None = None

    @model_validator(mode="after")
    def model_provenance(self) -> Self:
        if (self.adapter_id is None) != (self.adapter_revision is None):
            raise ValueError("an adapter requires both identity and immutable revision")
        fields = (
            self.model_id,
            self.model_revision,
            self.tokenizer_revision,
            self.checkpoint_sha256,
        )
        if self.kind == "model":
            if not all(fields) or self.engine.lower().startswith("mock"):
                raise ValueError(
                    "model run needs immutable model, tokenizer and checkpoint identities"
                )
        elif any(fields) or self.adapter_id is not None:
            raise ValueError("mock runs cannot claim model or adapter identity")
        return self


class RequestDigest(Contract):
    id: Identifier
    messages_sha256: SHA256


class InferenceRun(Contract):
    schema_version: Literal[1] = 1
    dataset_sha256: SHA256
    split_sha256: SHA256
    split_version: Identifier
    split: Literal["dev"]
    view: InputView
    prompt: Prompt
    prompt_sha256: SHA256
    settings: GenerationSettings
    identity: InferenceIdentity
    roster: list[RequestDigest] = Field(min_length=1)

    @model_validator(mode="after")
    def frozen_inputs(self) -> Self:
        ids = [entry.id for entry in self.roster]
        if ids != sorted(set(ids)):
            raise ValueError("inference roster must be sorted and unique")
        if self.prompt_sha256 != self.prompt.digest:
            raise ValueError("frozen prompt digest does not match its content")
        return self


class Outcome(Contract):
    response: str | None = None
    error: Literal["context_budget", "provider_error"] | None = None
    error_type: Text | None = None
    input_tokens: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if (self.response is None) == (self.error is None):
            raise ValueError("request outcome needs exactly one response or error")
        if (self.error == "provider_error") != (self.error_type is not None):
            raise ValueError("only provider errors carry an exception type")
        return self


class InferenceSeal(Contract):
    run_sha256: SHA256
    outcomes_sha256: SHA256
    predictions_sha256: SHA256
    errors_sha256: SHA256


class MeasuredInference(Contract):
    run: InferenceRun
    seal: InferenceSeal

    @model_validator(mode="after")
    def require_model(self) -> Self:
        if self.run.identity.kind != "model":
            raise ValueError("mock run cannot supply measured inference provenance")
        return self
