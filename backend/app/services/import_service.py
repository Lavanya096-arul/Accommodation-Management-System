import io
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import Resident
from app.schemas import ResidentBase


EXPECTED_HEADERS = [
    "employee_id",
    "full_name",
    "email",
    "phone",
    "department",
    "nationality",
    "gender",
    "shift_timing",
    "preferred_worksite",
    "contract_start",
    "contract_end",
    "visa_number",
    "visa_expiry",
    "national_id_number",
    "id_expiry",
]


def _parse_excel_date(value: Any) -> date | None:
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    return date.fromisoformat(text)


def create_resident_template_xlsx() -> bytes:
    """Generate a downloadable .xlsx template with sample row and headers."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Residents"
    ws.append(EXPECTED_HEADERS)
    ws.append([
        "EMP-2001",
        "Samira Haddad",
        "samira.haddad@company.com",
        "+971-50-5551234",
        "Engineering",
        "Lebanon",
        "Female",
        "Day",
        "North Plant",
        "2026-01-15",
        "2027-01-14",
        "VS-99011",
        "2027-01-10",
        "ID-78420011",
        "2027-06-30",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def import_residents_from_xlsx(db: Session, file_bytes: bytes) -> dict[str, Any]:
    """Parse an Excel workbook and bulk-create valid Resident records with row-level error reporting."""
    try:
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise ValueError(f"Could not read Excel file: {exc}") from exc

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"imported_count": 0, "failed_count": 0, "imported_ids": [], "errors": []}

    raw_headers = [str(h).strip().lower() if h is not None else "" for h in rows[0]]
    header_index = {name: idx for idx, name in enumerate(raw_headers) if name}

    missing_required = [
        col for col in ["employee_id", "full_name", "email", "department", "nationality", "gender", "contract_start", "contract_end"]
        if col not in header_index
    ]
    if missing_required:
        raise ValueError(f"Missing required Excel columns: {', '.join(missing_required)}")

    imported_ids: list[str] = []
    errors: list[dict[str, Any]] = []

    for row_num, row in enumerate(rows[1:], start=2):
        if all(cell is None or str(cell).strip() == "" for cell in row):
            continue

        def cell(name: str, default: Any = "") -> Any:
            idx = header_index.get(name)
            if idx is None or idx >= len(row) or row[idx] is None:
                return default
            return row[idx]

        try:
            payload = ResidentBase(
                employee_id=str(cell("employee_id")).strip().upper(),
                full_name=str(cell("full_name")).strip(),
                email=str(cell("email")).strip().lower(),
                phone=str(cell("phone", "")).strip(),
                department=str(cell("department")).strip(),
                nationality=str(cell("nationality")).strip(),
                gender=str(cell("gender")).strip().title(),
                shift_timing=str(cell("shift_timing", "Day")).strip().title() or "Day",
                preferred_worksite=str(cell("preferred_worksite", "Main Site")).strip() or "Main Site",
                contract_start=_parse_excel_date(cell("contract_start")),
                contract_end=_parse_excel_date(cell("contract_end")),
                visa_number=str(cell("visa_number", "")).strip(),
                visa_expiry=_parse_excel_date(cell("visa_expiry", None)),
                national_id_number=str(cell("national_id_number", "")).strip(),
                id_expiry=_parse_excel_date(cell("id_expiry", None)),
            )
        except (ValidationError, ValueError, TypeError) as exc:
            errors.append({"row": row_num, "error": str(exc)})
            continue

        dup = (
            db.query(Resident)
            .filter(
                (Resident.employee_id == payload.employee_id)
                | (Resident.email == payload.email)
            )
            .first()
        )
        if dup:
            errors.append({
                "row": row_num,
                "employee_id": payload.employee_id,
                "error": f"Duplicate employee_id or email already exists ({dup.employee_id}).",
            })
            continue

        resident = Resident(**payload.model_dump(), status="Pending")
        db.add(resident)
        db.flush()
        imported_ids.append(resident.employee_id)

    db.commit()
    return {
        "imported_count": len(imported_ids),
        "failed_count": len(errors),
        "imported_ids": imported_ids,
        "errors": errors,
    }
