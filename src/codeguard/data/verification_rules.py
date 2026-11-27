"""Closed, versioned static rules. Core fixtures are inspected as text only."""

import re

from codeguard.data.io import sha256_json
from codeguard.schemas.dataset import Evidence, Finding, Record, Response
from codeguard.schemas.verification import CheckEvidence

RULE = "published-integer-slot-membership"
VERSION = "1"
SCOPE = "src/bookmobile/arrival-slot.ts"
CONTEXT = (
    "An arrival slot is one of the values stored in the published timetable. "
    "The DTO has already been parsed as an integer. Review copies load a tiny static timetable."
)
COMPANION_SHA256 = "ac3e34d3c895f20b7b18752d654ecb1c61a01b9bc60b7ebede83d3692b1449e8"

_DECLARATION = r"const published = \[([0-9]+(?:, [0-9]+)*)\] as const;"
_FUNCTION = (
    r"\n\nexport function publishedArrival\(minutes: number\) \{\n"
    r"  return (.+);\n\}"
)
_RANGE = "minutes >= published[0] && minutes <= published.at(-1)!"
_MEMBER = "published.some((slot) => slot === minutes)"


def timetable_contract_consistent(siblings: list[Record]) -> bool:
    """Require the same timetable declaration in each supported sibling."""
    return len(
        {
            snippet.code.splitlines()[0]
            for row in siblings
            for snippet in row.snippets
            if snippet.path == SCOPE
        }
    ) == 1 and all(any(snippet.path == SCOPE for snippet in row.snippets) for row in siblings)


def verify_slot_membership(row: Record) -> CheckEvidence | None:
    """Derive the answer for a deliberately bounded integer-membership predicate."""
    if row.fixture_family_id != "bookmobile-stops":
        return None

    def receipt(status, detail):
        return CheckEvidence(check=RULE, version=VERSION, status=status, detail=detail)

    snippets = {snippet.path: snippet for snippet in row.snippets}
    companion = snippets.get("src/bookmobile/route-review.ts")
    code = snippets.get(SCOPE)
    if (
        row.source_project_id != "synthetic-bookmobile-stops"
        or row.provenance_type != "synthetic"
        or row.language != "typescript"
        or row.framework != "nestjs"
        or row.security_category != "input_validation"
        or row.application_context != CONTEXT
        or code is None
        or companion is None
        or len(snippets) != 2
        or sha256_json(companion.model_dump(mode="json")) != COMPANION_SHA256
    ):
        return receipt("not_applicable", "The full scoped integer DTO contract did not match.")
    matched = re.fullmatch(_DECLARATION + "(?:" + _FUNCTION + ")?", code.code)
    if matched is None:
        return receipt("not_applicable", "The predicate is outside the supported static syntax.")
    slot_text, predicate = matched.groups()
    raw_slots = slot_text.split(", ")
    if len(raw_slots) > 32 or any(
        not 1 <= len(slot) <= 4 or slot.startswith("0") for slot in raw_slots
    ):
        return receipt("not_applicable", "Timetable constants are outside the supported syntax.")
    slots = [int(piece) for piece in raw_slots]
    if slots != sorted(set(slots)) or not any(
        b - a > 1 for a, b in zip(slots, slots[1:], strict=False)
    ):
        return receipt("not_applicable", "Expected an ordered timetable with a gap between slots.")

    if predicate == _RANGE:
        line = code.start_line + 3
        expected = Response(
            status="findings",
            findings=[
                Finding(
                    category="input_validation",
                    severity="low",
                    cwe=None,
                    evidence=Evidence(path=SCOPE, start_line=line, end_line=line),
                    explanation="The validation accepts time slots between published arrivals rather than membership in the eligible slots.",
                    remediation="Validate membership in the published arrival list.",
                )
            ],
        )
        reasoning = "The interval contains an integer absent from the timetable; evidence anchors the return."
    elif predicate == _MEMBER:
        expected = Response(status="no_findings", findings=[])
        reasoning = (
            "The predicate tests equality against every published value in the supplied list."
        )
    elif predicate is None:
        expected = Response(
            status="insufficient_context",
            findings=[],
            missing_context=[
                "The implementation of publishedArrival in src/bookmobile/arrival-slot.ts, including its decision for arrival window selection."
            ],
        )
        reasoning = (
            "The timetable and call site are supplied, while the deciding predicate is omitted."
        )
    else:
        return receipt(
            "not_applicable", "The return expression is outside the covered predicate forms."
        )
    if row.ground_truth != expected:
        return receipt(
            "fail",
            "The derived scoped label, evidence or defensive guidance differs from the record.",
        )
    return receipt("pass", reasoning)
