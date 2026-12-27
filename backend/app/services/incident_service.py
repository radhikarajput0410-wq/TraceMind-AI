from datetime import datetime, timezone
from uuid import UUID, uuid4

from backend.app.schemas.incident import (
    IncidentCreate,
    IncidentResponse
)

from backend.app.core.enums import (
    IncidentStatus,
    IncidentSource
)


incidents_db: dict[UUID, IncidentResponse] = {}


def create_incident(
    incident: IncidentCreate
) -> IncidentResponse:

    new_incident = IncidentResponse(
        **incident.model_dump(),
        id=uuid4(),
        status=IncidentStatus.OPEN,
        source=IncidentSource.MANUAL,
        created_at=datetime.now(timezone.utc)
    )

    incidents_db[new_incident.id] = new_incident

    return new_incident


def get_all_incidents() -> list[IncidentResponse]:

    return list(incidents_db.values())


def get_incident_by_id(
    incident_id: UUID
) -> IncidentResponse | None:

    return incidents_db.get(incident_id)