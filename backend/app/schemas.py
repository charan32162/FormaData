from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class MappingColumn(BaseModel):
    name: str
    inferred_type: str
    sample_values: list[str] = Field(default_factory=list)


class MappingSuggestion(BaseModel):
    source_column: str | None = Field(default=None, max_length=255)
    target_field: str = Field(max_length=100)
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(max_length=1000)
    suggested_transformation: str | None = Field(default=None, max_length=2000)
    status: Literal["suggested", "unmapped"] | None = None

    @model_validator(mode="after")
    def consistent_status(self) -> "MappingSuggestion":
        expected = "suggested" if self.source_column else "unmapped"
        if self.status is None:
            self.status = expected
        elif self.status != expected:
            raise ValueError("Mapping status must match whether a source column is selected.")
        return self


class MappingRecommendations(BaseModel):
    mappings: list[MappingSuggestion] = Field(max_length=100)
    provider: str
    note: str


class ApprovedMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_field: str
    source_column: str | None = None
    approved: bool = True


class ProcessRequest(BaseModel):
    upload_id: str
    mappings: list[ApprovedMapping]

    @model_validator(mode="after")
    def unique_mappings(self) -> "ProcessRequest":
        sources = [item.source_column for item in self.mappings if item.approved and item.source_column]
        targets = [item.target_field for item in self.mappings if item.approved and item.source_column]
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
    valid_rows: int
    invalid_rows: int
    quality_score: int
    missing_values: int
    issue_count: int
    issues: list[ValidationIssue]
    original_preview: list[dict[str, str | None]]
    cleaned_preview: list[dict[str, str | int | float | None]]
    columns: list[str]
    export_scope: Literal["all_rows"] = "all_rows"
