from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Bed, Floor, MaintenanceRequest, Room, Technician, User
from app.schemas import (
    MaintenanceAssign,
    MaintenanceCreate,
    MaintenanceOut,
    MaintenanceStatusUpdate,
    TechnicianCreate,
    TechnicianOut,
)
from app.security import get_current_user, require_roles

router = APIRouter(prefix="/api/maintenance", tags=["Maintenance"])


def _serialize_ticket(t: MaintenanceRequest) -> MaintenanceOut:
    room = t.room
    bld = room.floor.building
    bed_code = None
    if t.bed_id:
        bed = next((b for b in room.beds if b.id == t.bed_id), None)
        bed_code = bed.bed_code if bed else None

    return MaintenanceOut(
        id=t.id,
        room_id=t.room_id,
        room_number=room.room_number,
        building_code=bld.code,
        bed_id=t.bed_id,
        bed_code=bed_code,
        resident_id=t.resident_id,
        resident_name=t.resident.full_name if t.resident else None,
        technician_id=t.technician_id,
        technician_name=t.technician.name if t.technician else None,
        title=t.title,
        description=t.description,
        category=t.category,
        priority=t.priority,
        status=t.status,
        source=t.source,
        resolution_notes=t.resolution_notes,
        created_at=t.created_at,
        updated_at=t.updated_at,
        closed_at=t.closed_at,
    )


def _load_tickets_query(db: Session):
    return db.query(MaintenanceRequest).options(
        joinedload(MaintenanceRequest.room)
        .joinedload(Room.floor)
        .joinedload(Floor.building),
        joinedload(MaintenanceRequest.room).joinedload(Room.beds),
        joinedload(MaintenanceRequest.resident),
        joinedload(MaintenanceRequest.technician),
    )


@router.get("/technicians", response_model=list[TechnicianOut])
def list_technicians(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(Technician).filter(Technician.is_active.is_(True)).order_by(Technician.name.asc()).all()


@router.post("/technicians", response_model=TechnicianOut, status_code=status.HTTP_201_CREATED)
def create_technician(
    payload: TechnicianCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    tech = Technician(**payload.model_dump())
    db.add(tech)
    db.commit()
    db.refresh(tech)
    return tech


@router.get("", response_model=list[MaintenanceOut])
def list_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_tickets_query(db)
    if current_user.role == "resident":
        if not current_user.resident_profile:
            return []
        q = q.filter(MaintenanceRequest.resident_id == current_user.resident_profile.id)
    if status_filter:
        q = q.filter(MaintenanceRequest.status == status_filter)
    if priority:
        q = q.filter(MaintenanceRequest.priority == priority)
    tickets = q.order_by(MaintenanceRequest.created_at.desc()).all()
    return [_serialize_ticket(t) for t in tickets]


@router.post("", response_model=MaintenanceOut, status_code=status.HTTP_201_CREATED)
def create_request(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    room = db.query(Room).filter(Room.id == payload.room_id).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    if payload.bed_id is not None:
        bed = db.query(Bed).filter(Bed.id == payload.bed_id, Bed.room_id == room.id).first()
        if not bed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Specified bed does not belong to the selected room.",
            )

    resident_id = payload.resident_id
    if current_user.role == "resident":
        resident_id = current_user.resident_profile.id if current_user.resident_profile else None

    ticket = MaintenanceRequest(
        room_id=payload.room_id,
        bed_id=payload.bed_id,
        resident_id=resident_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category,
        priority=payload.priority,
        status="Open",
        source=payload.source,
    )
    db.add(ticket)
    db.commit()
    loaded = _load_tickets_query(db).filter(MaintenanceRequest.id == ticket.id).first()
    return _serialize_ticket(loaded)


@router.patch("/{ticket_id}/assign", response_model=MaintenanceOut)
def assign_technician(
    ticket_id: int,
    payload: MaintenanceAssign,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    ticket = db.query(MaintenanceRequest).filter(MaintenanceRequest.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Maintenance request not found.")
    tech = db.query(Technician).filter(Technician.id == payload.technician_id, Technician.is_active.is_(True)).first()
    if not tech:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active technician not found.")

    ticket.technician_id = tech.id
    if ticket.status == "Open":
        ticket.status = "Assigned"
    ticket.updated_at = datetime.utcnow()
    db.commit()
    loaded = _load_tickets_query(db).filter(MaintenanceRequest.id == ticket.id).first()
    return _serialize_ticket(loaded)


@router.patch("/{ticket_id}/status", response_model=MaintenanceOut)
def update_ticket_status(
    ticket_id: int,
    payload: MaintenanceStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    ticket = db.query(MaintenanceRequest).filter(MaintenanceRequest.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Maintenance request not found.")

    if payload.status in ("Assigned", "In Progress") and ticket.technician_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Assign a technician before moving ticket to Assigned or In Progress.",
        )

    ticket.status = payload.status
    if payload.resolution_notes:
        ticket.resolution_notes = payload.resolution_notes.strip()
    ticket.updated_at = datetime.utcnow()
    if payload.status in ("Resolved", "Closed"):
        ticket.closed_at = datetime.utcnow()

    db.commit()
    loaded = _load_tickets_query(db).filter(MaintenanceRequest.id == ticket.id).first()
    return _serialize_ticket(loaded)
