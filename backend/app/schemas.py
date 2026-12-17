from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


def _validate_strong_password(value: str) -> str:
    """Enforce 8+ chars with uppercase, lowercase, and at least one number."""
    if len(value) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(c.isupper() for c in value):
        raise ValueError("Password must include at least one uppercase letter.")
    if not any(c.islower() for c in value):
        raise ValueError("Password must include at least one lowercase letter.")
    if not any(c.isdigit() for c in value):
        raise ValueError("Password must include at least one number.")
    return value


# --- Auth & Users ---
class SignUpRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    resident_id: int | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserRoleUpdate(BaseModel):
    role: Literal["admin", "manager", "resident"]
    is_active: bool | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)


class AdminPasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_admin_reset_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)


# --- Property Structure ---
class BuildingCreate(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=2, max_length=255)
    gender_policy: Literal["Male", "Female", "Mixed"] = "Mixed"
    worksite_name: str = Field(default="Main Site", max_length=120)
    distance_to_worksite_km: float = Field(default=2.0, ge=0)
    notes: str = ""


class BuildingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    address: str
    gender_policy: str
    worksite_name: str
    distance_to_worksite_km: float
    notes: str


class FloorCreate(BaseModel):
    building_id: int
    floor_number: int = Field(ge=0, le=100)
    label: str = Field(min_length=1, max_length=60)


class FloorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    building_id: int
    floor_number: int
    label: str


class RoomCreate(BaseModel):
    floor_id: int
    room_number: str = Field(min_length=1, max_length=30)
    room_type: Literal["Single", "Double", "Quad", "Studio"] = "Double"
    capacity: int = Field(ge=1, le=12)
    monthly_rent: float = Field(gt=0)
    amenities: str = "AC, WiFi, Wardrobe, Desk"
    gender_policy: Literal["Inherit", "Male", "Female", "Mixed"] = "Inherit"
    status: Literal["Available", "Occupied", "Under Maintenance", "Reserved"] = "Available"


class RoomStatusUpdate(BaseModel):
    status: Literal["Available", "Occupied", "Under Maintenance", "Reserved"]


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    floor_id: int
    room_number: str
    room_type: str
    capacity: int
    monthly_rent: float
    amenities: str
    gender_policy: str
    status: str
    qr_token: str


class BedCreate(BaseModel):
    room_id: int
    bed_code: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=60)
    status: Literal["Available", "Occupied", "Under Maintenance", "Reserved"] = "Available"


class BedStatusUpdate(BaseModel):
    status: Literal["Available", "Occupied", "Under Maintenance", "Reserved"]


class BedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    bed_code: str
    label: str
    status: str


# --- Residents ---
class ResidentBase(BaseModel):
    employee_id: str = Field(min_length=2, max_length=40)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = ""
    department: str = Field(min_length=1, max_length=80)
    nationality: str = Field(min_length=1, max_length=80)
    gender: Literal["Male", "Female"]
    shift_timing: Literal["Day", "Evening", "Night", "Rotating"] = "Day"
    preferred_worksite: str = "Main Site"
    contract_start: date
    contract_end: date
    visa_number: str = ""
    visa_expiry: date | None = None
    national_id_number: str = ""
    id_expiry: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.contract_end < self.contract_start:
            raise ValueError("contract_end cannot be earlier than contract_start.")
        return self


class ResidentCreate(ResidentBase):
    create_user_account: bool = False
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str | None) -> str | None:
        if value is not None:
            return _validate_strong_password(value)
        return value


class ResidentAccountCreate(BaseModel):
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return _validate_strong_password(value)


class ResidentUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    department: str | None = None
    nationality: str | None = None
    shift_timing: Literal["Day", "Evening", "Night", "Rotating"] | None = None
    preferred_worksite: str | None = None
    contract_start: date | None = None
    contract_end: date | None = None
    visa_number: str | None = None
    visa_expiry: date | None = None
    national_id_number: str | None = None
    id_expiry: date | None = None
    status: Literal["Active", "Pending", "Checked Out"] | None = None


class ResidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    employee_id: str
    full_name: str
    email: str
    phone: str
    department: str
    nationality: str
    gender: str
    shift_timing: str
    preferred_worksite: str
    contract_start: date
    contract_end: date
    visa_number: str
    visa_expiry: date | None
    national_id_number: str
    id_expiry: date | None
    status: str
    created_at: datetime


# --- Allocations & Inventory Handovers ---
class FurnitureItem(BaseModel):
    item: str = Field(min_length=1, max_length=80)
    condition: Literal["Good", "Fair", "Damaged", "Missing"] = "Good"


class AllocationCreate(BaseModel):
    resident_id: int
    bed_id: int
    start_date: date
    end_date: date | None = None
    check_in_now: bool = False
    monthly_rate: float | None = Field(default=None, gt=0)
    notes: str = ""
    keys_count: int = Field(default=1, ge=0, le=10)
    key_card_issued: bool = True
    furniture_items: list[FurnitureItem] = Field(
        default_factory=lambda: [
            FurnitureItem(item="Bed & Mattress", condition="Good"),
            FurnitureItem(item="Wardrobe", condition="Good"),
            FurnitureItem(item="Desk & Chair", condition="Good"),
        ]
    )

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class CheckInRequest(BaseModel):
    check_in_date: date
    keys_count: int = Field(default=1, ge=0, le=10)
    key_card_issued: bool = True
    furniture_items: list[FurnitureItem] = Field(default_factory=list)
    remarks: str = ""


class CheckOutRequest(BaseModel):
    check_out_date: date
    keys_count: int = Field(default=1, ge=0, le=10)
    key_card_issued: bool = True
    furniture_items: list[FurnitureItem] = Field(default_factory=list)
    remarks: str = ""


class TransferRequest(BaseModel):
    target_bed_id: int
    transfer_date: date
    new_end_date: date | None = None
    monthly_rate: float | None = Field(default=None, gt=0)
    keys_count: int = Field(default=1, ge=0, le=10)
    key_card_issued: bool = True
    furniture_items: list[FurnitureItem] = Field(default_factory=list)
    remarks: str = ""


class HandoverOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    allocation_id: int
    handover_type: str
    handover_date: date
    keys_count: int
    key_card_issued: bool
    furniture_items: list[dict[str, Any]]
    remarks: str
    recorded_by: str


class AllocationOut(BaseModel):
    id: int
    resident_id: int
    resident_name: str
    resident_employee_id: str
    resident_department: str
    bed_id: int
    bed_code: str
    room_id: int
    room_number: str
    building_code: str
    building_name: str
    start_date: date
    end_date: date | None
    check_in_date: date | None
    check_out_date: date | None
    monthly_rate: float
    status: str
    notes: str
    handovers: list[HandoverOut] = []


# --- Maintenance ---
class TechnicianCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    specialty: str = Field(default="General", max_length=60)
    phone: str = ""


class TechnicianOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    specialty: str
    phone: str
    is_active: bool


class MaintenanceCreate(BaseModel):
    room_id: int
    bed_id: int | None = None
    resident_id: int | None = None
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=3)
    category: Literal["Plumbing", "Electrical", "HVAC", "Furniture", "Cleaning", "General", "Other"] = "General"
    priority: Literal["Low", "Medium", "High", "Urgent"] = "Medium"
    source: Literal["Portal", "QR", "Manager"] = "Portal"


class MaintenanceAssign(BaseModel):
    technician_id: int


class MaintenanceStatusUpdate(BaseModel):
    status: Literal["Open", "Assigned", "In Progress", "Resolved", "Closed"]
    resolution_notes: str = ""


class MaintenanceOut(BaseModel):
    id: int
    room_id: int
    room_number: str
    building_code: str
    bed_id: int | None
    bed_code: str | None
    resident_id: int | None
    resident_name: str | None
    technician_id: int | None
    technician_name: str | None
    title: str
    description: str
    category: str
    priority: str
    status: str
    source: str
    resolution_notes: str
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None


# --- Billing ---
class GenerateChargesRequest(BaseModel):
    billing_month: str = Field(pattern=r"^\d{4}-\d{2}$")
    charge_type: Literal["Rent", "Payroll Deduction"] = "Payroll Deduction"


class ChargeStatusUpdate(BaseModel):
    status: Literal["Pending", "Deducted", "Paid"]


class ChargeOut(BaseModel):
    id: int
    resident_id: int
    resident_name: str
    employee_id: str
    department: str
    allocation_id: int
    bed_code: str
    room_number: str
    building_code: str
    billing_month: str
    charge_type: str
    base_monthly_rate: float
    billable_days: int
    days_in_month: int
    prorated_amount: float
    status: str
    notes: str


# --- AI & Forecast ---
class BedRecommendRequest(BaseModel):
    resident_id: int
    start_date: date
    end_date: date | None = None
    limit: int = Field(default=5, ge=1, le=20)


class NLSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    start_date: date | None = None
    end_date: date | None = None


class HiringPlanCreate(BaseModel):
    target_month: str = Field(pattern=r"^\d{4}-\d{2}$")
    department: str = Field(min_length=1, max_length=80)
    gender: Literal["Male", "Female", "Any"] = "Any"
    headcount: int = Field(ge=1, le=500)
    preferred_building_id: int | None = None
    notes: str = ""


class HiringPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_month: str
    department: str
    gender: str
    headcount: int
    preferred_building_id: int | None
    notes: str
    created_at: datetime
