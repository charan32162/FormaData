from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class ColumnProfile(BaseModel):
    name: str
    inferred_type: str
    missing_count: int
    sample_values: list[str]


class DatasetProfile(BaseModel):
    upload_id: str
    filename: str
    row_count: int
    column_count: int
    duplicate_rows: int
    columns: list[ColumnProfile]
    preview: list[dict[str, str | None]]
    duplicate_headers: list[str] = Field(default_factory=list)
    skipped_blank_records: int = 0
    remote_available: bool = False


class MappingColumn(BaseModel):
    name: str
    inferred_type: str
    sample_values: list[str] = Field(default_factory=list)


class Candidate(BaseModel):
    source_column: str = Field(max_length=255)
    score: float = Field(ge=0, le=1)
    method: Literal["exact", "phrase", "typo"]
    explanation: str
    warnings: list[str]
    requires_review: bool


class MappingSuggestion(BaseModel):
    candidates: list[Candidate] = Field(default_factory=list, max_length=3)
    source_column: str | None = Field(default=None, max_length=255)
    target_field: str = Field(max_length=100)
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(max_length=1000)
    suggested_transformation: Literal[
        "trim_whitespace", "parse_numeric", "parse_date", "normalize_text", "handle_missing"
    ] | None = None
    status: Literal["suggested", "unmapped", "needs_review"] | None = None

    @model_validator(mode="after")
    def consistent_status(self) -> "MappingSuggestion":
        expected = "suggested" if self.source_column else "unmapped"
        if self.status is None:
            self.status = expected
        elif self.status == "suggested" and not self.source_column:
            raise ValueError("Suggested mappings require a source column.")
        elif self.status == "unmapped" and self.source_column:
            raise ValueError("Unmapped suggestions cannot select a source column.")
        return self


class QuarantineEntry(BaseModel):
    row_number: int
    source_column: str
    raw_value: str | None
    target_field: str | None = None
    reason_code: Literal[
        "INVALID_NUMERIC",
        "AMBIGUOUS_NUMERIC",
        "INVALID_DATE",
        "AMBIGUOUS_DATE",
        "MISSING_REQUIRED_VALUE",
        "UNSUPPORTED_FORMAT",
        "INVALID_MAPPING",
        "CURRENCY_CONFLICT",
        "VALIDATION_FAILED",
    ]
    explanation: str
    processing_stage: Literal["mapping", "cleaning", "validation"]
    severity: Literal["warning", "error"] = "error"


class MappingRecommendations(BaseModel):
    mappings: list[MappingSuggestion] = Field(max_length=100)
    provider: str
    note: str


class MappingRequest(BaseModel):
    allow_remote: StrictBool = False
    upload_id: str = Field(min_length=1, max_length=64)


class ApprovedMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_field: str
    source_column: str = Field(min_length=1, max_length=255)
    approved: StrictBool
    currency_column: str | None = Field(default=None, min_length=1, max_length=255)

    @model_validator(mode="after")
    def explicit_approval(self) -> "ApprovedMapping":
        if self.currency_column is not None and self.target_field != "price":
            raise ValueError("A currency source can only accompany price.")
        if not self.approved or not self.source_column.strip():
            raise ValueError("Submit only explicitly approved, mapped fields.")
        return self


class ProcessRequest(BaseModel):
    upload_id: str = Field(min_length=1, max_length=64)
    mappings: list[ApprovedMapping] = Field(max_length=5)

    @model_validator(mode="after")
    def unique_mappings(self) -> "ProcessRequest":
        sources = [item.source_column for item in self.mappings]
        sources.extend(item.currency_column for item in self.mappings if item.currency_column)
        targets = [item.target_field for item in self.mappings]
        if len(sources) != len(set(sources)):
            raise ValueError("A source column can only be used once.")
        if len(targets) != len(set(targets)):
            raise ValueError("A target field can only be mapped once.")
        return self


class ValidationIssue(BaseModel):
    row_number: int
    field: str
    message: str


class ProcessResponse(BaseModel):
    process_id: str
    schema_name: str
    total_rows: int
    processed_rows: int
    exported_rows: int
    valid_rows: int
    invalid_rows: int
    accepted_rows: int
    quarantined_rows: int
    quality_score: int
    missing_values: int
    issue_count: int
    quarantine_count: int
    mapping_coverage: float
    issues: list[ValidationIssue]
    quarantine: list[QuarantineEntry]
    original_preview: list[dict[str, str | None]]
    cleaned_preview: list[dict[str, str | None]]
    currency_warnings: list[str]
    columns: list[str]
    export_scope: Literal["all_rows"] = "all_rows"

    @model_validator(mode="after")
    def consistent_row_accounting(self) -> "ProcessResponse":
        if self.processed_rows != self.total_rows or self.exported_rows != self.processed_rows:
            raise ValueError("Every uploaded row must be processed and exported.")
        if self.accepted_rows + self.quarantined_rows != self.total_rows:
            raise ValueError("Every uploaded row must be accepted or quarantined.")
        if self.valid_rows != self.accepted_rows or self.invalid_rows != self.quarantined_rows:
            raise ValueError("Legacy valid/invalid counts must match accepted/quarantined counts.")
        return self


class Readiness(BaseModel):
    status: Literal["ok"] = "ok"
    database: Literal["disabled", "ready"]
