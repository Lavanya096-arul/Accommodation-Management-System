from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Building, HiringPlan, Resident, User
from app.schemas import (
    BedRecommendRequest,
    HiringPlanCreate,
    HiringPlanOut,
    NLSearchRequest,
)
from app.security import require_roles
from app.services.ai_service import (
    forecast_occupancy_3_months,
    natural_language_bed_search,
    recommend_beds_for_resident,
)

router = APIRouter(prefix="/api/ai", tags=["AI Intelligence"])


@router.post("/recommend-bed")
def recommend_bed(
    payload: BedRecommendRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    resident = db.query(Resident).filter(Resident.id == payload.resident_id).first()
    if not resident:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found.")
    end_dt = payload.end_date or resident.contract_end
    if end_dt < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date cannot be earlier than start_date.",
        )
    return recommend_beds_for_resident(db, resident, payload.start_date, end_dt, payload.limit)


@router.post("/search")
def ai_natural_language_search(
    payload: NLSearchRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    if payload.start_date and payload.end_date and payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date cannot be earlier than start_date.",
        )
    return natural_language_bed_search(db, payload.query, payload.start_date, payload.end_date)


@router.get("/forecast")
def get_occupancy_forecast(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    return forecast_occupancy_3_months(db)


@router.get("/hiring-plans", response_model=list[HiringPlanOut])
def list_hiring_plans(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    return db.query(HiringPlan).order_by(HiringPlan.target_month.asc()).all()


@router.post("/hiring-plans", response_model=HiringPlanOut, status_code=status.HTTP_201_CREATED)
def create_hiring_plan(
    payload: HiringPlanCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    if payload.preferred_building_id is not None:
        bld = db.query(Building).filter(Building.id == payload.preferred_building_id).first()
        if not bld:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preferred building not found.")
    plan = HiringPlan(**payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.delete("/hiring-plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hiring_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    plan = db.query(HiringPlan).filter(HiringPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hiring plan not found.")
    db.delete(plan)
    db.commit()
