from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    status,
    Response,
    Query
)

from backend.app.schemas.incident import (
    IncidentCreate,
    IncidentResponse,
    IncidentUpdate,
    IncidentListResponse
)

from backend.app.core.enums import (
    Severity,
    IncidentStatus
)

from backend.app.services import incident_service


# ---------------- ROUTER CONFIGURATION ----------------

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"]
)


# ---------------- CREATE INCIDENT ----------------

@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_incident(incident: IncidentCreate):

    return incident_service.create_incident(incident)


# ---------------- GET ALL INCIDENTS ----------------

@router.get(
    "",
    response_model=IncidentListResponse
)
def get_incidents(

    severity: Severity | None = None,

    incident_status: IncidentStatus | None = Query(
        default=None,
        alias="status"
    ),

    service_name: str | None = Query(
        default=None,
        min_length=2,
        max_length=100
    ),

    offset: int = Query(
        default=0,
        ge=0
    ),

    limit: int = Query(
        default=10,
        ge=1,
        le=100
    )
):

    return incident_service.get_all_incidents(
        severity=severity,
        incident_status=incident_status,
        service_name=service_name,
        offset=offset,
        limit=limit
    )


# ---------------- GET INCIDENT BY ID ----------------

@router.get(
    "/{incident_id}",
    response_model=IncidentResponse
)
def get_incident(incident_id: UUID):

    incident = incident_service.get_incident_by_id(
        incident_id
    )

    if incident is None:

        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    return incident


# ---------------- UPDATE INCIDENT ----------------

@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse
)
def update_incident(
    incident_id: UUID,
    incident_update: IncidentUpdate
):

    updated_incident = incident_service.update_incident(
        incident_id,
        incident_update
    )

    if updated_incident is None:

        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    return updated_incident


# ---------------- DELETE INCIDENT ----------------

@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_incident(incident_id: UUID):

    deleted = incident_service.delete_incident(
        incident_id
    )

    if not deleted:

        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )