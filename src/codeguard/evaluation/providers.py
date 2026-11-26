"""Inference response transport for the independently scored benchmark."""

import hashlib
from pathlib import Path
from typing import Protocol

from codeguard.data.io import decode_json, jsonl_rows
from codeguard.formatting.messages import Message
from codeguard.schemas.dataset import Contract, Identifier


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
