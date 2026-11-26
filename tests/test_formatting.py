import json
import os
from pathlib import Path

import pytest

from codeguard.formatting.gemma import ASSISTANT_MARKER, GemmaAssets, reference_labels
from codeguard.formatting.messages import ReservedControl, check_reserved, halo_conversation
from codeguard.schemas.dataset import Record


def test_conversation_has_json_and_no_label_metadata_in_user(sample: Record) -> None:
    messages = halo_conversation(sample)["messages"]
    assert [message["role"] for message in messages] == ["system", "user", "assistant"]
    assert "ground_truth" not in json.loads(messages[1]["content"])
    assert "fixture_family_id" not in json.loads(messages[1]["content"])
    assert json.loads(messages[-1]["content"])["status"] == "findings"


@pytest.mark.parametrize("marker", ["<|turn>", "<bos>", "<turn|>", '<|"|>', "<|image|>", "<pad>"])
def test_blocks_reserved_markers(marker: str) -> None:
    with pytest.raises(ReservedControl):
        check_reserved({"code": ["x" + marker]})


def test_reference_masks_exact_span_including_header_and_stop() -> None:
    prompt = "<bos><|turn>system\nHello<turn|>\n<|turn>user\nCode<turn|>\n"
    span = ASSISTANT_MARKER + '{"status":"no_findings"}<turn|>'
    text = prompt + span + "\n"
    ids = list(range(len(text)))
    offsets = [(index, index + 1) for index in ids]
    result = reference_labels(text, ids, offsets)
    assert result.labels == [-100] * len(prompt) + ids[len(prompt) : -1] + [-100]
    assert result.supervised_tokens == len(span)


@pytest.mark.parametrize(
    "text",
    [
        "<bos><bos><|turn>model\nvalid<turn|>",
        "<bos><|turn>model\n<turn|>",
        "<bos><|turn>model\nvalid",
    ],
)
def test_malformed_reference_span(text: str) -> None:
    with pytest.raises(ValueError):
        reference_labels(text, list(range(len(text))), [(i, i + 1) for i in range(len(text))])


def test_official_pinned_gemma_assets(sample: Record) -> None:
    path = os.environ.get("CODEGUARD_GEMMA_ASSETS")
    if not path:
        pytest.skip("official tokenizer assets not requested")
    assets = GemmaAssets(Path(path))
    messages = halo_conversation(sample)["messages"]
    rendered = assets.render(messages)
    assert rendered.count("<bos>") == 1
    assert rendered.count("<turn|>") == 3
    assert rendered.endswith("<turn|>\n")
    assert ASSISTANT_MARKER in assets.render(messages[:-1], generation=True)
    encoded = assets.encode(messages)
    assert 0 < encoded.supervised_tokens < len(encoded.input_ids)
    assert encoded.labels[0] == -100
    assert next(label for label in reversed(encoded.labels) if label != -100) == 106
