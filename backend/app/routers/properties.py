import secrets
from datetime import date
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models import Allocation, Bed, Building, Floor, Room, User
from app.schemas import (
    BedCreate,
    BedOut,
    BedStatusUpdate,
    BuildingCreate,
    BuildingOut,
    FloorCreate,
    FloorOut,
    RoomCreate,
    RoomOut,
    RoomStatusUpdate,
)
from app.security import get_current_user, require_roles
from app.services.allocation_service import _dates_overlap, sync_bed_and_room_status
from app.services.qr_service import build_room_qr_url, generate_room_qr_png

router = APIRouter(prefix="/api/properties", tags=["Properties & Beds"])


@router.get("/buildings", response_model=list[BuildingOut])
def list_buildings(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(Building).order_by(Building.code.asc()).all()


@router.post("/buildings", response_model=BuildingOut, status_code=status.HTTP_201_CREATED)
def create_building(
    payload: BuildingCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    code = payload.code.strip().upper()
    if db.query(Building).filter(Building.code == code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Building code '{code}' already exists.")
    bld = Building(**{**payload.model_dump(), "code": code})
    db.add(bld)
    db.commit()
    db.refresh(bld)
    return bld


@router.get("/tree")
def get_property_tree(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """Return full Building -> Floor -> Room -> Bed hierarchy with live occupancy counts."""
    buildings = (
        db.query(Building)
        .options(
            joinedload(Building.floors)
            .joinedload(Floor.rooms)
            .joinedload(Room.beds)
            .joinedload(Bed.allocations)
            .joinedload(Allocation.resident)
        )
        .order_by(Building.code.asc())
        .all()
    )

    result = []
    for b in buildings:
        b_total = 0
        b_occ = 0
        floors_out = []
        for f in sorted(b.floors, key=lambda x: x.floor_number):
            rooms_out = []
            for r in sorted(f.rooms, key=lambda x: x.room_number):
                eff_gender = b.gender_policy if r.gender_policy == "Inherit" else r.gender_policy
                beds_out = []
                for bed in sorted(r.beds, key=lambda x: x.bed_code):
                    b_total += 1
                    if bed.status == "Occupied":
                        b_occ += 1
                    current_resident = None
                    for a in bed.allocations:
                        if a.status in ("Checked In", "Reserved"):
                            current_resident = {
                                "allocation_id": a.id,
                                "resident_id": a.resident_id,
                                "full_name": a.resident.full_name,
                                "employee_id": a.resident.employee_id,
                                "department": a.resident.department,
                                "status": a.status,
                                "start_date": str(a.start_date),
                                "end_date": str(a.end_date) if a.end_date else None,
                            }
                            break
                    beds_out.append({
                        "id": bed.id,
                        "bed_code": bed.bed_code,
                        "label": bed.label,
                        "status": bed.status,
                        "current_resident": current_resident,
                    })
                rooms_out.append({
                    "id": r.id,
                    "room_number": r.room_number,
                    "room_type": r.room_type,
                    "capacity": r.capacity,
                    "monthly_rent": r.monthly_rent,
                    "amenities": r.amenities,
                    "gender_policy": r.gender_policy,
                    "effective_gender_policy": eff_gender,
                    "status": r.status,
                    "qr_token": r.qr_token,
                    "qr_url": build_room_qr_url(r.qr_token),
                    "beds": beds_out,
                })
            floors_out.append({
                "id": f.id,
                "floor_number": f.floor_number,
                "label": f.label,
                "rooms": rooms_out,
            })
        result.append({
            "id": b.id,
            "code": b.code,
            "name": b.name,
            "address": b.address,
            "gender_policy": b.gender_policy,
            "worksite_name": b.worksite_name,
            "distance_to_worksite_km": b.distance_to_worksite_km,
            "total_beds": b_total,
            "occupied_beds": b_occ,
            "occupancy_pct": round((b_occ / b_total) * 100, 1) if b_total else 0.0,
            "floors": floors_out,
        })
    return result


@router.post("/floors", response_model=FloorOut, status_code=status.HTTP_201_CREATED)
def create_floor(
    payload: FloorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    bld = db.query(Building).filter(Building.id == payload.building_id).first()
    if not bld:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Building not found.")
    dup = (
        db.query(Floor)
        .filter(Floor.building_id == payload.building_id, Floor.floor_number == payload.floor_number)
        .first()
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Floor number already exists in this building.")
    floor = Floor(**payload.model_dump())
    db.add(floor)
    db.commit()
    db.refresh(floor)
    return floor


@router.post("/rooms", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(
    payload: RoomCreate,
    auto_create_beds: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    floor = db.query(Floor).filter(Floor.id == payload.floor_id).first()
    if not floor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Floor not found.")
    dup = (
        db.query(Room)
        .filter(Room.floor_id == payload.floor_id, Room.room_number == payload.room_number.strip())
        .first()
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Room number already exists on this floor.")

    room = Room(
        **payload.model_dump(),
        qr_token=f"qr-{payload.room_number.strip().lower()}-{secrets.token_hex(4)}",
    )
    db.add(room)
    db.flush()

    if auto_create_beds:
        bed_status = "Under Maintenance" if room.status == "Under Maintenance" else "Available"
        for i in range(1, room.capacity + 1):
            db.add(Bed(
                room_id=room.id,
                bed_code=f"{room.room_number}-{i}",
                label=f"Bed {i}",
                status=bed_status,
            ))

    db.commit()
    db.refresh(room)
    return room


@router.patch("/rooms/{room_id}/status", response_model=RoomOut)
def update_room_status(
    room_id: int,
    payload: RoomStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")

    if payload.status == "Under Maintenance":
        has_occupied = any(b.status == "Occupied" for b in room.beds)
        if has_occupied:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot mark room Under Maintenance while beds are actively Occupied. Transfer or check out residents first.",
            )
        room.status = "Under Maintenance"
        for b in room.beds:
            b.status = "Under Maintenance"
    else:
        room.status = payload.status
        for b in room.beds:
            if b.status == "Under Maintenance":
                b.status = "Available"
            sync_bed_and_room_status(db, b)

    db.commit()
    db.refresh(room)
    return room


@router.post("/beds", response_model=BedOut, status_code=status.HTTP_201_CREATED)
def create_bed(
    payload: BedCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    room = db.query(Room).filter(Room.id == payload.room_id).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    if len(room.beds) >= room.capacity:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Room {room.room_number} is already at capacity ({room.capacity} beds).",
        )
    bed = Bed(**payload.model_dump())
    db.add(bed)
    db.commit()
    db.refresh(bed)
    return bed


@router.patch("/beds/{bed_id}/status", response_model=BedOut)
def update_bed_status(
    bed_id: int,
    payload: BedStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    bed = db.query(Bed).filter(Bed.id == bed_id).first()
    if not bed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bed not found.")
    if payload.status == "Under Maintenance" and bed.status == "Occupied":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot set an Occupied bed to Under Maintenance.",
        )
    bed.status = payload.status
    sync_bed_and_room_status(db, bed)
    db.commit()
    db.refresh(bed)
    return bed


@router.get("/vacant-beds")
def search_vacant_beds(
    building_code: str | None = None,
    room_type: str | None = None,
    gender: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Search vacant beds by building, room type, gender policy, and optional date range."""
    if start_date and end_date and end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date cannot be earlier than start_date.",
        )

    beds = (
        db.query(Bed)
        .options(
            joinedload(Bed.room)
            .joinedload(Room.floor)
            .joinedload(Floor.building),
            joinedload(Bed.allocations),
        )
        .all()
    )

    check_start = start_date or date.today()
    check_end = end_date or check_start

    matches = []
    for bed in beds:
        room = bed.room
        building = room.floor.building

        if room.status == "Under Maintenance" or bed.status == "Under Maintenance":
            continue
        if building_code and building.code.upper() != building_code.strip().upper():
            continue
        if room_type and room.room_type.lower() != room_type.strip().lower():
            continue

        if gender:
            g = gender.strip().title()
            if building.gender_policy in ("Male", "Female") and building.gender_policy != g:
                continue
            if room.gender_policy in ("Male", "Female") and room.gender_policy != g:
                continue

        overlaps = any(
            a.status != "Cancelled" and _dates_overlap(check_start, check_end, a.start_date, a.end_date)
            for a in bed.allocations
        )
        if overlaps:
            continue

        eff_policy = building.gender_policy if room.gender_policy == "Inherit" else room.gender_policy
        matches.append({
            "bed_id": bed.id,
            "bed_code": bed.bed_code,
            "bed_label": bed.label,
            "bed_status": bed.status,
            "room_id": room.id,
            "room_number": room.room_number,
            "room_type": room.room_type,
            "capacity": room.capacity,
            "monthly_rent": room.monthly_rent,
            "amenities": room.amenities,
            "effective_gender_policy": eff_policy,
            "floor_number": room.floor.floor_number,
            "building_id": building.id,
            "building_code": building.code,
            "building_name": building.name,
            "worksite_name": building.worksite_name,
            "distance_to_worksite_km": building.distance_to_worksite_km,
        })

    return {"count": len(matches), "beds": matches}


def _resolve_qr_base_url(request: Request, explicit_base: str | None) -> str:
    if explicit_base and explicit_base.startswith(("http://", "https://")):
        return explicit_base.rstrip("/")
    configured = get_settings().public_app_url.rstrip("/")
    if not any(h in configured for h in ("localhost", "127.0.0.1")):
        return configured
    origin = request.headers.get("origin") or request.headers.get("referer")
    if origin and origin.startswith(("http://", "https://")):
        parsed = urlparse(origin)
        if parsed.hostname not in (None, "localhost", "127.0.0.1"):
            return f"{parsed.scheme}://{parsed.netloc}"
    return configured


@router.get("/rooms/{room_id}/qr")
def get_room_qr_code(
    room_id: int,
    request: Request,
    base_url: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Bonus: Return a downloadable/embeddable PNG QR code for room maintenance requests."""
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    effective_base = _resolve_qr_base_url(request, base_url)
    png_bytes = generate_room_qr_png(room.qr_token, base_url=effective_base)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="room-{room.room_number}-qr.png"'},
    )


@router.get("/qr/{qr_token}")
def resolve_room_by_qr(qr_token: str, db: Session = Depends(get_db)):
    """Bonus: Publicly resolve room metadata when a resident scans a room's QR code."""
    room = (
        db.query(Room)
        .options(joinedload(Room.floor).joinedload(Floor.building), joinedload(Room.beds))
        .filter(Room.qr_token == qr_token)
        .first()
    )
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or expired room QR token.")
    return {
        "room_id": room.id,
        "room_number": room.room_number,
        "room_type": room.room_type,
        "floor_label": room.floor.label,
        "building_code": room.floor.building.code,
        "building_name": room.floor.building.name,
        "beds": [{"id": b.id, "bed_code": b.bed_code, "label": b.label} for b in room.beds],
    }
