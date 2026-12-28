from typing import Annotated
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.db.session import get_db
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

Database = Annotated[AsyncSession, Depends(get_db)]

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
async def create_incident(db: Database, incident: IncidentCreate):

    return await incident_service.create_incident(db, incident)


# ---------------- GET ALL INCIDENTS ----------------

@router.get(
    "",
    response_model=IncidentListResponse
)
async def get_incidents(db: Database,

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

    return await incident_service.get_all_incidents(db,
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
async def get_incident(db: Database, incident_id: UUID):

    incident = await incident_service.get_incident_by_id(db,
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
async def update_incident(db: Database,
    incident_id: UUID,
    incident_update: IncidentUpdate
):

    updated_incident = await incident_service.update_incident(db,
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
async def delete_incident(db: Database, incident_id: UUID):

    deleted = await incident_service.delete_incident(db,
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