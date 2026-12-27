from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.schemas import QuarantineEntry


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    row: int = Field(ge=1)
    source: str = Field(min_length=1, max_length=255)
    target: Literal["name", "price", "stock", "date", "currency"]
    value: str = Field(min_length=1, max_length=1024, pattern=r"^[^\x00]+$")
    reason: str = Field(default="", max_length=255)

    @property
    def key(self):
        return self.row, self.source, self.target


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: list[Edit] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique(self):
        if len({e.key for e in self.edits}) != len(self.edits):
            raise ValueError("Duplicate edit")
        return self


class Apply(Batch):
    approved: StrictBool
    preview_id: UUID


class Restore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: StrictBool
    version: UUID


class Suggestion(BaseModel):
    original: str
    proposal: str
    reason: str
    evidence: str
    requires_review: bool = True


class Issue(QuarantineEntry):
    resolved: bool
    corrected: str | None
    suggestion: Suggestion | None


class Page(BaseModel):
    items: list[Issue]
    total: int
    columns: list[str]
    errors: list[str]


class Version(BaseModel):
    id: str
    parent: str | None
    upload_id: str
    restored_from: str | None = None
    timestamp: datetime
    remaining: int
    accepted: int
    quality: int


class Change(BaseModel):
    # Restore can put back a missing or overlength source value.
    row: int
    source: str
    target: str
    value: str
    reason: str
    previous: str
    status: Literal["validated", "restored"]
    version: str
    timestamp: datetime


class Preview(BaseModel):
    preview_id: str | None
    proposed: int
    valid: int
    rejected: int
    accepted_gain: int
    remaining: int
    before: int
    projected: int
    errors: list[QuarantineEntry]
    introduced: list[QuarantineEntry]
