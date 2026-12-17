import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Allocation, Bed, Floor, InventoryHandover, Room, User
from app.schemas import (
    AllocationCreate,
    AllocationOut,
    CheckInRequest,
    CheckOutRequest,
    HandoverOut,
    TransferRequest,
)
from app.security import get_current_user, require_roles
from app.services.allocation_service import (
    check_in_allocation,
    check_out_allocation,
    create_allocation,
    transfer_allocation,
)

router = APIRouter(prefix="/api/allocations", tags=["Allocations & Handovers"])


def _serialize_allocation(alloc: Allocation) -> AllocationOut:
    bed = alloc.bed
    room = bed.room
    bld = room.floor.building
    handovers_out = []
    for h in sorted(alloc.handovers, key=lambda x: (x.handover_date, x.id)):
        try:
            items = json.loads(h.furniture_items or "[]")
        except json.JSONDecodeError:
            items = []
        handovers_out.append(
            HandoverOut(
                id=h.id,
                allocation_id=h.allocation_id,
                handover_type=h.handover_type,
                handover_date=h.handover_date,
                keys_count=h.keys_count,
                key_card_issued=h.key_card_issued,
                furniture_items=items,
                remarks=h.remarks,
                recorded_by=h.recorded_by,
            )
        )

    return AllocationOut(
        id=alloc.id,
        resident_id=alloc.resident_id,
        resident_name=alloc.resident.full_name,
        resident_employee_id=alloc.resident.employee_id,
        resident_department=alloc.resident.department,
        bed_id=alloc.bed_id,
        bed_code=bed.bed_code,
        room_id=room.id,
        room_number=room.room_number,
        building_code=bld.code,
        building_name=bld.name,
        start_date=alloc.start_date,
        end_date=alloc.end_date,
        check_in_date=alloc.check_in_date,
        check_out_date=alloc.check_out_date,
        monthly_rate=alloc.monthly_rate,
        status=alloc.status,
        notes=alloc.notes,
        handovers=handovers_out,
    )


def _load_allocation_query(db: Session):
    return db.query(Allocation).options(
        joinedload(Allocation.resident),
        joinedload(Allocation.handovers),
        joinedload(Allocation.bed)
        .joinedload(Bed.room)
        .joinedload(Room.floor)
        .joinedload(Floor.building),
    )


@router.get("", response_model=list[AllocationOut])
def list_allocations(
    status_filter: str | None = Query(default=None, alias="status"),
    resident_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_allocation_query(db)
    if current_user.role == "resident":
        if not current_user.resident_profile:
            return []
        q = q.filter(Allocation.resident_id == current_user.resident_profile.id)
    elif resident_id is not None:
        q = q.filter(Allocation.resident_id == resident_id)

    if status_filter:
        q = q.filter(Allocation.status == status_filter)

    rows = q.order_by(Allocation.id.desc()).all()
    return [_serialize_allocation(a) for a in rows]


@router.post("", response_model=AllocationOut, status_code=status.HTTP_201_CREATED)
def assign_bed(
    payload: AllocationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    alloc = create_allocation(db, payload, actor_name=current_user.full_name)
    loaded = _load_allocation_query(db).filter(Allocation.id == alloc.id).first()
    return _serialize_allocation(loaded)


@router.post("/{allocation_id}/check-in", response_model=AllocationOut)
def check_in(
    allocation_id: int,
    payload: CheckInRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    alloc = check_in_allocation(db, allocation_id, payload, actor_name=current_user.full_name)
    loaded = _load_allocation_query(db).filter(Allocation.id == alloc.id).first()
    return _serialize_allocation(loaded)


@router.post("/{allocation_id}/check-out", response_model=AllocationOut)
def check_out(
    allocation_id: int,
    payload: CheckOutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    alloc = check_out_allocation(db, allocation_id, payload, actor_name=current_user.full_name)
    loaded = _load_allocation_query(db).filter(Allocation.id == alloc.id).first()
    return _serialize_allocation(loaded)


@router.post("/{allocation_id}/transfer", response_model=AllocationOut)
def transfer(
    allocation_id: int,
    payload: TransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    new_alloc = transfer_allocation(db, allocation_id, payload, actor_name=current_user.full_name)
    loaded = _load_allocation_query(db).filter(Allocation.id == new_alloc.id).first()
    return _serialize_allocation(loaded)
