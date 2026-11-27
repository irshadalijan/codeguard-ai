"""Deterministic request planning, resumable execution and verified run loading."""

import hashlib
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from typing import Protocol

from pydantic import TypeAdapter

from codeguard.data.frozen_splits import FrozenSplit, resolve_frozen
from codeguard.data.io import (
    canonical_json,
    decode_json,
    sha256_file,
    sha256_json,
    write_json,
    write_jsonl,
)
from codeguard.data.qualification import qualify_families
from codeguard.data.validation import Audit
from codeguard.formatting.messages import Message, check_reserved
from codeguard.schemas.dataset import Identifier, Record
from codeguard.schemas.inference import (
    GenerationSettings,
    InferenceIdentity,
    InferenceRun,
    InferenceSeal,
    InputView,
    MeasuredInference,
    Outcome,
    Prompt,
    RequestDigest,
)

_OUTCOMES = TypeAdapter(dict[Identifier, Outcome])


class GenerationProvider(Protocol):
    identity: InferenceIdentity

    def count_input_tokens(self, messages: list[Message]) -> int: ...
    def generate(
        self, record_id: str, messages: list[Message], settings: GenerationSettings
    ) -> str: ...


def generation_messages(row: Record, prompt: Prompt, view: InputView) -> list[Message]:
    public: dict = {"language": row.language, "framework": row.framework}
    if view in ("full", "context-only"):
        public["application_context"] = row.application_context
    if view in ("full", "code-only"):
        public["snippets"] = [snippet.model_dump(mode="json") for snippet in row.snippets]
    check_reserved((prompt.system, public))
    return [
        {"role": "system", "content": prompt.system},
        {"role": "user", "content": canonical_json(public)},
    ]


def plan_development_run(
    audit: Audit,
    frozen: FrozenSplit,
    split_sha256: str,
    *,
    prompt: Prompt,
    view: InputView,
    settings: GenerationSettings,
    identity: InferenceIdentity,
) -> tuple[InferenceRun, dict[str, list[Message]]]:
    assigned = resolve_frozen(audit, frozen)
    eligible = {row.id for row in qualify_families(audit.records).records}
    requests = {
        row.id: generation_messages(row, prompt, view)
        for row in assigned["dev"]
        if row.id in eligible
    }
    run = InferenceRun(
        dataset_sha256=audit.checksum,
        split_sha256=split_sha256,
        split_version=frozen.split_version,
        split="dev",
        view=view,
        prompt=prompt,
        prompt_sha256=prompt.digest,
        settings=settings,
        identity=identity,
        roster=[
            RequestDigest(id=key, messages_sha256=sha256_json(messages))
            for key, messages in requests.items()
        ],
    )
    return run, requests


def _path(directory: Path, name: str) -> Path:
    result = directory / name
    if directory.is_symlink() or result.is_symlink():
        raise ValueError("inference artifacts cannot be symlinks")
    return result


@contextmanager
def _locked(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    with _path(directory, ".lock").open("a") as stream:
        try:
            flock(stream, LOCK_EX | LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("inference directory is already in use") from exc
        yield


def _execute(
    provider: GenerationProvider, key: str, messages: list[Message], settings: GenerationSettings
) -> Outcome:
    try:
        tokens = provider.count_input_tokens(messages)
        if type(tokens) is not int or tokens < 0:
            raise ValueError("invalid provider token count")
        if tokens + settings.max_output_tokens > settings.context_length:
            return Outcome(error="context_budget", input_tokens=tokens)
        response = provider.generate(key, messages, settings)
        return Outcome(response=response, input_tokens=tokens)
    except Exception as exc:
        # Persist the exception class only. Provider messages may contain inputs or credentials.
        return Outcome(error="provider_error", error_type=type(exc).__name__)


def _rows(outcomes: dict[str, Outcome]) -> tuple[list[dict], list[dict]]:
    predictions, errors = [], []
    for key, item in sorted(outcomes.items()):
        if item.response is not None:
            predictions.append({"id": key, "response": item.response})
        else:
            errors.append({"id": key, **item.model_dump(mode="json", exclude_none=True)})
    return predictions, errors


def run_inference(
    run: InferenceRun,
    requests: dict[str, list[Message]],
    provider: GenerationProvider,
    directory: Path,
    *,
    retry_errors: bool = False,
) -> InferenceSeal:
    expected = [
        RequestDigest(id=key, messages_sha256=sha256_json(messages))
        for key, messages in sorted(requests.items())
    ]
    if run.roster != expected or run.identity != provider.identity:
        raise ValueError("provider or requests do not match the frozen inference run")
    for messages in requests.values():
        if [message["role"] for message in messages] != ["system", "user"]:
            raise ValueError("inference requests must contain only the system and user turns")
        check_reserved(messages)
    with _locked(directory):
        definition = _path(directory, "run.json")
        state = _path(directory, "outcomes.json")
        completion = _path(directory, "completion.json")
        predictions = _path(directory, "predictions.jsonl")
        errors = _path(directory, "errors.jsonl")
        if definition.exists():
            if InferenceRun.model_validate(decode_json(definition.read_bytes())) != run:
                raise ValueError("resume requires the same frozen inference run")
        else:
            if any(path.exists() for path in (state, completion, predictions, errors)):
                raise ValueError("inference run definition is missing")
            write_json(definition, run.model_dump(mode="json"))
        outcomes = (
            _OUTCOMES.validate_python(decode_json(state.read_bytes())) if state.exists() else {}
        )
        if outcomes.keys() - requests.keys():
            raise ValueError("stored outcomes are outside the request roster")
        # Refuse silent tampering of a sealed run before reusing its outcomes.
        if completion.exists():
            _, _, sealed = load_completed(directory)
            if not retry_errors:
                return sealed
            completion.unlink()
        for key in sorted(requests):
            if key in outcomes and (not retry_errors or outcomes[key].error is None):
                continue
            outcomes[key] = _execute(provider, key, requests[key], run.settings)
            write_json(
                state, {name: item.model_dump(mode="json") for name, item in outcomes.items()}
            )
        success_rows, error_rows = _rows(outcomes)
        write_jsonl(predictions, success_rows)
        write_jsonl(errors, error_rows)
        seal = InferenceSeal(
            run_sha256=sha256_file(definition),
            outcomes_sha256=sha256_file(state),
            predictions_sha256=sha256_file(predictions),
            errors_sha256=sha256_file(errors),
        )
        write_json(completion, seal.model_dump(mode="json"))
        return seal


def load_completed(directory: Path) -> tuple[InferenceRun, dict[str, str], InferenceSeal]:
    seal = InferenceSeal.model_validate(
        decode_json(_path(directory, "completion.json").read_bytes())
    )
    contents = {}
    for key, filename in {
        "run": "run.json",
        "outcomes": "outcomes.json",
        "predictions": "predictions.jsonl",
        "errors": "errors.jsonl",
    }.items():
        data = _path(directory, filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != getattr(seal, f"{key}_sha256"):
            raise ValueError(f"inference artifact checksum mismatch: {filename}")
        contents[key] = data
    run = InferenceRun.model_validate(decode_json(contents["run"]))
    outcomes = _OUTCOMES.validate_python(decode_json(contents["outcomes"]))
    if set(outcomes) != {entry.id for entry in run.roster}:
        raise ValueError("sealed outcomes must account for every requested record")
    successes, errors = _rows(outcomes)
    for key, rows in (("predictions", successes), ("errors", errors)):
        expected = "".join(canonical_json(row) + "\n" for row in rows).encode("utf-8")
        if contents[key] != expected:
            raise ValueError(f"sealed {key} do not correspond to request outcomes")
    return run, {row["id"]: row["response"] for row in successes}, seal


def measured_inputs(
    directory: Path, audit: Audit, frozen: FrozenSplit, split_sha256: str
) -> tuple[list[Record], dict[str, str], MeasuredInference]:
    run, predictions, seal = load_completed(directory)
    evidence = MeasuredInference(run=run, seal=seal)
    expected, _ = plan_development_run(
        audit,
        frozen,
        split_sha256,
        prompt=run.prompt,
        view=run.view,
        settings=run.settings,
        identity=run.identity,
    )
    if expected != run or not predictions:
        raise ValueError(
            "measured run requires the exact frozen roster and some completed responses"
        )
    ids = {entry.id for entry in run.roster}
    return [row for row in audit.records if row.id in ids], predictions, evidence
