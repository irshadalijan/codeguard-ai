"""Deterministic qualification evidence and selective human-review routing."""

import platform
import re
from collections import defaultdict
from dataclasses import dataclass
from importlib.metadata import version
from math import ceil
from pathlib import Path
from random import Random

from codeguard.data.io import sha256_file, sha256_json
from codeguard.data.validation import Audit, pinned_source_metadata, record_checksum
from codeguard.data.verification_rules import timetable_contract_consistent, verify_slot_membership
from codeguard.evaluation.assessment import answers_agree, validate_assessment
from codeguard.schemas.dataset import STATUSES, Record
from codeguard.schemas.verification import AssessmentRun, CheckEvidence, RecordVerification

POLICY = "evidence-v1"
_CHECK_VERSION = "1"


@dataclass(frozen=True)
class VerificationBatch:
    dataset_sha256: str
    split_sha256: str | None
    threshold: float
    results: dict[str, RecordVerification]
    assessments: list[dict]

    def report(self, qualified_ids: set[str]) -> dict:
        def coverage(key):
            rows = [row for row in self.results.values() if key in row.methods or key == row.state]
            disputed = sum(row.state == "disputed" for row in rows)
            return {
                "records": len(rows),
                "qualified_records": sum(row.id in qualified_ids for row in rows),
                "disputed_records": disputed,
                "disputed_rate": disputed / len(rows) if rows else None,
            }

        methods = (
            "human_review",
            "deterministic_checks",
            "deterministic_semantic_rule",
            "ai_assessment",
        )
        return {
            "policy": POLICY,
            "dataset_sha256": self.dataset_sha256,
            "split_sha256": self.split_sha256,
            "near_duplicate_threshold": self.threshold,
            "implementation_sha256": {
                name: sha256_file(Path(__file__).with_name(name))
                for name in ("verification.py", "verification_rules.py", "validation.py")
            },
            "tools": {
                "codeguard": version("codeguard-ai"),
                "python": platform.python_version(),
                "pydantic": version("pydantic"),
            },
            "by_method": {method: coverage(method) for method in methods},
            "by_state": {
                state: coverage(state)
                for state in (
                    "human_reviewed",
                    "deterministically_verified",
                    "ai_assessed",
                    "disputed",
                    "unverified",
                )
            },
            "assessments": self.assessments,
            "records": [row.model_dump(mode="json") for row in self.results.values()],
        }


def _check(name: str, passed: bool, detail: str) -> CheckEvidence:
    return CheckEvidence(
        check=name, version=_CHECK_VERSION, status="pass" if passed else "fail", detail=detail
    )


def _nonblank_evidence(row: Record) -> bool:
    snippets = {snippet.path: snippet for snippet in row.snippets}
    for finding in row.ground_truth.findings:
        anchor = finding.evidence
        snippet = snippets.get(anchor.path)
        if (
            snippet is None
            or not snippet.start_line <= anchor.start_line <= anchor.end_line <= snippet.end_line
        ):
            return False
        lines = snippet.code.splitlines()[
            anchor.start_line - snippet.start_line : anchor.end_line - snippet.start_line + 1
        ]
        if not any(line.strip() and not re.match(r"^\s*(?://|/\*|\*/|\*)", line) for line in lines):
            return False
    return True


def verify_dataset(
    audit: Audit,
    *,
    assigned: dict[str, list[Record]] | None = None,
    split_sha256: str | None = None,
    assessments: tuple[AssessmentRun, ...] = (),
) -> VerificationBatch:
    if audit.rejections:
        raise ValueError("verification requires an accepted dataset audit")
    if assessments and (assigned is None or split_sha256 is None):
        raise ValueError("assessment evidence requires the exact frozen split")
    families = defaultdict(list)
    source = {row.id: row for row in audit.records}
    for row in audit.records:
        families[row.fixture_family_id].append(row)

    summaries = []
    ai_digests = defaultdict(list)
    valid_ai = set()
    concerns = defaultdict(set)
    seen_runs = set()
    for run in assessments:
        assert assigned is not None and split_sha256 is not None
        validate_assessment(run, audit, assigned, split_sha256)
        digest = sha256_json(run.model_dump(mode="json"))
        identity_scope = (sha256_json(run.identity.model_dump(mode="json")), run.scope)
        if identity_scope in seen_runs:
            raise ValueError("duplicate assessment identity and scope")
        seen_runs.add(identity_scope)
        valid = sum(entry.result is not None for entry in run.entries)
        disagreed = 0
        if run.identity.kind == "model":
            for entry in run.entries:
                ai_digests[entry.id].append(digest)
                if entry.result is None:
                    concerns[entry.id].add("assessment_failed")
                    continue
                valid_ai.add(entry.id)
                item = entry.result
                if not answers_agree(source[entry.id].ground_truth, item.answer):
                    concerns[entry.id].add("assessment_disagreement")
                    disagreed += 1
                if (
                    item.evidence_quality != "supported"
                    or item.uncertainty_handling != "appropriate"
                    or item.remediation_relevance in {"weak", "uncertain"}
                ):
                    concerns[entry.id].add("assessment_uncertain")
        summaries.append(
            {
                "sha256": digest,
                "identity": run.identity.model_dump(mode="json"),
                "scope": run.scope,
                "records": len(run.entries),
                "valid_results": valid,
                "comparison_denominator": valid if run.identity.kind == "model" else 0,
                "disagreements": disagreed if run.identity.kind == "model" else None,
                "disagreement_rate": disagreed / valid
                if run.identity.kind == "model" and valid
                else None,
            }
        )

    entries = {}
    for row in sorted(audit.records, key=lambda item: item.id):
        siblings = families[row.fixture_family_id]
        complete = {item.ground_truth.status for item in siblings} == set(STATUSES)
        scoped_triplet = (
            complete
            and len(siblings) == 3
            and len(
                {
                    (
                        item.source_project_id,
                        item.language,
                        item.framework,
                        item.security_category,
                        item.application_context,
                    )
                    for item in siblings
                }
            )
            == 1
        )
        metadata = pinned_source_metadata(row)
        evidence = _nonblank_evidence(row)
        rule = verify_slot_membership(row)
        stable_contract = rule is None or timetable_contract_consistent(siblings)
        checks = [
            _check(
                "dataset-schema",
                True,
                "Strict model, response consistency and exact duplicate audit passed.",
            ),
            _check(
                "source-metadata",
                metadata,
                "License fields and immutable source identity meet the syntactic policy.",
            ),
            _check(
                "evidence-anchors",
                evidence,
                "Finding spans are in supplied files and include substantive text.",
            ),
            _check(
                "family-status-coverage",
                complete,
                "The family supplies findings, protected and incomplete-context statuses.",
            ),
            CheckEvidence(
                check="scoped-contrast",
                version=_CHECK_VERSION,
                status="pass" if scoped_triplet else "not_applicable",
                detail="The narrow automatic rule requires one sibling per status and a single shared source and contract.",
            ),
        ]
        if rule is not None:
            checks.append(rule)
        assessed = bool(ai_digests[row.id])
        reviewed = row.verification.status != "pending"
        approved = row.verification.status == "approved"
        methods = ["deterministic_checks"]
        if reviewed:
            methods.append("human_review")
        if rule is not None and rule.status != "not_applicable":
            methods.append("deterministic_semantic_rule")
        if assessed:
            methods.append("ai_assessment")
        reasons = set(concerns[row.id])
        if not complete:
            reasons.add("incomplete_family")
        if not metadata:
            reasons.add("unresolved_provenance")
        if not evidence:
            reasons.add("unsubstantiated_anchor")
        if not stable_contract:
            reasons.add("contrastive_contract_mismatch")
        if rule is not None and rule.status == "fail":
            reasons.add("deterministic_disagreement")
        objective = bool(
            reasons
            & {
                "unresolved_provenance",
                "unsubstantiated_anchor",
                "deterministic_disagreement",
                "contrastive_contract_mismatch",
            }
        )
        proved = bool(scoped_triplet and rule is not None and rule.status == "pass")
        contested = objective or "assessment_disagreement" in reasons
        admissible = (
            complete and not objective and (approved or (not reviewed and proved and not contested))
        )
        if contested:
            state = "disputed"
        elif reviewed:
            state = "human_reviewed"
        elif proved:
            state = "deterministically_verified"
        elif row.id in valid_ai:
            state = "ai_assessed"
        else:
            state = "unverified"
        if not reviewed and not proved:
            reasons.add("semantic_evidence_required")
        entries[row.id] = RecordVerification(
            id=row.id,
            record_sha256=record_checksum(row),
            review_status=row.verification.status,
            human_review_sha256=sha256_json(row.verification.model_dump(mode="json"))
            if reviewed
            else None,
            state=state,
            admissible=admissible,
            methods=methods,
            checks=checks,
            assessment_digests=sorted(ai_digests[row.id]),
            reasons=sorted(reasons),
        )
    return VerificationBatch(audit.checksum, split_sha256, audit.threshold, entries, summaries)


def selective_review(
    rows: list[Record],
    batch: VerificationBatch,
    qualified_ids: set[str],
    *,
    sample_rate: float,
    seed: int,
) -> list[dict]:
    if not 0 <= sample_rate <= 1 or seed < 0:
        raise ValueError("quality-control fraction must be in [0, 1] and seed nonnegative")
    automatic = sorted(
        {
            row.fixture_family_id
            for row in rows
            if row.id in qualified_ids
            and batch.results[row.id].state == "deterministically_verified"
        }
    )
    sample = set(Random(seed).sample(automatic, ceil(sample_rate * len(automatic))))
    queue = []
    for row in rows:
        result = batch.results[row.id]
        reasons = set(result.reasons)
        if row.id not in qualified_ids and result.review_status == "pending" and result.admissible:
            reasons.add("ineligible_sibling")
        if row.fixture_family_id in sample and row.id in qualified_ids:
            reasons.add("quality_control")
        if not reasons or (result.review_status == "rejected" and result.state != "disputed"):
            continue
        if result.state == "disputed":
            priority = "dispute"
        elif "quality_control" in reasons:
            priority = "quality_control"
        else:
            priority = "evidence_needed"
        queue.append(
            {
                "id": row.id,
                "family": row.fixture_family_id,
                "record_sha256": result.record_sha256,
                "review_status": result.review_status,
                "priority": priority,
                "reasons": sorted(reasons),
            }
        )
    order = {"dispute": 0, "quality_control": 1, "evidence_needed": 2}
    return sorted(queue, key=lambda item: (order[item["priority"]], item["family"], item["id"]))
