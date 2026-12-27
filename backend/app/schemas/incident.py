from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
    model_validator
)

from backend.app.core.enums import (
    Severity,
    IncidentStatus,
    IncidentSource
)


# ---------------- CREATE INCIDENT SCHEMA ----------------

class IncidentCreate(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    title: str = Field(
        min_length=5,
        max_length=150
    )

    description: str = Field(
        min_length=10,
        max_length=2000
    )

    service_name: str = Field(
        min_length=2,
        max_length=100
    )

    severity: Severity

    reported_by: str | None = Field(
        default=None,
        min_length=2,
        max_length=100
    )

    @field_validator("service_name")
    @classmethod
    def normalize_service_name(cls, value: str) -> str:
        return value.lower()


# ---------------- INCIDENT RESPONSE SCHEMA ----------------

class IncidentResponse(IncidentCreate):

    id: UUID

    status: IncidentStatus

    source: IncidentSource

    created_at: datetime


# ---------------- UPDATE INCIDENT SCHEMA ----------------

class IncidentUpdate(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    title: str | None = Field(
        default=None,
        min_length=5,
        max_length=150
    )

    description: str | None = Field(
        default=None,
        min_length=10,
        max_length=2000
    )

    severity: Severity | None = None

    status: IncidentStatus | None = None

    @model_validator(mode="after")
    def validate_update(self):

        changes = self.model_dump(exclude_unset=True)

        if not changes:
            raise ValueError(
                "Provide at least one field to update"
            )

        if any(value is None for value in changes.values()):
            raise ValueError(
                "Updated fields cannot be null"
            )

        return self


# ---------------- PAGINATED RESPONSE SCHEMA ----------------

class IncidentListResponse(BaseModel):

    total: int

    offset: int

    limit: int

    items: list[IncidentResponse]