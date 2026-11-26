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


@pytest.fixture
def fake_gemma_assets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from codeguard.data import prepare
    from codeguard.formatting.gemma import ASSET_SPECS, ReferenceEncoding

    class DummyAssets:
        def __init__(self, directory: Path):
            assert directory.is_dir()

        def encode(self, messages) -> ReferenceEncoding:
            assert messages[-1]["role"] == "assistant"
            return ReferenceEncoding([2, 5, 6, 106], [-100, -100, 6, 106])

    assets = tmp_path / "tokenizer-assets"
    assets.mkdir()
    for name in ASSET_SPECS:
        (assets / name).write_text("unit-test-only")
    monkeypatch.setattr(prepare, "GemmaAssets", DummyAssets)
    return assets
