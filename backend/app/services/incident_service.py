from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.enums import IncidentStatus
from backend.app.models.incident import Incident
from backend.app.repositories import incident_repository as repo
from backend.app.schemas.incident import IncidentCreate, IncidentUpdate, IncidentResponse, IncidentListResponse


def response(row: Incident) -> IncidentResponse:
    return IncidentResponse.model_validate(row, from_attributes=True)


async def create_incident(db: AsyncSession, incident: IncidentCreate):
    async with db.begin():
        row = Incident(**incident.model_dump())
        db.add(row)
        await db.flush()
        return response(row)


async def get_all_incidents(db: AsyncSession, severity, incident_status, service_name, offset, limit):
    total, rows = await repo.page(db, severity, incident_status, service_name, offset, limit)
    return IncidentListResponse(total=total, offset=offset, limit=limit,
                                items=[response(row) for row in rows])


async def get_incident_by_id(db: AsyncSession, incident_id: UUID):
    row = await repo.find(db, incident_id)
    return response(row) if row else None


async def update_incident(db: AsyncSession, incident_id: UUID, incident_update: IncidentUpdate):
    async with db.begin():
        row = await repo.find(db, incident_id, lock=True)
        if row is None:
            return None
        for key, value in incident_update.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        if row.status in (IncidentStatus.RESOLVED, IncidentStatus.CLOSED):
            row.resolved_at = row.resolved_at or datetime.now(timezone.utc)
        else:
            row.resolved_at = None
        await db.flush()
        return response(row)


async def delete_incident(db: AsyncSession, incident_id: UUID):
    async with db.begin():
        row = await repo.find(db, incident_id, lock=True)
        if row is None:
            return False
        await db.delete(row)
        return True
