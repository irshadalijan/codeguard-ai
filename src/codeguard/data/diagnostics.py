"""Static shortcut diagnostics for development and training corpora."""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import PurePosixPath
from statistics import median

from codeguard.data.validation import Audit
from codeguard.schemas.dataset import STATUSES, Record

_WORD = re.compile(r"[a-z][a-z0-9_]*")
_SYMBOL = re.compile(r"\b(?:class|function|interface|type|const)\s+([A-Za-z_$][\w$]*)")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _phrases(text: str) -> set[str]:
    words = _words(text)
    return {" ".join(words[index : index + 3]) for index in range(len(words) - 2)}


def _normalized(text: str) -> str:
    return " ".join(_words(re.sub(r"\b\d+(?:\.\d+)?\b", "number", text)))


def _names(row: Record) -> set[str]:
    names = set()
    for snippet in row.snippets:
        names.update(PurePosixPath(snippet.path).parts)
        names.update(_SYMBOL.findall(snippet.code))
    return {name.lower() for name in names}


def _feature_stats(
    rows: list[Record], features: Callable[[Record], Iterable[str]], min_support: int
) -> list[dict]:
    usage: dict[str, Counter] = defaultdict(Counter)
    families: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for feature in set(features(row)) - {""}:
            usage[feature][row.ground_truth.status] += 1
            families[feature].add(row.fixture_family_id)
    report = []
    for feature, counts in usage.items():
        support = counts.total()
        dominant, count = min(counts.items(), key=lambda item: (-item[1], item[0]))
        if support >= min_support:
            report.append(
                {
                    "feature": feature,
                    "support": support,
                    "family_count": len(families[feature]),
                    "by_status": {status: counts[status] for status in STATUSES},
                    "dominant_status": dominant,
                    "purity": count / support,
                }
            )
    return sorted(report, key=lambda item: (-item["purity"], -item["support"], item["feature"]))


def _answer_sentences(row: Record) -> set[str]:
    return {
        _normalized(text)
        for finding in row.ground_truth.findings
        for text in (finding.explanation, finding.remediation)
    } | {_normalized(text) for text in row.ground_truth.missing_context}


def _answer_openings(row: Record) -> set[str]:
    return {
        " ".join(sentence.split()[:4])
        for sentence in _answer_sentences(row)
        if len(sentence.split()) >= 4
    }


def diagnose(audit: Audit, *, min_support: int = 3, limit: int = 25) -> dict:
    if min_support < 2 or limit < 1:
        raise ValueError("minimum support must be at least 2 and the result limit positive")
    rows = audit.records
    contexts = _feature_stats(rows, lambda row: [_normalized(row.application_context)], min_support)
    phrases = _feature_stats(rows, lambda row: _phrases(row.application_context), min_support)
    names = _feature_stats(rows, _names, min_support)
    answers = _feature_stats(rows, _answer_sentences, min_support)
    shapes = {}
    for status in STATUSES:
        subset = [row for row in rows if row.ground_truth.status == status]
        sizes = sorted(
            sum(len(snippet.code.splitlines()) for snippet in row.snippets) for row in subset
        )
        if sizes:
            shapes[status] = {
                "samples": len(sizes),
                "minimum_code_lines": sizes[0],
                "median_code_lines": median(sizes),
                "maximum_code_lines": sizes[-1],
            }
    return {
        "dataset_sha256": audit.checksum,
        "records": len(rows),
        "status_counts": dict(Counter(row.ground_truth.status for row in rows)),
        "min_support": min_support,
        "shown_per_diagnostic": limit,
        "label_purity_threshold": 0.8,
        "label_correlated_context_phrases": [item for item in phrases if item["purity"] >= 0.8][
            :limit
        ],
        "repeated_context_templates": contexts[:limit],
        "label_correlated_file_or_symbol_names": [item for item in names if item["purity"] >= 0.8][
            :limit
        ],
        "repeated_answer_templates": answers[:limit],
        "repeated_answer_openings": _feature_stats(rows, _answer_openings, min_support)[:limit],
        "input_shape_by_status": shapes,
        "cross_family_near_duplicate_pairs": [
            {"first_id": pair.first_id, "second_id": pair.second_id, "similarity": pair.similarity}
            for pair in audit.near_duplicates
            if not pair.within_family
        ],
    }
