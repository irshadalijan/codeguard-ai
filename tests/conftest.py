import json
from pathlib import Path

import pytest

from codeguard.schemas.dataset import Record

PILOT = Path(__file__).resolve().parents[1] / "datasets/fixtures/pilot-v0.1.jsonl"


@pytest.fixture
def pilot_path() -> Path:
    return PILOT


@pytest.fixture
def payload(pilot_path: Path) -> dict:
    return json.loads(pilot_path.read_text(encoding="utf-8").splitlines()[0])


@pytest.fixture
def sample(payload: dict) -> Record:
    return Record.model_validate(payload)
