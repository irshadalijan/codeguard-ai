"""Opt-in integration check for the organizer-approved Halo environment. No training."""

import argparse
import json
import subprocess
from pathlib import Path

from pydantic import TypeAdapter

from codeguard.data.io import decode_json, jsonl_rows, sha256_file
from codeguard.formatting.gemma import (
    ASSISTANT_MARKER,
    IGNORE_INDEX,
    GemmaAssets,
    ReferenceEncoding,
)
from codeguard.formatting.messages import Conversation, Message
from codeguard.schemas.dataset import Response

_CONVERSATION = TypeAdapter(Conversation)


def load_messages(path: Path, expected_sha256: str) -> list[list[Message]]:
    if sha256_file(path) != expected_sha256:
        raise ValueError("training message checksum mismatch")
    rows = []
    for number, raw in jsonl_rows(path):
        row = decode_json(raw)
        if not isinstance(row, dict) or set(row) != {"messages"}:
            raise ValueError(f"line {number}: expected one messages field")
        messages = _CONVERSATION.validate_python(row, strict=True)["messages"]
        if [message["role"] for message in messages] != ["system", "user", "assistant"]:
            raise ValueError(f"line {number}: expected system, user and assistant turns")
        Response.model_validate(decode_json(messages[-1]["content"]))
        rows.append(messages)
    return rows


def verify_runtime(
    args: argparse.Namespace,
    assets: GemmaAssets,
    conversations: list[list[Message]],
    references: list[ReferenceEncoding],
) -> str:
    installed_checkout = subprocess.check_output(
        ["git", "-C", str(args.halo_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if installed_checkout != args.halo_revision:
        raise RuntimeError("Halo checkout revision does not match the requested revision")

    import halo
    from halo.data.collators.padded import DataCollatorForCompletionOnlyLM
    from transformers import AutoTokenizer

    if not Path(halo.__file__).resolve().is_relative_to(args.halo_root.resolve()):
        raise RuntimeError("imported Halo package does not originate in the requested checkout")
    tokenizer = AutoTokenizer.from_pretrained(
        args.assets, local_files_only=True, trust_remote_code=False
    )
    tokenizer.padding_side = "right"
    collator = DataCollatorForCompletionOnlyLM(
        ASSISTANT_MARKER,
        tokenizer=tokenizer,
        eos_token_ids=frozenset(assets.generation["eos_token_id"]),
    )
    features = []
    for number, (conversation, expected) in enumerate(
        zip(conversations, references, strict=True), 1
    ):
        rendered = tokenizer.apply_chat_template(
            conversation, tokenize=False, enable_thinking=False, add_generation_prompt=False
        )
        if rendered != assets.render(conversation):
            raise RuntimeError(f"line {number}: runtime template rendering differs from reference")
        tokens = tokenizer(rendered, add_special_tokens=False)["input_ids"]
        if tokens != expected.input_ids:
            raise RuntimeError(f"line {number}: runtime token IDs differ from reference")
        features.append({"input_ids": tokens})
    labels = collator(features)["labels"].tolist()
    width = max(len(reference.labels) for reference in references)
    for number, (actual, reference) in enumerate(zip(labels, references, strict=True), 1):
        padded = reference.labels + [IGNORE_INDEX] * (width - len(reference.labels))
        if actual != padded:
            raise RuntimeError(f"line {number}: Halo padded labels differ from reference")
    return installed_checkout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--halo-root", type=Path)
    parser.add_argument("--halo-revision")
    parser.add_argument("--messages", type=Path)
    parser.add_argument("--messages-sha256")
    parser.add_argument("--expected-records", type=int)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--reference-only", action="store_true")
    args = parser.parse_args()
    if not args.reference_only and (args.halo_root is None or not args.halo_revision):
        parser.error("runtime verification requires --halo-root and --halo-revision")
    if (args.messages is None) != (args.messages_sha256 is None):
        parser.error("--messages and --messages-sha256 must be used together")
    if args.messages:
        conversations = load_messages(args.messages, args.messages_sha256)
    else:
        answer = Response(status="no_findings", findings=[]).model_dump_json()
        conversations = [
            [
                {"role": "system", "content": "Review the supplied code."},
                {"role": "user", "content": text},
                {"role": "assistant", "content": answer},
            ]
            for text in (
                "export const ready = true;",
                "export interface Status { ok: boolean; checkedAt: number }",
            )
        ]
    if not conversations or (
        args.expected_records is not None and len(conversations) != args.expected_records
    ):
        raise ValueError("training message roster does not match the expected count")
    assets = GemmaAssets(args.assets)
    references = [assets.encode(messages) for messages in conversations]
    maximum = max(len(item.input_ids) for item in references)
    if maximum > args.max_length:
        raise ValueError("training messages exceed the requested context limit")
    halo_revision = (
        None if args.reference_only else verify_runtime(args, assets, conversations, references)
    )
    print(
        json.dumps(
            {
                "halo_revision": halo_revision,
                "collator": "padded" if halo_revision else None,
                "verified": halo_revision is not None,
                "reference_verified": True,
                "records": len(references),
                "max_input_tokens": maximum,
                "min_supervised_tokens": min(item.supervised_tokens for item in references),
                "messages_sha256": args.messages_sha256,
            }
        )
    )


if __name__ == "__main__":
    main()
