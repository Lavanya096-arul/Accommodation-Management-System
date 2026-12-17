import json
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Allocation, Bed, InventoryHandover, Resident, Room
from app.schemas import (
    AllocationCreate,
    CheckInRequest,
    CheckOutRequest,
    TransferRequest,
)


def _dates_overlap(s1: date, e1: date | None, s2: date, e2: date | None) -> bool:
    eff_e1 = e1 or date.max
    eff_e2 = e2 or date.max
    return s1 <= eff_e2 and s2 <= eff_e1


def validate_bed_policy_and_availability(
    db: Session,
    resident: Resident,
    bed: Bed,
    start_date: date,
    end_date: date | None,
    exclude_allocation_id: int | None = None,
) -> None:
    """Enforce maintenance locks, building/room gender policies, and zero overlapping dates."""
    if end_date is not None and end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End date / check-out date cannot be earlier than start date / check-in date.",
        )

    room: Room = bed.room
    building = room.floor.building

    # 1. Maintenance lock
    if room.status == "Under Maintenance" or bed.status == "Under Maintenance":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bed {bed.bed_code} (Room {room.room_number}) is Under Maintenance and cannot be allocated.",
        )

    # 2. Building & room gender policies
    if building.gender_policy in ("Male", "Female") and resident.gender != building.gender_policy:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Gender policy violation: Building {building.code} ({building.name}) "
                f"is restricted to {building.gender_policy} residents."
            ),
        )
    if room.gender_policy in ("Male", "Female") and resident.gender != room.gender_policy:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Gender policy violation: Room {room.room_number} "
                f"is restricted to {room.gender_policy} residents."
            ),
        )

    # 3. Bed date-overlap check (never hold two residents on the same dates)
    bed_allocs_q = (
        db.query(Allocation)
        .filter(Allocation.bed_id == bed.id)
        .filter(Allocation.status != "Cancelled")
    )
    if exclude_allocation_id is not None:
        bed_allocs_q = bed_allocs_q.filter(Allocation.id != exclude_allocation_id)

    for existing in bed_allocs_q.all():
        if _dates_overlap(start_date, end_date, existing.start_date, existing.end_date):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Bed {bed.bed_code} already has an overlapping allocation "
                    f"({existing.start_date} to {existing.end_date or 'open-ended'}) "
                    f"for resident ID {existing.resident_id}."
                ),
            )

    # 4. Prevent a single resident from holding overlapping active allocations on multiple beds
    res_allocs_q = (
        db.query(Allocation)
        .filter(Allocation.resident_id == resident.id)
        .filter(Allocation.status.in_(["Reserved", "Checked In"]))
    )
    if exclude_allocation_id is not None:
        res_allocs_q = res_allocs_q.filter(Allocation.id != exclude_allocation_id)

    for existing in res_allocs_q.all():
        if _dates_overlap(start_date, end_date, existing.start_date, existing.end_date):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Resident {resident.full_name} already has an active allocation "
                    f"(#{existing.id}) overlapping these dates. Use transfer instead."
                ),
            )


def sync_bed_and_room_status(db: Session, bed: Bed) -> None:
    """Keep bed & room status synchronized with current-date allocations without overriding Under Maintenance."""
    room = bed.room
    today = date.today()

    if bed.status != "Under Maintenance":
        active = (
            db.query(Allocation)
            .filter(Allocation.bed_id == bed.id)
            .filter(Allocation.status.in_(["Checked In", "Reserved"]))
            .all()
        )
        new_bed_status = "Available"
        for a in active:
            eff_end = a.end_date or date.max
            if a.status == "Checked In" and a.start_date <= today <= eff_end:
                new_bed_status = "Occupied"
                break
            if a.status == "Reserved" and today <= eff_end:
                new_bed_status = "Reserved"
        bed.status = new_bed_status

    if room.status != "Under Maintenance":
        statuses = [b.status for b in room.beds]
        if statuses and all(s == "Occupied" for s in statuses):
            room.status = "Occupied"
        elif statuses and all(s == "Under Maintenance" for s in statuses):
            room.status = "Under Maintenance"
        elif any(s == "Reserved" for s in statuses) and not any(s == "Available" for s in statuses):
            room.status = "Reserved"
        else:
            room.status = "Available"


def create_allocation(db: Session, payload: AllocationCreate, actor_name: str) -> Allocation:
    resident = db.query(Resident).filter(Resident.id == payload.resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")

    # PostgreSQL row lock serializes allocation attempts targeting this bed.
    # The second transaction rechecks overlaps after the first commits.
    bed = db.query(Bed).filter(Bed.id == payload.bed_id).with_for_update().first()
    if not bed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bed not found.")

    effective_end = payload.end_date or resident.contract_end
    validate_bed_policy_and_availability(db, resident, bed, payload.start_date, effective_end)

    rate = payload.monthly_rate if payload.monthly_rate is not None else bed.room.monthly_rent
    initial_status = "Checked In" if payload.check_in_now else "Reserved"

    allocation = Allocation(
        resident_id=resident.id,
        bed_id=bed.id,
        start_date=payload.start_date,
        end_date=effective_end,
        check_in_date=payload.start_date if payload.check_in_now else None,
        monthly_rate=rate,
        status=initial_status,
        notes=payload.notes,
    )
    db.add(allocation)
    db.flush()

    if payload.check_in_now:
        resident.status = "Active"
        db.add(InventoryHandover(
            allocation_id=allocation.id,
            handover_type="Check-In",
            handover_date=payload.start_date,
            keys_count=payload.keys_count,
            key_card_issued=payload.key_card_issued,
            furniture_items=json.dumps([item.model_dump() for item in payload.furniture_items]),
            remarks="Check-in handover recorded at allocation.",
            recorded_by=actor_name,
        ))

    sync_bed_and_room_status(db, bed)
    db.commit()
    db.refresh(allocation)
    return allocation


def check_in_allocation(
    db: Session,
    allocation_id: int,
    payload: CheckInRequest,
    actor_name: str,
) -> Allocation:
    alloc = db.query(Allocation).filter(Allocation.id == allocation_id).with_for_update().first()
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc.status != "Reserved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only Reserved allocations can be checked in (current status: {alloc.status}).",
        )
    if alloc.end_date is not None and payload.check_in_date > alloc.end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Check-in date cannot be later than allocation end date.",
        )
    if alloc.bed.status == "Under Maintenance" or alloc.bed.room.status == "Under Maintenance":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot check in: room or bed is currently Under Maintenance.",
        )

    bed = db.query(Bed).filter(Bed.id == alloc.bed_id).with_for_update().first()
    new_start = min(alloc.start_date, payload.check_in_date)
    validate_bed_policy_and_availability(
        db, alloc.resident, bed, new_start, alloc.end_date, exclude_allocation_id=alloc.id
    )
    alloc.check_in_date = payload.check_in_date
    alloc.start_date = new_start
    alloc.status = "Checked In"
    alloc.resident.status = "Active"

    items = payload.furniture_items or [
        {"item": "Bed & Mattress", "condition": "Good"},
        {"item": "Wardrobe", "condition": "Good"},
        {"item": "Desk & Chair", "condition": "Good"},
    ]
    serialized_items = [i.model_dump() if hasattr(i, "model_dump") else i for i in items]

    db.add(InventoryHandover(
        allocation_id=alloc.id,
        handover_type="Check-In",
        handover_date=payload.check_in_date,
        keys_count=payload.keys_count,
        key_card_issued=payload.key_card_issued,
        furniture_items=json.dumps(serialized_items),
        remarks=payload.remarks,
        recorded_by=actor_name,
    ))

    sync_bed_and_room_status(db, alloc.bed)
    db.commit()
    db.refresh(alloc)
    return alloc


def check_out_allocation(
    db: Session,
    allocation_id: int,
    payload: CheckOutRequest,
    actor_name: str,
) -> Allocation:
    alloc = db.query(Allocation).filter(Allocation.id == allocation_id).with_for_update().first()
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc.status not in ("Checked In", "Reserved"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Allocation cannot be checked out from status '{alloc.status}'.",
        )

    effective_check_in = alloc.check_in_date or alloc.start_date
    if payload.check_out_date < effective_check_in:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Check-out date ({payload.check_out_date}) cannot be before "
                f"check-in date ({effective_check_in})."
            ),
        )

    alloc.check_out_date = payload.check_out_date
    alloc.end_date = payload.check_out_date
    alloc.status = "Checked Out"
    alloc.resident.status = "Checked Out"

    items = payload.furniture_items or [
        {"item": "Bed & Mattress", "condition": "Good"},
        {"item": "Wardrobe", "condition": "Good"},
        {"item": "Desk & Chair", "condition": "Good"},
    ]
    serialized_items = [i.model_dump() if hasattr(i, "model_dump") else i for i in items]

    db.add(InventoryHandover(
        allocation_id=alloc.id,
        handover_type="Check-Out",
        handover_date=payload.check_out_date,
        keys_count=payload.keys_count,
        key_card_issued=payload.key_card_issued,
        furniture_items=json.dumps(serialized_items),
        remarks=payload.remarks,
        recorded_by=actor_name,
    ))

    sync_bed_and_room_status(db, alloc.bed)
    db.commit()
    db.refresh(alloc)
    return alloc


def transfer_allocation(
    db: Session,
    allocation_id: int,
    payload: TransferRequest,
    actor_name: str,
) -> Allocation:
    old_alloc = db.query(Allocation).filter(Allocation.id == allocation_id).with_for_update().first()
    if not old_alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source allocation not found.")
    if old_alloc.status not in ("Checked In", "Reserved"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transfer an allocation with status '{old_alloc.status}'.",
        )
    if old_alloc.bed_id == payload.target_bed_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Target bed must be different from the current bed.",
        )

    effective_start = old_alloc.check_in_date or old_alloc.start_date
    if payload.transfer_date < effective_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transfer date cannot be earlier than current check-in / start date.",
        )

    target_bed = db.query(Bed).filter(Bed.id == payload.target_bed_id).with_for_update().first()
    if not target_bed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target bed not found.")

    new_end = payload.new_end_date or old_alloc.end_date or old_alloc.resident.contract_end
    validate_bed_policy_and_availability(
        db,
        old_alloc.resident,
        target_bed,
        payload.transfer_date,
        new_end,
        exclude_allocation_id=old_alloc.id,
    )

    # Close old allocation cleanly on the day before transfer (or cancel if same-day move)
    if payload.transfer_date == effective_start:
        old_alloc.status = "Cancelled"
        old_alloc.end_date = payload.transfer_date
        old_alloc.check_out_date = payload.transfer_date
    else:
        close_day = max(old_alloc.start_date, payload.transfer_date - timedelta(days=1))
        old_alloc.end_date = close_day
        old_alloc.check_out_date = close_day
        old_alloc.status = "Transferred"

    items = payload.furniture_items or [
        {"item": "Bed & Mattress", "condition": "Good"},
        {"item": "Wardrobe", "condition": "Good"},
        {"item": "Desk & Chair", "condition": "Good"},
    ]
    serialized_items = [i.model_dump() if hasattr(i, "model_dump") else i for i in items]

    db.add(InventoryHandover(
        allocation_id=old_alloc.id,
        handover_type="Check-Out",
        handover_date=payload.transfer_date,
        keys_count=payload.keys_count,
        key_card_issued=payload.key_card_issued,
        furniture_items=json.dumps(serialized_items),
        remarks=f"Transferred to Bed {target_bed.bed_code}. {payload.remarks}".strip(),
        recorded_by=actor_name,
    ))

    new_alloc = Allocation(
        resident_id=old_alloc.resident_id,
        bed_id=target_bed.id,
        start_date=payload.transfer_date,
        end_date=new_end,
        check_in_date=payload.transfer_date,
        monthly_rate=payload.monthly_rate if payload.monthly_rate is not None else target_bed.room.monthly_rent,
        status="Checked In",
        notes=f"Transferred from Bed {old_alloc.bed.bed_code}. {payload.remarks}".strip(),
    )
    db.add(new_alloc)
    db.flush()

    db.add(InventoryHandover(
        allocation_id=new_alloc.id,
        handover_type="Check-In",
        handover_date=payload.transfer_date,
        keys_count=payload.keys_count,
        key_card_issued=payload.key_card_issued,
        furniture_items=json.dumps(serialized_items),
        remarks=f"Check-in via transfer from Bed {old_alloc.bed.bed_code}.",
        recorded_by=actor_name,
    ))

    sync_bed_and_room_status(db, old_alloc.bed)
    sync_bed_and_room_status(db, target_bed)
    db.commit()
    db.refresh(new_alloc)
    return new_alloc
