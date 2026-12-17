from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Allocation, Bed, Floor, MonthlyCharge, Resident, Room, User
from app.schemas import ChargeOut, ChargeStatusUpdate, GenerateChargesRequest
from app.security import get_current_user, require_roles
from app.services.billing_service import generate_monthly_charges

router = APIRouter(prefix="/api/billing", tags=["Billing & Statements"])


def _serialize_charge(ch: MonthlyCharge) -> ChargeOut:
    alloc = ch.allocation
    bed = alloc.bed
    room = bed.room
    bld = room.floor.building
    return ChargeOut(
        id=ch.id,
        resident_id=ch.resident_id,
        resident_name=ch.resident.full_name,
        employee_id=ch.resident.employee_id,
        department=ch.resident.department,
        allocation_id=ch.allocation_id,
        bed_code=bed.bed_code,
        room_number=room.room_number,
        building_code=bld.code,
        billing_month=ch.billing_month,
        charge_type=ch.charge_type,
        base_monthly_rate=ch.base_monthly_rate,
        billable_days=ch.billable_days,
        days_in_month=ch.days_in_month,
        prorated_amount=ch.prorated_amount,
        status=ch.status,
        notes=ch.notes,
    )


def _load_charges_query(db: Session):
    return db.query(MonthlyCharge).options(
        joinedload(MonthlyCharge.resident),
        joinedload(MonthlyCharge.allocation)
        .joinedload(Allocation.bed)
        .joinedload(Bed.room)
        .joinedload(Room.floor)
        .joinedload(Floor.building),
    )


@router.post("/generate", response_model=list[ChargeOut])
def generate_charges(
    payload: GenerateChargesRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    charges = generate_monthly_charges(db, payload.billing_month, payload.charge_type)
    ids = [c.id for c in charges]
    if not ids:
        return []
    rows = _load_charges_query(db).filter(MonthlyCharge.id.in_(ids)).all()
    return [_serialize_charge(c) for c in rows]


@router.get("/charges", response_model=list[ChargeOut])
def list_charges(
    billing_month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    resident_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_charges_query(db)
    if current_user.role == "resident":
        if not current_user.resident_profile:
            return []
        q = q.filter(MonthlyCharge.resident_id == current_user.resident_profile.id)
    elif resident_id is not None:
        q = q.filter(MonthlyCharge.resident_id == resident_id)

    if billing_month:
        q = q.filter(MonthlyCharge.billing_month == billing_month)

    rows = q.order_by(MonthlyCharge.billing_month.desc(), MonthlyCharge.id.desc()).all()
    return [_serialize_charge(c) for c in rows]


@router.get("/statements/{resident_id}/{billing_month}")
def get_monthly_statement(
    resident_id: int,
    billing_month: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")
    if current_user.role == "resident" and resident.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to another resident's statement.")

    rows = (
        _load_charges_query(db)
        .filter(
            MonthlyCharge.resident_id == resident_id,
            MonthlyCharge.billing_month == billing_month,
        )
        .all()
    )
    items = [_serialize_charge(c) for c in rows]
    total_amount = round(sum(i.prorated_amount for i in items), 2)
    return {
        "resident": {
            "id": resident.id,
            "employee_id": resident.employee_id,
            "full_name": resident.full_name,
            "department": resident.department,
            "email": resident.email,
        },
        "billing_month": billing_month,
        "line_items": items,
        "total_amount": total_amount,
    }


@router.patch("/charges/{charge_id}", response_model=ChargeOut)
def update_charge_status(
    charge_id: int,
    payload: ChargeStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    charge = db.query(MonthlyCharge).filter(MonthlyCharge.id == charge_id).first()
    if not charge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Charge record not found.")
    charge.status = payload.status
    db.commit()
    loaded = _load_charges_query(db).filter(MonthlyCharge.id == charge.id).first()
    return _serialize_charge(loaded)
