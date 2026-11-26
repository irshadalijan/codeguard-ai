"""Opt-in integration check for the organizer-approved Halo environment. No training."""

import argparse
import json
import subprocess
from pathlib import Path

from codeguard.formatting.gemma import ASSISTANT_MARKER, IGNORE_INDEX, GemmaAssets
from codeguard.formatting.messages import Message
from codeguard.schemas.dataset import Response


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--halo-root", type=Path, required=True)
    parser.add_argument("--halo-revision", required=True)
    args = parser.parse_args()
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
    assets = GemmaAssets(args.assets)
    tokenizer = AutoTokenizer.from_pretrained(
        args.assets, local_files_only=True, trust_remote_code=False
    )
    tokenizer.padding_side = "right"
    collator = DataCollatorForCompletionOnlyLM(
        ASSISTANT_MARKER,
        tokenizer=tokenizer,
        eos_token_ids=frozenset(assets.generation["eos_token_id"]),
    )
    texts = (
        "export const ready = true;",
        "export interface Status { ok: boolean; checkedAt: number }",
    )
    features = []
    references = []
    for text in texts:
        conversation: list[Message] = [
            {"role": "system", "content": "Review the supplied code."},
            {"role": "user", "content": text},
            {
                "role": "assistant",
                "content": Response(status="no_findings", findings=[]).model_dump_json(),
            },
        ]
        expected = assets.encode(conversation)
        rendered = tokenizer.apply_chat_template(conversation, tokenize=False)
        if rendered != assets.render(conversation):
            raise RuntimeError("official tokenizer template rendering differs from local rendering")
        tokens = tokenizer(rendered, add_special_tokens=False)["input_ids"]
        if tokens != expected.input_ids:
            raise RuntimeError("token IDs differ from the independent calculation")
        features.append({"input_ids": tokens})
        references.append(expected)
    labels = collator(features)["labels"].tolist()
    for actual, reference in zip(labels, references, strict=True):
        padded = reference.labels + [IGNORE_INDEX] * (len(actual) - len(reference.labels))
        if actual != padded:
            raise RuntimeError("actual Halo padded labels differ from independent labels")
    print(json.dumps({"halo_revision": installed_checkout, "collator": "padded", "verified": True}))


if __name__ == "__main__":
    main()
