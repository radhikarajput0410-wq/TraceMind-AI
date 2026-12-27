from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.incident import Incident


async def find(db: AsyncSession, incident_id: UUID, *, lock=False):
    return await db.get(Incident, incident_id, with_for_update=lock)


async def page(db: AsyncSession, severity, incident_status, service_name, offset, limit):
    filters = []
    if severity is not None:
        filters.append(Incident.severity == severity)
    if incident_status is not None:
        filters.append(Incident.status == incident_status)
    if service_name is not None:
        filters.append(Incident.service_name == service_name.strip().lower())

    total = await db.scalar(select(func.count()).select_from(Incident).where(*filters))
    query = (
        select(Incident).where(*filters)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .offset(offset).limit(limit)
    )
    return total, (await db.scalars(query)).all()
