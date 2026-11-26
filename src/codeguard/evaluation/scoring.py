"""Deterministic scoring independent of the generation engine."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random

from codeguard.data.io import decode_json
from codeguard.evaluation.providers import InferenceProvider
from codeguard.formatting.messages import halo_conversation
from codeguard.schemas.dataset import (
    CATEGORIES,
    STATUSES,
    Evidence,
    Finding,
    Record,
    Response,
    finding_key,
)


@dataclass(frozen=True)
class Outcome:
    gold: Record
    predicted: Response | None
    state: str
    counts: Counter[str]

    @property
    def correct(self) -> bool:
        return (
            self.predicted is not None
            and self.predicted.status == self.gold.ground_truth.status
            and not (self.counts["fp"] or self.counts["fn"])
        )


def _overlap(gold: Finding, prediction: Finding) -> int:
    a, b = gold.evidence, prediction.evidence
    if gold.category != prediction.category or a.path != b.path:
        return 0
    return max(0, min(a.end_line, b.end_line) - max(a.start_line, b.start_line) + 1)


def _span_length(place: Evidence) -> int:
    return place.end_line - place.start_line + 1


def _grounded(gold: Finding, prediction: Finding) -> bool:
    overlap = _overlap(gold, prediction)
    expected = _span_length(gold.evidence)
    proposed = _span_length(prediction.evidence)
    return (
        overlap * 5 >= proposed * 3
        and overlap * 5 >= expected * 4
        and overlap * 2 >= expected + proposed - overlap
    )


def _match(
    gold: list[Finding], predicted: list[Finding], *, strict: bool = False
) -> list[tuple[Finding, Finding]]:
    """One-to-one maximum cardinality, with deterministic neighbor ordering."""
    targets: dict[int, int] = {}
    choices = []
    for expected in gold:
        candidates = [
            index
            for index, item in enumerate(predicted)
            if (_grounded(expected, item) if strict else _overlap(expected, item))
        ]
        candidates.sort(
            key=lambda index: (
                finding_key(expected) != finding_key(predicted[index]),
                -_overlap(expected, predicted[index]),
                finding_key(predicted[index]),
            )
        )
        choices.append(candidates)

    def assign(index: int, visited: set[int]) -> bool:
        for candidate in choices[index]:
            if candidate in visited:
                continue
            visited.add(candidate)
            if candidate not in targets or assign(targets[candidate], visited):
                targets[candidate] = index
                return True
        return False

    for index in range(len(gold)):
        assign(index, set())
    return [(gold[index], predicted[candidate]) for candidate, index in sorted(targets.items())]


def score_record(record: Record, raw: str | None) -> Outcome:
    prediction = None
    state = "missing"
    if raw is not None:
        try:
            prediction = Response.model_validate(decode_json(raw))
        except (ValueError, RecursionError):
            state = "invalid"
        else:
            state = prediction.status

    gold = record.ground_truth
    candidate = prediction.findings if prediction is not None else []
    spans = {item.path: (item.start_line, item.end_line) for item in record.snippets}
    unique = {}
    unsupported = 0
    for finding in candidate:
        place = finding.evidence
        span = spans.get(place.path)
        if span is None or not (span[0] <= place.start_line <= place.end_line <= span[1]):
            unsupported += 1
        unique.setdefault(finding_key(finding), finding)
    supported = [
        item
        for item in unique.values()
        if item.evidence.path in spans
        and spans[item.evidence.path][0] <= item.evidence.start_line
        and item.evidence.end_line <= spans[item.evidence.path][1]
    ]
    ordered_gold = sorted(gold.findings, key=finding_key)
    ordered_pred = sorted(supported, key=finding_key)
    matched = _match(ordered_gold, ordered_pred)
    grounded = _match(ordered_gold, ordered_pred, strict=True)
    counts: Counter[str] = Counter(
        tp=len(matched),
        fp=len(candidate) - len(matched),
        fn=len(gold.findings) - len(matched),
        grounded_tp=len(grounded),
        grounded_fp=len(candidate) - len(grounded),
        grounded_fn=len(gold.findings) - len(grounded),
        grounded_case_success=int(
            state == gold.status and len(grounded) == len(candidate) == len(gold.findings)
        ),
        evidence_overlap_lines=sum(_overlap(a, b) for a, b in matched),
        evidence_predicted_lines=sum(_span_length(item.evidence) for item in candidate),
        evidence_gold_lines=sum(_span_length(item.evidence) for item in gold.findings),
        duplicate_findings=len(candidate) - len(unique),
        unsupported_evidence=unsupported,
        exact_evidence=sum(a.evidence == b.evidence for a, b in matched),
        correct_severity=sum(a.severity == b.severity for a, b in matched),
        missing=int(state == "missing"),
        invalid=int(state == "invalid"),
        valid=int(prediction is not None),
        clean=int(gold.status == "no_findings"),
        clean_fp=int(gold.status == "no_findings" and state == "findings"),
        clean_failures=int(gold.status == "no_findings" and state != "no_findings"),
        answerable=int(gold.status != "insufficient_context"),
        answerable_abstentions=int(
            gold.status != "insufficient_context" and state == "insufficient_context"
        ),
        category_total=int(gold.status == "findings"),
        category_correct=int(
            gold.status == "findings"
            and {item.category for item in gold.findings} == {item.category for item in candidate}
        ),
        abstain_tp=int(gold.status == "insufficient_context" and state == "insufficient_context"),
        abstain_fp=int(gold.status != "insufficient_context" and state == "insufficient_context"),
        abstain_fn=int(gold.status == "insufficient_context" and state != "insufficient_context"),
        status_correct=int(gold.status == state),
        samples=1,
    )
    return Outcome(record, prediction, state, counts)


def _fraction(numerator: int, denominator: int) -> dict[str, int | float | None]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": numerator / denominator if denominator else None,
    }


def _rates(counts: Counter[str]) -> dict:
    tp, fp, fn = (counts[name] for name in ("tp", "fp", "fn"))
    ap, afp, afn = (counts[name] for name in ("abstain_tp", "abstain_fp", "abstain_fn"))
    return {
        "finding_precision": _fraction(tp, tp + fp),
        "finding_recall": _fraction(tp, tp + fn),
        "finding_f1": _fraction(2 * tp, 2 * tp + fp + fn),
        "clean_false_positive_rate": _fraction(counts["clean_fp"], counts["clean"]),
        "vulnerability_category_accuracy": _fraction(
            counts["category_correct"], counts["category_total"]
        ),
        "evidence_location_accuracy": _fraction(counts["exact_evidence"], tp),
        "structured_output_validity": _fraction(counts["valid"], counts["samples"]),
        "insufficient_context_precision": _fraction(ap, ap + afp),
        "insufficient_context_recall": _fraction(ap, ap + afn),
        "insufficient_context_f1": _fraction(2 * ap, 2 * ap + afp + afn),
        "severity_accuracy": _fraction(counts["correct_severity"], tp),
        "status_accuracy": _fraction(counts["status_correct"], counts["samples"]),
    }


def _grounding_rates(counts: Counter[str]) -> dict:
    tp, fp, fn = (counts[name] for name in ("grounded_tp", "grounded_fp", "grounded_fn"))
    shared, predicted, gold = (
        counts[name]
        for name in ("evidence_overlap_lines", "evidence_predicted_lines", "evidence_gold_lines")
    )
    return {
        "strict_grounded_finding_precision": _fraction(tp, tp + fp),
        "strict_grounded_finding_recall": _fraction(tp, tp + fn),
        "strict_grounded_finding_f1": _fraction(2 * tp, 2 * tp + fp + fn),
        "evidence_span_precision": _fraction(shared, predicted),
        "evidence_span_recall": _fraction(shared, gold),
        "evidence_span_iou": _fraction(shared, predicted + gold - shared),
        "clean_failure_rate": _fraction(counts["clean_failures"], counts["clean"]),
        "answerable_abstention_rate": _fraction(
            counts["answerable_abstentions"], counts["answerable"]
        ),
        "grounded_case_success_rate": _fraction(counts["grounded_case_success"], counts["samples"]),
    }


def _summarize(rows: list[Outcome]) -> dict:
    counts: Counter[str] = Counter()
    confusion = {gold: dict.fromkeys((*STATUSES, "invalid", "missing"), 0) for gold in STATUSES}
    for row in rows:
        counts.update(row.counts)
        confusion[row.gold.ground_truth.status][row.state] += 1
    return {
        "counts": dict(counts),
        "metrics": _rates(counts),
        "grounding": _grounding_rates(counts),
        "status_confusion": confusion,
    }


def _family_score(rows: list[Outcome]) -> tuple[int, int]:
    eligible = {row.gold.ground_truth.status for row in rows} == set(STATUSES)
    return int(eligible and all(row.correct for row in rows)), int(eligible)


def _bootstrap(families: dict[str, list[Outcome]], repetitions: int, seed: int) -> dict:
    rng = Random(seed)
    estimates: dict[str, list[float]] = defaultdict(list)
    if len(families) < 2 or repetitions == 0:
        return {}
    groups = list(families.values())
    counts = [Counter() for _ in groups]
    for aggregate, rows in zip(counts, groups, strict=True):
        for row in rows:
            aggregate.update(row.counts)
    scores = [_family_score(rows) for rows in groups]
    for _ in range(repetitions):
        indexes = rng.choices(range(len(groups)), k=len(groups))
        sample: Counter[str] = Counter()
        for index in indexes:
            sample.update(counts[index])
        current = _rates(sample) | _grounding_rates(sample)
        current["contrastive_family_consistency"] = _fraction(
            sum(scores[index][0] for index in indexes),
            sum(scores[index][1] for index in indexes),
        )
        for key in (
            "finding_f1",
            "strict_grounded_finding_f1",
            "clean_failure_rate",
            "clean_false_positive_rate",
            "insufficient_context_f1",
            "contrastive_family_consistency",
        ):
            value = current[key]["value"]
            if value is not None:
                estimates[key].append(value)
    result = {}
    for key, samples in estimates.items():
        samples.sort()
        result[key] = {
            "lower": samples[int(0.025 * (len(samples) - 1))],
            "upper": samples[int(0.975 * (len(samples) - 1))],
            "nonundefined_replicates": len(samples),
        }
    return result


def evaluate(
    records: list[Record], predictions: dict[str, str], *, bootstrap: int = 0, seed: int = 3407
) -> dict:
    if not records or len({row.id for row in records}) != len(records):
        raise ValueError("evaluation requires nonempty records with unique IDs")
    if bootstrap < 0 or seed < 0:
        raise ValueError("bootstrap repetitions and seed must be nonnegative")
    rows = [
        score_record(row, predictions.get(row.id))
        for row in sorted(records, key=lambda row: row.id)
    ]
    families = defaultdict(list)
    for row in rows:
        families[row.gold.fixture_family_id].append(row)
    results = [_family_score(family) for family in families.values()]
    return {
        "overall": _summarize(rows),
        "per_category": {
            key: _summarize([row for row in rows if row.gold.security_category == key])
            for key in CATEGORIES
        },
        "per_status": {
            key: _summarize([row for row in rows if row.gold.ground_truth.status == key])
            for key in STATUSES
        },
        "contrastive": {
            "family_count": len(families),
            "consistency": _fraction(
                sum(item[0] for item in results), sum(item[1] for item in results)
            ),
        },
        "unknown_prediction_ids": len(predictions.keys() - {row.gold.id for row in rows}),
        "bootstrap": {
            "unit": "fixture_family",
            "repetitions": bootstrap,
            "seed": seed,
            "intervals_95_percent": _bootstrap(families, bootstrap, seed),
        },
    }


def evaluate_provider(
    records: list[Record], provider: InferenceProvider, *, bootstrap: int = 0, seed: int = 3407
) -> dict:
    requests = {row.id: halo_conversation(row)["messages"][:-1] for row in records}
    return evaluate(records, provider.predict(requests), bootstrap=bootstrap, seed=seed)
