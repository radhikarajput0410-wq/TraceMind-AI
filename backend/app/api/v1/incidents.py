from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from backend.app.schemas.incident import (
    IncidentCreate,
    IncidentResponse
)

from backend.app.services import incident_service


router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"]
)


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_incident(incident: IncidentCreate):

    return incident_service.create_incident(incident)


@router.get(
    "",
    response_model=list[IncidentResponse]
)
def get_incidents():

    return incident_service.get_all_incidents()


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