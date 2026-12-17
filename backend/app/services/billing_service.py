import calendar
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Allocation, MonthlyCharge


def parse_billing_month(billing_month: str) -> tuple[int, int, date, date, int]:
    """Parse 'YYYY-MM' into (year, month, month_start, month_end, days_in_month)."""
    try:
        year_str, month_str = billing_month.split("-")
        year = int(year_str)
        month = int(month_str)
        days_in_month = calendar.monthrange(year, month)[1]
    except (ValueError, calendar.IllegalMonthError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="billing_month must be a valid YYYY-MM value.",
        ) from exc
    return year, month, date(year, month, 1), date(year, month, days_in_month), days_in_month


def calculate_prorated_charge(
    monthly_rate: float,
    billing_month: str,
    start_date: date,
    end_date: date | None,
) -> tuple[int, int, float]:
    """Calculate (billable_days, days_in_month, prorated_amount) for an allocation in a given month."""
    _, _, month_start, month_end, days_in_month = parse_billing_month(billing_month)
    effective_end = end_date or month_end

    overlap_start = max(start_date, month_start)
    overlap_end = min(effective_end, month_end)
    if overlap_end < overlap_start:
        return 0, days_in_month, 0.0

    billable_days = (overlap_end - overlap_start).days + 1
    prorated_amount = round(monthly_rate * (billable_days / days_in_month), 2)
    return billable_days, days_in_month, prorated_amount


def generate_monthly_charges(
    db: Session,
    billing_month: str,
    charge_type: str = "Payroll Deduction",
) -> list[MonthlyCharge]:
    """Generate or refresh prorated charges for all non-cancelled allocations active in billing_month."""
    _, _, month_start, month_end, _ = parse_billing_month(billing_month)

    allocations = (
        db.query(Allocation)
        .filter(Allocation.status != "Cancelled")
        .filter(Allocation.start_date <= month_end)
        .all()
    )

    generated: list[MonthlyCharge] = []
    for alloc in allocations:
        effective_end = alloc.check_out_date or alloc.end_date
        if effective_end is not None and effective_end < month_start:
            continue

        billable_days, days_in_month, amount = calculate_prorated_charge(
            monthly_rate=alloc.monthly_rate,
            billing_month=billing_month,
            start_date=alloc.check_in_date or alloc.start_date,
            end_date=effective_end,
        )
        if billable_days <= 0:
            continue

        existing = (
            db.query(MonthlyCharge)
            .filter(
                MonthlyCharge.allocation_id == alloc.id,
                MonthlyCharge.billing_month == billing_month,
                MonthlyCharge.charge_type == charge_type,
            )
            .first()
        )
        note = (
            f"Prorated ({billable_days}/{days_in_month} days)"
            if billable_days < days_in_month
            else f"Full month ({days_in_month}/{days_in_month} days)"
        )

        if existing:
            if existing.status == "Pending":
                existing.base_monthly_rate = alloc.monthly_rate
                existing.billable_days = billable_days
                existing.days_in_month = days_in_month
                existing.prorated_amount = amount
                existing.notes = note
            generated.append(existing)
        else:
            charge = MonthlyCharge(
                resident_id=alloc.resident_id,
                allocation_id=alloc.id,
                billing_month=billing_month,
                charge_type=charge_type,
                base_monthly_rate=alloc.monthly_rate,
                billable_days=billable_days,
                days_in_month=days_in_month,
                prorated_amount=amount,
                status="Pending",
                notes=note,
            )
            db.add(charge)
            generated.append(charge)

    db.commit()
    for ch in generated:
        db.refresh(ch)
    return generated
