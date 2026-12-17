from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Resident, User
from app.schemas import ResidentAccountCreate, ResidentCreate, ResidentOut, ResidentUpdate
from app.security import get_current_user, hash_password, require_roles
from app.services.import_service import (
    create_resident_template_xlsx,
    import_residents_from_xlsx,
)

router = APIRouter(prefix="/api/residents", tags=["Residents"])


@router.get("", response_model=list[ResidentOut])
def list_residents(
    department: str | None = None,
    gender: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Resident)
    if current_user.role == "resident":
        q = q.filter(Resident.user_id == current_user.id)
    if department:
        q = q.filter(Resident.department.ilike(f"%{department.strip()}%"))
    if gender:
        q = q.filter(Resident.gender == gender.strip().title())
    if status_filter:
        q = q.filter(Resident.status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Resident.full_name.ilike(term))
            | (Resident.employee_id.ilike(term))
            | (Resident.email.ilike(term))
        )
    return q.order_by(Resident.employee_id.asc()).all()


@router.post("", response_model=ResidentOut, status_code=status.HTTP_201_CREATED)
def create_resident(
    payload: ResidentCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    email = payload.email.strip().lower()
    emp_id = payload.employee_id.strip().upper()
    dup = (
        db.query(Resident)
        .filter((Resident.employee_id == emp_id) | (Resident.email == email))
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Resident with employee ID '{emp_id}' or email '{email}' already exists.",
        )

    user_id = None
    existing_user = db.query(User).filter(User.email == email).first()
    if existing_user:
        # A manager/admin creating the verified employee record may link a
        # prior public signup that has not yet been attached to any resident.
        if existing_user.role != "resident" or existing_user.resident_profile is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email is already linked or is not a resident account.",
            )
        user_id = existing_user.id
    elif payload.create_user_account:
        if not payload.password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Password is required when create_user_account is true.",
            )
        new_user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role="resident",
        )
        db.add(new_user)
        db.flush()
        user_id = new_user.id

    data = payload.model_dump(exclude={"create_user_account", "password"})
    data["employee_id"] = emp_id
    data["email"] = email
    resident = Resident(**data, user_id=user_id, status="Pending")
    db.add(resident)
    db.commit()
    db.refresh(resident)
    return resident


@router.post("/{resident_id}/account", response_model=ResidentOut, status_code=status.HTTP_201_CREATED)
def create_resident_account(
    resident_id: int,
    payload: ResidentAccountCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """Provision a login for an existing resident; public signup cannot claim this profile."""
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")
    if resident.user_id is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This resident already has a linked account.")
    if db.query(User).filter(User.email == resident.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(
        email=resident.email,
        full_name=resident.full_name,
        password_hash=hash_password(payload.password),
        role="resident",
        is_active=True,
    )
    db.add(user)
    db.flush()
    resident.user_id = user.id
    db.commit()
    db.refresh(resident)
    return resident


@router.get("/expiry-alerts")
def get_document_expiry_alerts(
    within_days: int = Query(default=60, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """Bonus: List residents with Visa or National ID expiring within N days (or already expired)."""
    today = date.today()
    cutoff = today + timedelta(days=within_days)
    residents = db.query(Resident).filter(Resident.status != "Checked Out").all()

    alerts = []
    for r in residents:
        if r.visa_expiry and r.visa_expiry <= cutoff:
            days_left = (r.visa_expiry - today).days
            alerts.append({
                "resident_id": r.id,
                "employee_id": r.employee_id,
                "full_name": r.full_name,
                "department": r.department,
                "document_type": "Visa",
                "document_number": r.visa_number,
                "expiry_date": str(r.visa_expiry),
                "days_remaining": days_left,
                "severity": "Expired" if days_left < 0 else ("Critical" if days_left <= 30 else "Warning"),
            })
        if r.id_expiry and r.id_expiry <= cutoff:
            days_left = (r.id_expiry - today).days
            alerts.append({
                "resident_id": r.id,
                "employee_id": r.employee_id,
                "full_name": r.full_name,
                "department": r.department,
                "document_type": "National ID",
                "document_number": r.national_id_number,
                "expiry_date": str(r.id_expiry),
                "days_remaining": days_left,
                "severity": "Expired" if days_left < 0 else ("Critical" if days_left <= 30 else "Warning"),
            })

    alerts.sort(key=lambda x: x["days_remaining"])
    return {"within_days": within_days, "count": len(alerts), "alerts": alerts}


@router.get("/import-template")
def download_resident_excel_template(
    _: User = Depends(require_roles("admin", "manager")),
):
    """Bonus: Download a ready-to-fill Excel (.xlsx) template for bulk resident import."""
    content = create_resident_template_xlsx()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="residents_import_template.xlsx"'},
    )


@router.post("/import-excel")
async def bulk_import_residents(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """Bonus: Bulk import residents from an Excel (.xlsx) file with row-by-row validation."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a valid .xlsx Excel file.",
        )
    content = await file.read()
    try:
        report = import_residents_from_xlsx(db, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return report


@router.get("/{resident_id}", response_model=ResidentOut)
def get_resident(
    resident_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")
    if current_user.role == "resident" and resident.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return resident


@router.patch("/{resident_id}", response_model=ResidentOut)
def update_resident(
    resident_id: int,
    payload: ResidentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    resident = db.query(Resident).filter(Resident.id == resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")

    updates = payload.model_dump(exclude_unset=True)
    new_start = updates.get("contract_start", resident.contract_start)
    new_end = updates.get("contract_end", resident.contract_end)
    if new_end < new_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="contract_end cannot be earlier than contract_start.",
        )

    for key, value in updates.items():
        setattr(resident, key, value)
    db.commit()
    db.refresh(resident)
    return resident
