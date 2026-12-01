"""Verify comparability of sealed development inference runs before reporting scores."""

from pathlib import Path

from pydantic import ValidationError

from codeguard.data.frozen_splits import FrozenSplit
from codeguard.data.io import sha256_json
from codeguard.data.validation import Audit
from codeguard.evaluation.orchestration import measured_inputs
from codeguard.schemas.inference import Prompt


def verify_development_comparison(
    audit: Audit,
    frozen: FrozenSplit,
    split_sha256: str,
    directories: tuple[Path, Path, Path],
    *,
    baseline_prompt: Prompt,
    task_prompt: Prompt,
) -> dict:
    if baseline_prompt.system == task_prompt.system:
        raise ValueError("baseline and task prompt content must differ")

    runs = {}
    arm_reports = {}
    for arm, directory in zip(("A", "B", "C"), directories, strict=True):
        try:
            rows, predictions, measured = measured_inputs(directory, audit, frozen, split_sha256)
        except ValidationError:
            raise  # Preserve the CLI's schema error handling, which omits invalid inputs.
        except (OSError, ValueError) as error:
            raise ValueError(f"arm {arm}: {error}") from error
        runs[arm] = measured.run
        arm_reports[arm] = {
            "identity": measured.run.identity.model_dump(mode="json"),
            "prompt_sha256": measured.run.prompt_sha256,
            "run_sha256": measured.seal.run_sha256,
            "predictions_sha256": measured.seal.predictions_sha256,
            "prediction_count": len(predictions),
            "request_error_count": len(rows) - len(predictions),
        }

    a, b, c = runs["A"], runs["B"], runs["C"]
    if any(run.view != "full" for run in (a, b, c)):
        raise ValueError("primary comparison requires the full view for all arms")
    if a.prompt != baseline_prompt:
        raise ValueError("arm A does not use the pinned baseline prompt")
    if b.prompt != task_prompt or c.prompt != task_prompt or b.roster != c.roster:
        raise ValueError("arms B and C must use the pinned task prompt and identical requests")
    if a.settings != b.settings or b.settings != c.settings or a.settings.decoding["do_sample"]:
        raise ValueError("comparison arms must use identical deterministic generation settings")

    matched_identity = {
        "model_id",
        "model_revision",
        "tokenizer_revision",
        "engine",
        "engine_version",
    }
    identity = a.identity.model_dump(include=matched_identity)
    if any(run.identity.model_dump(include=matched_identity) != identity for run in (b, c)):
        raise ValueError(
            "comparison arms must share the base revision, tokenizer and engine identity"
        )
    if (
        a.identity.adapter_id is not None
        or b.identity.adapter_id is not None
        or c.identity.adapter_id is None
    ):
        raise ValueError("arms A and B require the original base, and arm C requires an adapter")
    if a.identity.checkpoint_sha256 != b.identity.checkpoint_sha256:
        raise ValueError("arms A and B must use the same base checkpoint hash")

    ids = [entry.id for entry in a.roster]
    return {
        "kind": "development_comparison_provenance",
        "status": "verified",
        "dataset_sha256": a.dataset_sha256,
        "split_sha256": a.split_sha256,
        "record_count": len(ids),
        "roster_sha256": sha256_json(ids),
        "settings": a.settings.model_dump(mode="json"),
        "arms": arm_reports,
    }
