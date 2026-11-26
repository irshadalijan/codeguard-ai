"""Verify manifest file hashes without treating schema validity as integrity."""

from pathlib import Path

from codeguard.data.io import sha256_file
from codeguard.schemas.dataset import relative_path
from codeguard.schemas.manifest import RunManifest


def _artifact(root: Path, name: str) -> Path:
    target = root
    for part in Path(relative_path(name)).parts:
        target = target / part
        if target.is_symlink():
            raise ValueError("artifact paths cannot contain symlinks")
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("artifact path escapes the package")
    return target


def verify_integrity(
    manifest: RunManifest,
    root: Path,
    *,
    datasets: dict[str, Path] | None = None,
    predictions: Path | None = None,
) -> dict:
    references = datasets or {}
    if references.keys() - manifest.dataset_checksums.keys():
        raise ValueError("supplied dataset reference has no checksum in the manifest")
    predicted_hash = manifest.evaluation_settings.get("predictions_sha256")
    if predictions is not None and not isinstance(predicted_hash, str):
        raise ValueError("manifest has no prediction checksum")
    checked = []
    failures = []
    unverified = []

    def check(kind: str, name: str, path: Path, digest: str) -> None:
        reference = {"kind": kind, "name": name}
        try:
            problem = (
                "missing"
                if not path.is_file()
                else ("modified" if sha256_file(path) != digest else None)
            )
        except OSError:
            problem = "unreadable"
        if problem:
            failures.append({**reference, "reason": problem})
        else:
            checked.append(reference)

    def check_packaged(kind: str, name: str, path: str, digest: str) -> None:
        try:
            artifact = _artifact(root, path)
        except (OSError, ValueError):
            failures.append({"kind": kind, "name": name, "reason": "unsafe_path"})
        else:
            check(kind, name, artifact, digest)

    for name, digest in sorted(manifest.artifact_checksums.items()):
        check_packaged("artifact", name, manifest.artifact_paths.get(name, name), digest)
    for name, digest in sorted(manifest.dataset_checksums.items()):
        embedded = manifest.dataset_artifacts.get(name)
        if embedded is None and name in manifest.split_ids:
            candidate = f"{name}.records.jsonl"
            if candidate in manifest.artifact_checksums:
                embedded = candidate
        if embedded is not None:
            check_packaged("dataset", name, embedded, digest)
        if name in references:
            check("dataset_reference", name, references[name], digest)
        elif embedded is None:
            unverified.append({"kind": "dataset", "name": name})
    if isinstance(predicted_hash, str):
        if predictions is None:
            unverified.append({"kind": "predictions", "name": "predictions"})
        else:
            check("predictions", "predictions", predictions, predicted_hash)

    return {
        "kind": "integrity",
        "status": "failed" if failures else "partial" if unverified else "verified",
        "checked": checked,
        "failures": failures,
        "unverified": unverified,
    }
