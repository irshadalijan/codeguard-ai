"""Pre-step checks for the Gemma 4 26B attention-only LoRA smoke run."""

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from codeguard.data.io import write_json

ATTENTION_TARGETS = frozenset({"q_proj", "k_proj", "v_proj", "o_proj"})
_ATTENTION_LORA = re.compile(
    r"(?P<projection>(?:(?:module|base_model|model|_orig_mod|_fsdp_wrapped_module)\.)*"
    r"language_model\.layers\.[0-9]+\.self_attn\.[a-z_]+)\."
    r"(?P<factor>lora_A|lora_B)\.(?P<adapter>[^.]+)\.weight"
)


class NamedParameter(Protocol):
    @property
    def requires_grad(self) -> bool: ...

    def numel(self) -> int: ...


def verify_attention_lora_trainables(
    parameters: Iterable[tuple[str, NamedParameter]], *, report: Path
) -> None:
    """Record a complete model inventory's trainable subset and raise on invalid scope."""
    trainable: dict[str, int] = {}
    frozen_tensors = 0
    seen: set[str] = set()
    factors: dict[tuple[str, str], set[str]] = {}
    violations = []
    for name, parameter in parameters:
        if name in seen:
            violations.append(f"duplicate parameter name: {name}")
        seen.add(name)
        if not parameter.requires_grad:
            frozen_tensors += 1
            continue
        size = parameter.numel()
        trainable[name] = size
        match = _ATTENTION_LORA.fullmatch(name)
        if match is None or match["projection"].rsplit(".", 1)[-1] not in ATTENTION_TARGETS:
            violations.append(f"unexpected trainable parameter: {name}")
        elif size <= 0:
            violations.append(f"empty trainable parameter: {name}")
        else:
            key = (match["projection"], match["adapter"])
            factors.setdefault(key, set()).add(match["factor"])
    if not frozen_tensors:
        violations.append("no frozen parameters in the model inventory")
    if not factors:
        violations.append("no trainable language-attention LoRA factors")
    for (projection, adapter), observed in factors.items():
        if observed != {"lora_A", "lora_B"}:
            violations.append(f"incomplete trainable LoRA pair: {projection} ({adapter})")

    write_json(
        report,
        {
            "verified": not violations,
            "frozen_tensor_count": frozen_tensors,
            "trainable_tensors": trainable,
            "trainable_tensor_count": len(trainable),
            "trainable_elements_as_reported": sum(trainable.values()),
            "violations": sorted(violations),
        },
    )
    if violations:
        raise RuntimeError(f"attention-only LoRA trainable check failed; see {report}")
