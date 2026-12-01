"""Validate the pinned smoke reload inputs and optionally run a local-files-only adapter reload."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path

from pydantic import Field

from codeguard.data.io import decode_json, jsonl_rows, sha256_file, write_json
from codeguard.formatting.gemma import MODEL_ID, REVISION, TURN_END, GemmaAssets
from codeguard.formatting.messages import Message
from codeguard.schemas.dataset import CodeSnippet, Contract, Identifier, Response
from codeguard.smoke import ATTENTION_TARGETS

CONTEXT_LENGTH = 1024
MAX_NEW_TOKENS = 256


class ReloadRequest(Contract):
    id: Identifier
    messages: list[Message]
    reference_input_tokens: int = Field(gt=0)


def load_requests(path: Path, checksum: str, assets: GemmaAssets) -> list[ReloadRequest]:
    if sha256_file(path) != checksum:
        raise ValueError("reload request checksum mismatch")
    requests = [ReloadRequest.model_validate(decode_json(raw)) for _, raw in jsonl_rows(path)]
    ids = [request.id for request in requests]
    if len(ids) != 3 or ids != sorted(set(ids)):
        raise ValueError("expected exactly three sorted, unique smoke reload IDs")
    for request in requests:
        if [message["role"] for message in request.messages] != ["system", "user"]:
            raise ValueError(f"{request.id}: expected system and user turns only")
        user = decode_json(request.messages[1]["content"])
        if not isinstance(user, dict) or set(user) != {
            "language",
            "framework",
            "application_context",
            "snippets",
        }:
            raise ValueError(f"{request.id}: unexpected user payload fields")
        if not isinstance(user["snippets"], list) or not user["snippets"]:
            raise ValueError(f"{request.id}: expected code snippets")
        for snippet in user["snippets"]:
            CodeSnippet.model_validate(snippet)
        rendered = assets.render(request.messages, generation=True)
        size = len(assets.tokenizer.encode(rendered, add_special_tokens=False).ids)
        if size != request.reference_input_tokens or size + MAX_NEW_TOKENS > CONTEXT_LENGTH:
            raise ValueError(f"{request.id}: reload token count or context budget mismatch")
    return requests


def inspect_adapter(directory: Path, base: Path | None) -> dict[str, str]:
    config_file = directory / "adapter_config.json"
    weights = directory / "adapter_model.safetensors"
    if not config_file.is_file() or not weights.is_file() or weights.stat().st_size == 0:
        raise ValueError("expected a gathered PEFT adapter config and nonempty safetensors file")
    config = decode_json(config_file.read_bytes())
    if not isinstance(config, dict) or config.get("peft_type") != "LORA":
        raise ValueError("expected a PEFT LoRA adapter")
    targets = config.get("target_modules")
    if (
        not isinstance(targets, list)
        or not all(isinstance(target, str) for target in targets)
        or set(targets) != ATTENTION_TARGETS
        or config.get("target_parameters")
        or config.get("modules_to_save")
        or config.get("bias", "none") != "none"
        or config.get("lora_bias")
    ):
        raise ValueError("adapter config does not match the attention-only baseline")
    recorded_base = config.get("base_model_name_or_path")
    if recorded_base != MODEL_ID and (
        not isinstance(recorded_base, str) or base is None or Path(recorded_base).resolve() != base
    ):
        raise ValueError(
            "adapter config does not identify the pinned base model or matching local path"
        )
    if config.get("revision") not in (None, REVISION):
        raise ValueError("adapter base revision conflicts with the pinned tokenizer/model revision")
    return {file.name: sha256_file(file) for file in (config_file, weights)}


def verify_reload(
    args: argparse.Namespace, assets: GemmaAssets, requests: list[ReloadRequest]
) -> dict:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("this reload path requires the organizer's CUDA environment")
    base = AutoModelForImageTextToText.from_pretrained(
        args.base_snapshot,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
        dtype=torch.bfloat16,
        device_map="auto",
        attn_implementation="sdpa",
    )
    model = PeftModel.from_pretrained(
        base, args.adapter, is_trainable=False, autocast_adapter_dtype=False, local_files_only=True
    )
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(
        args.assets, local_files_only=True, trust_remote_code=False
    )
    closing_token = assets.tokenizer.token_to_id(TURN_END)
    rows = []
    with torch.inference_mode():
        for request in requests:
            inputs = tokenizer.apply_chat_template(
                request.messages,
                tokenize=True,
                add_generation_prompt=True,
                return_dict=True,
                return_tensors="pt",
                enable_thinking=False,
            )
            reference = assets.tokenizer.encode(
                assets.render(request.messages, generation=True), add_special_tokens=False
            ).ids
            if inputs["input_ids"][0].tolist() != reference:
                raise ValueError(f"{request.id}: reload input token IDs differ from the reference")
            result = model.generate(
                **inputs.to(model.device),
                do_sample=False,
                max_new_tokens=MAX_NEW_TOKENS,
                num_return_sequences=1,
                return_dict_in_generate=False,
            )
            continuation = result[0][len(reference) :].tolist()
            answer = tokenizer.decode(continuation, skip_special_tokens=True)
            try:
                Response.model_validate(decode_json(answer))
                valid = True
            except ValueError:
                valid = False
            rows.append(
                {
                    "id": request.id,
                    "generated_tokens": len(continuation),
                    "closed_turn": bool(continuation and continuation[-1] == closing_token),
                    "structured_output_valid": valid,
                    "response": answer,
                }
            )
    return {
        "verified": all(row["closed_turn"] and row["structured_output_valid"] for row in rows),
        "base_config_sha256": sha256_file(args.base_snapshot / "config.json"),
        "runtime_versions": {name: version(name) for name in ("torch", "transformers", "peft")},
        "responses": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--requests-sha256", required=True)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--base-snapshot", type=Path)
    parser.add_argument("--run-reload", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("use a fresh report path")
    if args.base_snapshot is not None:
        args.base_snapshot = args.base_snapshot.resolve()
    if args.run_reload and (
        args.base_snapshot is None
        or not (args.base_snapshot / "config.json").is_file()
        or args.adapter is None
        or args.report is None
    ):
        parser.error("--run-reload requires a local base snapshot, adapter, and report")
    assets = GemmaAssets(args.assets)
    requests = load_requests(args.requests, args.requests_sha256, assets)
    report = {
        "kind": "halo_adapter_reload_smoke",
        "model_id": MODEL_ID,
        "expected_base_revision": REVISION,
        "requests_sha256": args.requests_sha256,
        "reference_verified": True,
        "reload_attempted": args.run_reload,
        "verified": False,
        "records": len(requests),
        "max_reference_input_tokens": max(request.reference_input_tokens for request in requests),
    }
    if args.adapter is not None:
        report["adapter_file_checksums"] = inspect_adapter(args.adapter, args.base_snapshot)
    if args.run_reload:
        report.update(verify_reload(args, assets, requests))
    if args.report:
        write_json(args.report, report)
    else:
        print(json.dumps(report))
    return int(args.run_reload and not report["verified"])


if __name__ == "__main__":
    raise SystemExit(main())
