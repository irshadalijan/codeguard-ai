"""Strict contracts shared by data preparation and benchmark scoring."""

from datetime import date
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self, get_args
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Category = Literal[
    "authentication_jwt",
    "access_control",
    "injection",
    "input_validation",
    "sensitive_data_exposure",
    "secrets_configuration",
]
Status = Literal["findings", "no_findings", "insufficient_context"]
Severity = Literal["low", "medium", "high", "critical"]
CATEGORIES: tuple[Category, ...] = get_args(Category)
STATUSES: tuple[Status, ...] = get_args(Status)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")]
Cwe = Annotated[str, StringConstraints(pattern=r"^CWE-[1-9][0-9]{0,5}$")]
SHA256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
GitRevision = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
License = Literal["Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0"]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True, frozen=True)


def relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        str(path) != value
        or value == "."
        or path.is_absolute()
        or ".." in path.parts
        or any(ord(char) < 32 or char in "\\:" for char in value)
    ):
        raise ValueError("use a normalized project-relative POSIX path")
    return value


class CodeSnippet(Contract):
    path: Text
    start_line: int = Field(default=1, ge=1)
    code: str = Field(min_length=1, max_length=50_000)

    _path = field_validator("path")(relative_path)

    @field_validator("code")
    @classmethod
    def nonblank_code(cls, value: str) -> str:
        if not value.strip() or "\0" in value:
            raise ValueError("expected nonempty text without NUL")
        return value

    @property
    def end_line(self) -> int:
        return self.start_line + len(self.code.splitlines()) - 1


class Evidence(Contract):
    path: Text
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)

    _path = field_validator("path")(relative_path)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.end_line < self.start_line:
            raise ValueError("end_line must not precede start_line")
        return self


class Finding(Contract):
    category: Category
    cwe: Cwe | None = None
    severity: Severity
    evidence: Evidence
    explanation: Text
    remediation: Text


class Response(Contract):
    status: Status
    findings: list[Finding] = Field(max_length=32)
    missing_context: list[Text] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if bool(self.findings) != (self.status == "findings"):
            raise ValueError("only findings status requires a nonempty findings list")
        if bool(self.missing_context) != (self.status == "insufficient_context"):
            raise ValueError("only insufficient_context status requires missing_context items")
        if len(set(self.missing_context)) != len(self.missing_context):
            raise ValueError("missing_context items must be distinct")
        return self


class Review(Contract):
    status: Literal["pending", "approved", "rejected"]
    reviewer_id: Identifier | None = None
    reviewed_at: str | None = None
    notes: Text | None = None

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.status == "pending":
            if self.reviewer_id is not None or self.reviewed_at is not None:
                raise ValueError("pending rows cannot carry reviewer identity or date")
        elif self.reviewer_id is None or self.reviewed_at is None:
            raise ValueError("a review decision requires a human reviewer ID and date")
        else:
            if date.fromisoformat(self.reviewed_at).isoformat() != self.reviewed_at:
                raise ValueError("review date must use YYYY-MM-DD")
            if self.status == "rejected" and self.notes is None:
                raise ValueError("a rejected review requires notes")
        return self


def finding_key(finding: Finding) -> tuple[Category, str, int, int]:
    location = finding.evidence
    return finding.category, location.path, location.start_line, location.end_line


class Record(Contract):
    id: Identifier
    fixture_family_id: Identifier
    source_project_id: Identifier
    source_revision: Text | None
    source_license: License
    provenance_type: Literal["synthetic", "documented"]
    source_url: Text | None = None
    language: Literal["typescript", "javascript"]
    framework: Literal["nestjs", "express", "nodejs", "fastify"]
    security_category: Category
    snippets: list[CodeSnippet] = Field(min_length=1, max_length=20)
    application_context: Text
    verification: Review
    ground_truth: Response

    @model_validator(mode="after")
    def validate_ground_truth(self) -> Self:
        if self.provenance_type == "documented":
            if self.source_url is None or self.source_revision is None:
                raise ValueError("documented records need a source URL and source revision")
            url = urlsplit(self.source_url)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.query
                or url.fragment
            ):
                raise ValueError("use a public HTTPS source URL without login or query data")
        elif self.source_url is not None or self.source_license != "Apache-2.0":
            raise ValueError("project-owned synthetic records use Apache-2.0 and no external URL")

        snippets = {snippet.path: snippet for snippet in self.snippets}
        if len(snippets) != len(self.snippets):
            raise ValueError("each snippet path must be unique within a record")
        keys = set()
        for finding in self.ground_truth.findings:
            location = finding.evidence
            snippet = snippets.get(location.path)
            if snippet is None or not (
                snippet.start_line <= location.start_line <= location.end_line <= snippet.end_line
            ):
                raise ValueError("ground-truth evidence must fall within a supplied snippet")
            key = finding_key(finding)
            if key in keys:
                raise ValueError("duplicate ground-truth finding")
            keys.add(key)
        if keys and not any(key[0] == self.security_category for key in keys):
            raise ValueError("a findings record needs a finding in its primary security category")
        return self


class ReviewDecision(Contract):
    id: Identifier
    record_sha256: SHA256
    verification: Review

    @model_validator(mode="after")
    def decided(self) -> Self:
        if self.verification.status == "pending":
            raise ValueError("review decisions must approve or reject")
        return self
