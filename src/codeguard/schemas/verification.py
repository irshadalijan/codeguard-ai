"""Evidence and assessment contracts, kept separate from human review attribution."""

from typing import Literal, Self

from pydantic import Field, model_validator

from codeguard.schemas.dataset import (
    SHA256,
    CodeSnippet,
    Contract,
    GitRevision,
    Identifier,
    Response,
    Text,
)

VerificationState = Literal[
    "human_reviewed", "deterministically_verified", "ai_assessed", "disputed", "unverified"
]
AssessmentScope = Literal["train", "dev"]


class AssessmentInput(Contract):
    id: Identifier
    language: Literal["typescript", "javascript"]
    framework: Literal["nestjs", "express", "nodejs", "fastify"]
    snippets: list[CodeSnippet]
    application_context: Text


class AssessmentIdentity(Contract):
    kind: Literal["mock", "model"]
    provider: Identifier
    tool_version: Text
    model_id: Text | None = None
    model_revision: GitRevision | SHA256 | None = None
    rubric_version: Identifier
    prompt_sha256: SHA256

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.kind == "model" and (
            not self.model_id or not self.model_revision or self.provider.startswith("mock")
        ):
            raise ValueError(
                "model assessments require actual provider and immutable model identity"
            )
        if self.kind == "mock" and (self.model_id is not None or self.model_revision is not None):
            raise ValueError("mock assessments cannot claim model identity")
        return self


class AssessmentAnswer(Contract):
    answer: Response
    evidence_quality: Literal["supported", "weak", "uncertain"]
    uncertainty_handling: Literal["appropriate", "ambiguous", "unsupported"]
    remediation_relevance: Literal["relevant", "weak", "not_applicable", "uncertain"]
    confidence: float | None = Field(default=None, ge=0, le=1)


class AssessmentEntry(Contract):
    id: Identifier
    record_sha256: SHA256
    input_sha256: SHA256
    response_sha256: SHA256 | None = None
    result: AssessmentAnswer | None = None
    error: Literal["provider_error", "invalid_response"] | None = None

    @model_validator(mode="after")
    def outcome(self) -> Self:
        if (self.result is None) == (self.error is None):
            raise ValueError("assessment needs exactly one result or error")
        if (self.response_sha256 is None) != (self.error == "provider_error"):
            raise ValueError("returned assessments require a response digest")
        return self


class AssessmentRun(Contract):
    schema_version: Literal[1] = 1
    identity: AssessmentIdentity
    dataset_sha256: SHA256
    split_sha256: SHA256
    scope: AssessmentScope
    entries: list[AssessmentEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def roster(self) -> Self:
        ids = [entry.id for entry in self.entries]
        if ids != sorted(set(ids)):
            raise ValueError("assessment IDs must be sorted and unique")
        return self


class ReferenceEntry(Contract):
    id: Identifier
    record_sha256: SHA256
    review_sha256: SHA256


class AssessmentReference(Contract):
    schema_version: Literal[1] = 1
    dataset_sha256: SHA256
    split_sha256: SHA256
    split: Literal["dev"] = "dev"
    entries: list[ReferenceEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def roster(self) -> Self:
        ids = [entry.id for entry in self.entries]
        if ids != sorted(set(ids)):
            raise ValueError("reference IDs must be sorted and unique")
        return self


class CheckEvidence(Contract):
    check: Identifier
    version: Identifier
    status: Literal["pass", "fail", "not_applicable"]
    detail: Text


class RecordVerification(Contract):
    id: Identifier
    record_sha256: SHA256
    review_status: Literal["pending", "approved", "rejected"]
    human_review_sha256: SHA256 | None
    state: VerificationState
    admissible: bool
    methods: list[
        Literal[
            "deterministic_checks", "deterministic_semantic_rule", "human_review", "ai_assessment"
        ]
    ]
    checks: list[CheckEvidence]
    assessment_digests: list[SHA256]
    reasons: list[Identifier]

    @model_validator(mode="after")
    def trust_boundary(self) -> Self:
        if (self.human_review_sha256 is None) != (self.review_status == "pending"):
            raise ValueError("human review provenance must match the original review status")
        if (
            self.admissible
            and self.review_status != "approved"
            and (
                self.review_status != "pending"
                or self.state != "deterministically_verified"
                or "deterministic_semantic_rule" not in self.methods
            )
        ):
            raise ValueError("automatic admission requires a deterministic semantic rule")
        return self
