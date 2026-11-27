"""Deterministic splitting on connected fixture-family and source-project groups."""

from collections import Counter, defaultdict
from random import Random

from codeguard.data.validation import Audit, NearDuplicate, content_checksum, near_duplicates
from codeguard.schemas.dataset import Record


class HoldoutOverlap(ValueError):
    def __init__(self, message: str, *, near: bool = False):
        super().__init__(message)
        self.code = "private_holdout_near_duplicate" if near else "private_holdout_overlap"


def check_disjoint(splits: dict[str, list[Record]]) -> None:
    owners: dict[tuple[str, str], str] = {}
    for split, rows in splits.items():
        for row in rows:
            for key, value in (
                ("record", row.id),
                ("family", row.fixture_family_id),
                ("project", row.source_project_id),
                ("content", content_checksum(row)),
            ):
                previous = owners.setdefault((key, value), split)
                if previous != split:
                    raise ValueError(f"{key} crosses {previous} and {split}: {value}")


def check_holdout(source: Audit, holdout: Audit, threshold: float) -> None:
    if source.rejections or holdout.rejections:
        raise ValueError("validate both corpora before checking private holdout overlap")
    try:
        check_disjoint({"source": source.records, "holdout": holdout.records})
    except ValueError as error:
        raise HoldoutOverlap(
            "private holdout overlaps source IDs, groups or exact content"
        ) from error
    held_ids = {row.id for row in holdout.records}
    if any(
        (pair.first_id in held_ids) != (pair.second_id in held_ids)
        for pair in near_duplicates(source.records + holdout.records, threshold)
    ):
        raise HoldoutOverlap(
            "near-duplicate content crosses the source and private holdout", near=True
        )


def related_components(
    records: list[Record], related: list[NearDuplicate] | None = None
) -> list[list[Record]]:
    ordered = sorted(records, key=lambda row: row.id)
    parents = {row.id: row.id for row in ordered}
    if len(parents) != len(ordered):
        raise ValueError("record IDs must be unique before splitting")

    def root(key: str) -> str:
        while key != parents[key]:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    first: dict[tuple[str, str], str] = {}
    for row in ordered:
        for key in (("family", row.fixture_family_id), ("project", row.source_project_id)):
            previous = first.setdefault(key, row.id)
            parents[root(row.id)] = root(previous)
    for pair in related or []:
        if pair.first_id in parents and pair.second_id in parents:
            parents[root(pair.first_id)] = root(pair.second_id)

    components: dict[str, list[Record]] = defaultdict(list)
    for row in ordered:
        components[root(row.id)].append(row)
    return list(components.values())


def split_records(
    records: list[Record],
    *,
    seed: int,
    dev_fraction: float,
    related: list[NearDuplicate] | None = None,
) -> dict[str, list[Record]]:
    if not 0 < dev_fraction < 1 or seed < 0:
        raise ValueError("invalid seed or dev fraction")
    components = related_components(records, related)
    if len(components) < 2:
        raise ValueError("train and dev require at least two independent groups")

    candidates = [(rows, Counter(row.security_category for row in rows)) for rows in components]
    Random(seed).shuffle(candidates)
    ordered = sorted(records, key=lambda row: row.id)
    total = Counter(row.security_category for row in ordered)
    dev: list[Record] = []
    counts: Counter = Counter()

    def cost(size: int, by_category: Counter) -> float:
        row_error = (size / len(ordered) - dev_fraction) ** 2
        category_error = sum(
            (by_category[key] / count - dev_fraction) ** 2 for key, count in total.items()
        ) / len(total)
        return 4 * row_error + category_error

    while len(candidates) > 1:
        best = min(
            range(len(candidates)),
            key=lambda index: cost(
                len(dev) + len(candidates[index][0]), counts + candidates[index][1]
            ),
        )
        rows, histogram = candidates[best]
        if dev and cost(len(dev) + len(rows), counts + histogram) >= cost(len(dev), counts):
            break
        dev.extend(rows)
        counts.update(histogram)
        candidates.pop(best)
    dev_ids = {row.id for row in dev}
    result = {
        "train": [row for row in ordered if row.id not in dev_ids],
        "dev": [row for row in ordered if row.id in dev_ids],
    }
    check_disjoint(result)
    return result
