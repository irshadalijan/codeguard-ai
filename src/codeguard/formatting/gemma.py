"""Pinned text assets and independent reference masks. No model loader is used."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from codeguard.data.io import decode_json, sha256_file
from codeguard.formatting.messages import Message, check_reserved

MODEL_ID = "google/gemma-4-26B-A4B-it"
REVISION = "4d7ae4984b7db7de8f8457170b3f1a419ee76d52"
ASSISTANT_MARKER = "<|turn>model\n"
TURN_END = "<turn|>"
IGNORE_INDEX = -100
MASK_PROVENANCE = "independent_reference"
ASSET_SPECS = {
    "chat_template.jinja": (
        18_683,
        "ae53464bf3be25802b3a5b37def7fd89667067d7577049b3b2d74c4d8de4c6d4",
    ),
    "generation_config.json": (
        208,
        "d4226bbe3117d2d253ba4609720ba82c6c4ce4627a9a6ae05387c78983ac03de",
    ),
    "tokenizer.json": (
        32_169_626,
        "cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f",
    ),
    "tokenizer_config.json": (
        3_082,
        "9f4fec4b1dc6ecddf8f4a92e9caea5971c0e67d81309f3f9066a2bee8c362633",
    ),
}


def fetch_assets(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for name, (size, expected_digest) in ASSET_SPECS.items():
        target = destination / name
        if target.is_file() and sha256_file(target) == expected_digest:
            continue
        url = f"https://huggingface.co/{MODEL_ID}/resolve/{REVISION}/{name}"
        with urlopen(url, timeout=40) as response:
            payload = response.read(size + 1)
        if len(payload) != size or hashlib.sha256(payload).hexdigest() != expected_digest:
            raise ValueError(f"asset failed integrity check: {name}")
        with NamedTemporaryFile(dir=destination, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(payload)
                stream.close()
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class ReferenceEncoding:
    input_ids: list[int]
    labels: list[int]

    @property
    def supervised_tokens(self) -> int:
        return sum(label != IGNORE_INDEX for label in self.labels[1:])


def reference_labels(
    rendered: str, ids: list[int], offsets: list[tuple[int, int]]
) -> ReferenceEncoding:
    starts = list(re.finditer(re.escape(ASSISTANT_MARKER), rendered))
    if len(starts) != 1 or not rendered.startswith("<bos>") or rendered.count("<bos>") != 1:
        raise ValueError("expected a single BOS and assistant header")
    start = starts[0].start()
    answer_start = starts[0].end()
    close = rendered.find(TURN_END, answer_start)
    end = close + len(TURN_END)
    if (
        close < 0
        or not rendered[answer_start:close].strip()
        or rendered[end:].strip()
        or len(ids) != len(offsets)
    ):
        raise ValueError("expected exactly one terminated final answer")

    labels = []
    for token, (left, right) in zip(ids, offsets, strict=True):
        if left < start < right or left < end < right:
            raise ValueError("token crosses a boundary of the reference loss span")
        labels.append(token if start <= left < right <= end else IGNORE_INDEX)
    if not any(answer_start <= right - 1 < close for _, right in offsets):
        raise ValueError("no token content in assistant answer")
    result = ReferenceEncoding(ids, labels)
    if not result.supervised_tokens:
        raise ValueError("empty supervised span after causal shift")
    return result


class GemmaAssets:
    def __init__(self, directory: Path):
        try:
            from jinja2.sandbox import ImmutableSandboxedEnvironment
            from tokenizers import Tokenizer
        except ModuleNotFoundError as error:
            raise ValueError("install the tokens extra for pinned Gemma assets") from error
        for name, (_, digest) in ASSET_SPECS.items():
            if sha256_file(directory / name) != digest:
                raise ValueError(f"asset does not match the pinned revision: {name}")
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
        self.template = env.from_string(
            (directory / "chat_template.jinja").read_text(encoding="utf-8")
        )
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.generation = decode_json((directory / "generation_config.json").read_bytes())

    def render(self, messages: list[Message], *, generation: bool = False) -> str:
        expected = ["system", "user"] if generation else ["system", "user", "assistant"]
        if [message["role"] for message in messages] != expected:
            raise ValueError("unexpected conversation roles")
        for message in messages:
            check_reserved(message["content"])
        return self.template.render(
            bos_token="<bos>",
            messages=messages,
            tools=None,
            enable_thinking=False,
            add_generation_prompt=generation,
        )

    def encode(self, messages: list[Message]) -> ReferenceEncoding:
        rendered = self.render(messages)
        tokens = self.tokenizer.encode(rendered, add_special_tokens=False)
        result = reference_labels(rendered, tokens.ids, tokens.offsets)
        bos = self.generation["bos_token_id"]
        closing = self.tokenizer.token_to_id(TURN_END)
        supervised = [label for label in result.labels if label != IGNORE_INDEX]
        marker = self.tokenizer.encode(ASSISTANT_MARKER, add_special_tokens=False).ids
        if (
            not tokens.ids
            or tokens.ids[0] != bos
            or tokens.ids.count(bos) != 1
            or closing not in self.generation["eos_token_id"]
            or supervised[-1] != closing
            or supervised[: len(marker)] != marker
        ):
            raise ValueError("unexpected BOS or closing turn token ID")
        return result


def summarize_lengths(lengths: list[int], *, limit: int) -> dict:
    if limit < 1:
        raise ValueError("length limit must be positive")
    ordered = sorted(lengths)
    return {
        "count": len(ordered),
        "min": ordered[0] if ordered else None,
        "max": ordered[-1] if ordered else None,
        "mean": round(sum(ordered) / len(ordered), 2) if ordered else None,
        "p50": ordered[(50 * len(ordered) - 1) // 100] if ordered else None,
        "p95": ordered[(95 * len(ordered) - 1) // 100] if ordered else None,
        "over_limit": sum(length > limit for length in ordered),
        "limit": limit,
    }
