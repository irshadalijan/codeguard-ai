import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from codeguard.data.io import sha256_file, write_json, write_jsonl
from codeguard.formatting.gemma import MODEL_ID, GemmaAssets
from codeguard.formatting.messages import halo_conversation
from codeguard.smoke import verify_attention_lora_trainables

TEXT_LAYER = "base_model.model.model.language_model.layers.0"
QUERY = f"{TEXT_LAYER}.self_attn.q_proj"


@dataclass
class StubParameter:
    requires_grad: bool
    size: int = 16

    def numel(self) -> int:
        return self.size


@pytest.fixture
def attention_inventory() -> list[tuple[str, StubParameter]]:
    return [
        (f"{QUERY}.lora_A.default.weight", StubParameter(True, 16)),
        (f"{QUERY}.lora_B.default.weight", StubParameter(True, 32)),
        (f"{QUERY}.base_layer.weight", StubParameter(False)),
        (f"{TEXT_LAYER}.router.proj.weight", StubParameter(False)),
        (f"{TEXT_LAYER}.experts.gate_up_proj", StubParameter(False)),
        (
            "base_model.model.model.vision_tower.layers.0.self_attn.q_proj.weight",
            StubParameter(False),
        ),
    ]


def test_trainable_inventory_accepts_language_lora_and_records_counts(
    attention_inventory, tmp_path
):
    report = tmp_path / "rank-0.json"
    verify_attention_lora_trainables(reversed(attention_inventory), report=report)
    audit = json.loads(report.read_text())
    assert audit["verified"]
    assert audit["trainable_tensors"] == {
        f"{QUERY}.lora_A.default.weight": 16,
        f"{QUERY}.lora_B.default.weight": 32,
    }
    assert audit["trainable_elements_as_reported"] == 48
    assert audit["frozen_tensor_count"] == 4


@pytest.mark.parametrize(
    "name",
    [
        f"{QUERY}.base_layer.weight",
        f"{TEXT_LAYER}.router.proj.weight",
        f"{TEXT_LAYER}.experts.gate_up_proj",
        f"{TEXT_LAYER}.mlp.gate_proj.lora_A.default.weight",
        "base_model.model.model.vision_tower.layers.0.self_attn.q_proj.lora_A.default.weight",
        "base_model.model.model.audio_tower.layers.0.self_attn.q_proj.lora_B.default.weight",
    ],
)
def test_trainable_inventory_rejects_out_of_scope_tensor(name, attention_inventory, tmp_path):
    report = tmp_path / "rank-0.json"
    parameters = [(other, param) for other, param in attention_inventory if other != name]
    with pytest.raises(RuntimeError, match="check failed"):
        verify_attention_lora_trainables([*parameters, (name, StubParameter(True))], report=report)
    audit = json.loads(report.read_text())
    assert not audit["verified"]
    assert audit["violations"] == [f"unexpected trainable parameter: {name}"]


@pytest.mark.parametrize(
    ("selection", "violation"),
    [
        (slice(2, None), "no trainable language-attention LoRA factors"),
        (slice(1, None), f"incomplete trainable LoRA pair: {QUERY} (default)"),
        (slice(None, 2), "no frozen parameters in the model inventory"),
    ],
)
def test_trainable_inventory_rejects_incomplete_inventory(
    selection, violation, attention_inventory, tmp_path
):
    report = tmp_path / "rank-0.json"
    with pytest.raises(RuntimeError, match="check failed"):
        verify_attention_lora_trainables(attention_inventory[selection], report=report)
    assert violation in json.loads(report.read_text())["violations"]


@pytest.fixture(scope="module")
def assets_path() -> Path:
    path = os.environ.get("CODEGUARD_GEMMA_ASSETS")
    if path is None:
        pytest.skip("pinned Gemma assets are required for smoke CLI checks")
    return Path(path)


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, f"scripts/{name}.py", *args], capture_output=True, text=True
    )


def test_frozen_training_preview_rejects_changed_bytes_and_over_budget(
    sample, assets_path, tmp_path
):
    messages = tmp_path / "train.jsonl"
    write_jsonl(messages, [halo_conversation(sample)])
    args = [
        "--assets",
        str(assets_path),
        "--messages",
        str(messages),
        "--messages-sha256",
        sha256_file(messages),
        "--expected-records",
        "1",
        "--reference-only",
    ]
    result = run_script("verify_halo_collator", *args)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["records"] == 1 and report["min_supervised_tokens"] > 0
    assert report["reference_verified"] and not report["verified"]

    capped = run_script("verify_halo_collator", *args, "--max-length", "1")
    assert capped.returncode != 0 and "exceed the requested context limit" in capped.stderr
    with messages.open("ab") as stream:
        stream.write(b"\n")
    changed = run_script("verify_halo_collator", *args)
    assert changed.returncode != 0 and "checksum mismatch" in changed.stderr


def test_smoke_reload_reference_rejects_gold_and_out_of_scope_adapter(
    sample, assets_path, tmp_path
):
    assets = GemmaAssets(assets_path)
    training = halo_conversation(sample)["messages"]
    messages = training[:-1]
    rendered = assets.render(messages, generation=True)
    length = len(assets.tokenizer.encode(rendered, add_special_tokens=False).ids)
    rows = [
        {"id": f"case-{index}", "messages": messages, "reference_input_tokens": length}
        for index in range(3)
    ]
    requests = tmp_path / "requests.jsonl"
    write_jsonl(requests, rows)
    args = ["--assets", str(assets_path), "--requests", str(requests), "--requests-sha256"]
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    config = {
        "peft_type": "LORA",
        "base_model_name_or_path": MODEL_ID,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
    }
    write_json(adapter / "adapter_config.json", config)
    (adapter / "adapter_model.safetensors").write_bytes(b"metadata-check fixture only")
    result = run_script(
        "verify_halo_smoke_reload", *args, sha256_file(requests), "--adapter", str(adapter)
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["reference_verified"] and not report["reload_attempted"]
    assert report["adapter_file_checksums"]["adapter_model.safetensors"] == sha256_file(
        adapter / "adapter_model.safetensors"
    )

    write_json(adapter / "adapter_config.json", {**config, "target_parameters": ["experts"]})
    wrong = run_script(
        "verify_halo_smoke_reload", *args, sha256_file(requests), "--adapter", str(adapter)
    )
    assert wrong.returncode != 0 and "attention-only baseline" in wrong.stderr

    rows[0]["messages"] = training
    write_jsonl(requests, rows)
    gold = run_script("verify_halo_smoke_reload", *args, sha256_file(requests))
    assert gold.returncode != 0 and "system and user turns only" in gold.stderr
