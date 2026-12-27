from datetime import datetime, timezone
from uuid import UUID, uuid4

from backend.app.schemas.incident import (
    IncidentCreate,
    IncidentResponse,
    IncidentUpdate,
    IncidentListResponse
)

from backend.app.core.enums import (
    IncidentStatus,
    IncidentSource,
    Severity
)


# ---------------- TEMPORARY IN-MEMORY DATABASE ----------------

incidents_db: dict[UUID, IncidentResponse] = {}


# ---------------- CREATE INCIDENT ----------------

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


# ---------------- GET ALL INCIDENTS ----------------

def get_all_incidents(
    severity: Severity | None = None,
    incident_status: IncidentStatus | None = None,
    service_name: str | None = None,
    offset: int = 0,
    limit: int = 10
) -> IncidentListResponse:

    incidents = list(incidents_db.values())

    # Filter by severity
    if severity is not None:

        incidents = [
            incident for incident in incidents
            if incident.severity == severity
        ]

    # Filter by status
    if incident_status is not None:

        incidents = [
            incident for incident in incidents
            if incident.status == incident_status
        ]

    # Filter by service name
    if service_name is not None:

        incidents = [
            incident for incident in incidents
            if incident.service_name == service_name.strip().lower()
        ]

    # Sort incidents by newest first
    incidents.sort(
        key=lambda incident: incident.created_at,
        reverse=True
    )

    # Total matching incidents
    total = len(incidents)

    # Apply pagination
    paginated_incidents = incidents[offset:offset + limit]

    return IncidentListResponse(
        total=total,
        offset=offset,
        limit=limit,
        items=paginated_incidents
    )


# ---------------- GET INCIDENT BY ID ----------------

def get_incident_by_id(
    incident_id: UUID
) -> IncidentResponse | None:

    return incidents_db.get(incident_id)


# ---------------- UPDATE INCIDENT ----------------

def update_incident(
    incident_id: UUID,
    incident_update: IncidentUpdate
) -> IncidentResponse | None:

    existing_incident = incidents_db.get(incident_id)

    if existing_incident is None:
        return None

    # Extract only explicitly provided fields
    update_data = incident_update.model_dump(
        exclude_unset=True
    )

    # Merge existing data with updated fields
    updated_incident = IncidentResponse.model_validate({
        **existing_incident.model_dump(),
        **update_data
    })

    # Save updated incident
    incidents_db[incident_id] = updated_incident

    return updated_incident


# ---------------- DELETE INCIDENT ----------------

def delete_incident(incident_id: UUID) -> bool:

    if incident_id not in incidents_db:
        return False

    del incidents_db[incident_id]

    return True