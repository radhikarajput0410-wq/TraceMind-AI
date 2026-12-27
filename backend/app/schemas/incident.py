from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, field_validator

from backend.app.core.enums import (
    Severity,
    IncidentStatus,
    IncidentSource
)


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


class IncidentResponse(IncidentCreate):

    id: UUID

    status: IncidentStatus

    source: IncidentSource

    created_at: datetime