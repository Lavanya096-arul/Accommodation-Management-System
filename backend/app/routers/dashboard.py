from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Allocation,
    Bed,
    Building,
    Floor,
    MaintenanceRequest,
    Resident,
    Room,
    User,
)
from app.security import require_roles

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard_metrics(
    checkout_days: int = Query(default=45, ge=1, le=180),
    expiry_days: int = Query(default=60, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    today = date.today()
    checkout_cutoff = today + timedelta(days=checkout_days)
    expiry_cutoff = today + timedelta(days=expiry_days)

    buildings = (
        db.query(Building)
        .options(
            joinedload(Building.floors)
            .joinedload(Floor.rooms)
            .joinedload(Room.beds)
        )
        .order_by(Building.code.asc())
        .all()
    )

    building_stats = []
    total_beds = 0
    total_occupied = 0
    total_vacant = 0
    total_maintenance_beds = 0

    for b in buildings:
        b_total = 0
        b_occ = 0
        b_vacant = 0
        b_maint = 0
        for f in b.floors:
            for r in f.rooms:
                for bed in r.beds:
                    b_total += 1
                    if bed.status == "Occupied":
                        b_occ += 1
                    elif bed.status == "Under Maintenance" or r.status == "Under Maintenance":
                        b_maint += 1
                    elif bed.status == "Available":
                        b_vacant += 1

        total_beds += b_total
        total_occupied += b_occ
        total_vacant += b_vacant
        total_maintenance_beds += b_maint
        building_stats.append({
            "building_id": b.id,
            "code": b.code,
            "name": b.name,
            "gender_policy": b.gender_policy,
            "total_beds": b_total,
            "occupied_beds": b_occ,
            "vacant_beds": b_vacant,
            "maintenance_beds": b_maint,
            "occupancy_pct": round((b_occ / b_total) * 100, 1) if b_total else 0.0,
        })

    # Upcoming check-outs (allocations ending within checkout_days or contracts ending soon)
    upcoming_allocs = (
        db.query(Allocation)
        .options(
            joinedload(Allocation.resident),
            joinedload(Allocation.bed).joinedload(Bed.room).joinedload(Room.floor).joinedload(Floor.building),
        )
        .filter(Allocation.status.in_(["Checked In", "Reserved"]))
        .filter(Allocation.end_date.isnot(None))
        .filter(Allocation.end_date >= today, Allocation.end_date <= checkout_cutoff)
        .order_by(Allocation.end_date.asc())
        .all()
    )

    upcoming_checkouts = [
        {
            "allocation_id": a.id,
            "resident_id": a.resident_id,
            "resident_name": a.resident.full_name,
            "employee_id": a.resident.employee_id,
            "department": a.resident.department,
            "bed_code": a.bed.bed_code,
            "room_number": a.bed.room.room_number,
            "building_code": a.bed.room.floor.building.code,
            "end_date": str(a.end_date),
            "days_remaining": (a.end_date - today).days,
        }
        for a in upcoming_allocs
    ]

    open_tickets = (
        db.query(MaintenanceRequest)
        .options(
            joinedload(MaintenanceRequest.room).joinedload(Room.floor).joinedload(Floor.building),
            joinedload(MaintenanceRequest.technician),
        )
        .filter(MaintenanceRequest.status.in_(["Open", "Assigned", "In Progress"]))
        .order_by(MaintenanceRequest.created_at.desc())
        .all()
    )

    open_maintenance = [
        {
            "id": t.id,
            "title": t.title,
            "room_number": t.room.room_number,
            "building_code": t.room.floor.building.code,
            "priority": t.priority,
            "status": t.status,
            "source": t.source,
            "technician_name": t.technician.name if t.technician else "Unassigned",
            "created_at": t.created_at.isoformat(),
        }
        for t in open_tickets
    ]

    # Document expiry alerts count & top items
    active_residents = db.query(Resident).filter(Resident.status != "Checked Out").all()
    expiry_alerts = []
    for r in active_residents:
        for doc_type, exp_dt, doc_num in [
            ("Visa", r.visa_expiry, r.visa_number),
            ("National ID", r.id_expiry, r.national_id_number),
        ]:
            if exp_dt and exp_dt <= expiry_cutoff:
                days_left = (exp_dt - today).days
                expiry_alerts.append({
                    "resident_id": r.id,
                    "employee_id": r.employee_id,
                    "full_name": r.full_name,
                    "document_type": doc_type,
                    "document_number": doc_num,
                    "expiry_date": str(exp_dt),
                    "days_remaining": days_left,
                })
    expiry_alerts.sort(key=lambda x: x["days_remaining"])

    return {
        "summary": {
            "total_beds": total_beds,
            "occupied_beds": total_occupied,
            "vacant_beds": total_vacant,
            "maintenance_beds": total_maintenance_beds,
            "overall_occupancy_pct": round((total_occupied / total_beds) * 100, 1) if total_beds else 0.0,
            "open_maintenance_count": len(open_maintenance),
            "upcoming_checkouts_count": len(upcoming_checkouts),
            "expiring_documents_count": len(expiry_alerts),
            "active_residents_count": len(active_residents),
        },
        "buildings": building_stats,
        "upcoming_checkouts": upcoming_checkouts,
        "open_maintenance": open_maintenance,
        "document_expiry_alerts": expiry_alerts,
    }
