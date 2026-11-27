"""Inference response transport for the independently scored benchmark."""

import hashlib
from pathlib import Path
from typing import Any, Protocol

from codeguard.data.io import decode_json, jsonl_rows
from codeguard.formatting.messages import Message
from codeguard.schemas.dataset import Contract, Identifier
from codeguard.schemas.inference import GenerationSettings, InferenceIdentity


class PredictionEnvelope(Contract):
    id: Identifier
    response: str


class InferenceProvider(Protocol):
    def predict(self, requests: dict[str, list[Message]]) -> dict[str, str]: ...


class StoredPredictions:
    """Read benchmark responses stored as raw model outputs."""

    def __init__(self, path: Path):
        self.path = path
        self.checksum: str | None = None

    def predict(self, requests: dict[str, list[Message]]) -> dict[str, str]:
        self.checksum = None
        checksum = hashlib.sha256()
        result = {}
        for line, value in jsonl_rows(self.path):
            checksum.update(value)
            try:
                row = PredictionEnvelope.model_validate(decode_json(value))
            except (ValueError, RecursionError) as error:
                raise ValueError(f"invalid prediction envelope on line {line}") from error
            if row.id in result:
                raise ValueError(f"duplicate prediction ID on line {line}")
            result[row.id] = row.response
        self.checksum = checksum.hexdigest()
        return result


class MockGenerationProvider:
    """Fixed, label-free response for testing the inference plumbing."""

    identity = InferenceIdentity(kind="mock", engine="mock", engine_version="1")

    def count_input_tokens(self, messages: list[Message]) -> int:
        # Deliberately a byte-count proxy. This is not a Gemma token measurement.
        return sum(len(message["content"].encode("utf-8")) for message in messages)

    def generate(
        self, record_id: str, messages: list[Message], settings: GenerationSettings
    ) -> str:
        return "mock output"


class TransformersProvider:
    """Adapter for a separately loaded Transformers tokenizer and model.

    The caller owns runtime pinning, offline loads, adapter attachment and device placement.
    This code path requires the organizer's runtime check before a measured run.
    """

    def __init__(self, identity: InferenceIdentity, tokenizer: Any, model: Any):
        if identity.kind != "model" or identity.engine.lower() != "transformers":
            raise ValueError("Transformers provider requires actual Transformers model identity")
        self.identity = identity
        self.tokenizer = tokenizer
        self.model = model

    def _inputs(self, messages: list[Message]) -> Any:
        return self.tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
            enable_thinking=False,
        )

    def count_input_tokens(self, messages: list[Message]) -> int:
        return int(self._inputs(messages)["input_ids"].shape[-1])

    def generate(
        self, record_id: str, messages: list[Message], settings: GenerationSettings
    ) -> str:
        inputs = self._inputs(messages)
        size = int(inputs["input_ids"].shape[-1])
        if size + settings.max_output_tokens > settings.context_length:
            raise ValueError("encoded input and output budget exceed context")
        if settings.decoding["do_sample"]:
            raise ValueError("the reference adapter currently supports deterministic decoding")
        self.model.eval()
        result = self.model.generate(
            **inputs.to(self.model.device),
            max_new_tokens=settings.max_output_tokens,
            num_return_sequences=1,
            return_dict_in_generate=False,
            **settings.decoding,
        )
        return str(self.tokenizer.decode(result[0][size:], skip_special_tokens=True))
