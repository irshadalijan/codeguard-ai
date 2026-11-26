"""Deterministic splitting on connected fixture-family and source-project groups."""

from collections import Counter, defaultdict
from random import Random

from codeguard.data.validation import NearDuplicate, content_checksum
from codeguard.schemas.dataset import Record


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


def split_records(
    records: list[Record],
    *,
    seed: int,
    dev_fraction: float,
    related: list[NearDuplicate] | None = None,
) -> dict[str, list[Record]]:
    if not 0 < dev_fraction < 1 or seed < 0:
        raise ValueError("invalid seed or dev fraction")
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
    if len(components) < 2:
        raise ValueError("train and dev require at least two independent groups")

    candidates = [
        (rows, Counter(row.security_category for row in rows)) for rows in components.values()
    ]
    Random(seed).shuffle(candidates)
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
