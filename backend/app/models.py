from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="resident")  # admin | manager | resident
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    resident_profile = relationship("Resident", back_populates="user", uselist=False)


class Building(Base):
    __tablename__ = "buildings"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    address = Column(String(255), nullable=False)
    gender_policy = Column(String(20), nullable=False, default="Mixed")  # Male | Female | Mixed
    worksite_name = Column(String(120), nullable=False, default="Main Site")
    distance_to_worksite_km = Column(Float, nullable=False, default=2.0)
    notes = Column(Text, default="")

    floors = relationship("Floor", back_populates="building", cascade="all, delete-orphan")


class Floor(Base):
    __tablename__ = "floors"
    __table_args__ = (UniqueConstraint("building_id", "floor_number", name="uq_building_floor"),)

    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    floor_number = Column(Integer, nullable=False)
    label = Column(String(60), nullable=False)

    building = relationship("Building", back_populates="floors")
    rooms = relationship("Room", back_populates="floor", cascade="all, delete-orphan")


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("floor_id", "room_number", name="uq_floor_room"),)

    id = Column(Integer, primary_key=True, index=True)
    floor_id = Column(Integer, ForeignKey("floors.id", ondelete="CASCADE"), nullable=False)
    room_number = Column(String(30), nullable=False, index=True)
    room_type = Column(String(40), nullable=False, default="Double")  # Single | Double | Quad | Studio
    capacity = Column(Integer, nullable=False, default=2)
    monthly_rent = Column(Float, nullable=False, default=450.0)
    amenities = Column(Text, default="AC, WiFi, Wardrobe, Desk")
    gender_policy = Column(String(20), nullable=False, default="Inherit")  # Inherit | Male | Female | Mixed
    status = Column(String(30), nullable=False, default="Available")  # Available | Occupied | Under Maintenance | Reserved
    qr_token = Column(String(64), unique=True, nullable=False, index=True)

    floor = relationship("Floor", back_populates="rooms")
    beds = relationship("Bed", back_populates="room", cascade="all, delete-orphan")
    maintenance_requests = relationship("MaintenanceRequest", back_populates="room")


class Bed(Base):
    __tablename__ = "beds"
    __table_args__ = (UniqueConstraint("room_id", "bed_code", name="uq_room_bed"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    bed_code = Column(String(40), nullable=False, index=True)
    label = Column(String(60), nullable=False)
    status = Column(String(30), nullable=False, default="Available")  # Available | Occupied | Under Maintenance | Reserved

    room = relationship("Room", back_populates="beds")
    allocations = relationship("Allocation", back_populates="bed")


class Resident(Base):
    __tablename__ = "residents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True)
    employee_id = Column(String(40), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone = Column(String(40), default="")
    department = Column(String(80), nullable=False, index=True)
    nationality = Column(String(80), nullable=False)
    gender = Column(String(20), nullable=False)  # Male | Female
    shift_timing = Column(String(30), nullable=False, default="Day")  # Day | Evening | Night | Rotating
    preferred_worksite = Column(String(120), nullable=False, default="Main Site")
    contract_start = Column(Date, nullable=False)
    contract_end = Column(Date, nullable=False)
    visa_number = Column(String(60), default="")
    visa_expiry = Column(Date, nullable=True)
    national_id_number = Column(String(60), default="")
    id_expiry = Column(Date, nullable=True)
    status = Column(String(30), nullable=False, default="Active")  # Active | Pending | Checked Out
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="resident_profile")
    allocations = relationship("Allocation", back_populates="resident", cascade="all, delete-orphan")
    maintenance_requests = relationship("MaintenanceRequest", back_populates="resident")
    charges = relationship("MonthlyCharge", back_populates="resident", cascade="all, delete-orphan")


class Allocation(Base):
    __tablename__ = "allocations"

    id = Column(Integer, primary_key=True, index=True)
    resident_id = Column(Integer, ForeignKey("residents.id", ondelete="CASCADE"), nullable=False, index=True)
    bed_id = Column(Integer, ForeignKey("beds.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    check_in_date = Column(Date, nullable=True)
    check_out_date = Column(Date, nullable=True)
    monthly_rate = Column(Float, nullable=False)
    status = Column(String(30), nullable=False, default="Reserved")  # Reserved | Checked In | Checked Out | Transferred | Cancelled
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    resident = relationship("Resident", back_populates="allocations")
    bed = relationship("Bed", back_populates="allocations")
    handovers = relationship("InventoryHandover", back_populates="allocation", cascade="all, delete-orphan")
    charges = relationship("MonthlyCharge", back_populates="allocation")


class InventoryHandover(Base):
    __tablename__ = "inventory_handovers"

    id = Column(Integer, primary_key=True, index=True)
    allocation_id = Column(Integer, ForeignKey("allocations.id", ondelete="CASCADE"), nullable=False, index=True)
    handover_type = Column(String(20), nullable=False)  # Check-In | Check-Out
    handover_date = Column(Date, nullable=False, default=date.today)
    keys_count = Column(Integer, nullable=False, default=1)
    key_card_issued = Column(Boolean, nullable=False, default=True)
    furniture_items = Column(Text, nullable=False, default="[]")  # JSON string
    remarks = Column(Text, default="")
    recorded_by = Column(String(120), default="Accommodation Manager")

    allocation = relationship("Allocation", back_populates="handovers")


class Technician(Base):
    __tablename__ = "technicians"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    specialty = Column(String(60), nullable=False, default="General")
    phone = Column(String(40), default="")
    is_active = Column(Boolean, nullable=False, default=True)

    tickets = relationship("MaintenanceRequest", back_populates="technician")


class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    bed_id = Column(Integer, ForeignKey("beds.id", ondelete="SET NULL"), nullable=True)
    resident_id = Column(Integer, ForeignKey("residents.id", ondelete="SET NULL"), nullable=True)
    technician_id = Column(Integer, ForeignKey("technicians.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(40), nullable=False, default="General")
    priority = Column(String(20), nullable=False, default="Medium")  # Low | Medium | High | Urgent
    status = Column(String(30), nullable=False, default="Open")  # Open | Assigned | In Progress | Resolved | Closed
    source = Column(String(20), nullable=False, default="Portal")  # Portal | QR | Manager
    resolution_notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    closed_at = Column(DateTime, nullable=True)

    room = relationship("Room", back_populates="maintenance_requests")
    resident = relationship("Resident", back_populates="maintenance_requests")
    technician = relationship("Technician", back_populates="tickets")


class MonthlyCharge(Base):
    __tablename__ = "monthly_charges"
    __table_args__ = (
        UniqueConstraint("allocation_id", "billing_month", "charge_type", name="uq_alloc_month_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    resident_id = Column(Integer, ForeignKey("residents.id", ondelete="CASCADE"), nullable=False, index=True)
    allocation_id = Column(Integer, ForeignKey("allocations.id", ondelete="CASCADE"), nullable=False, index=True)
    billing_month = Column(String(7), nullable=False, index=True)  # YYYY-MM
    charge_type = Column(String(40), nullable=False, default="Payroll Deduction")
    base_monthly_rate = Column(Float, nullable=False)
    billable_days = Column(Integer, nullable=False)
    days_in_month = Column(Integer, nullable=False)
    prorated_amount = Column(Float, nullable=False)
    status = Column(String(20), nullable=False, default="Pending")  # Pending | Deducted | Paid
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    resident = relationship("Resident", back_populates="charges")
    allocation = relationship("Allocation", back_populates="charges")


class HiringPlan(Base):
    __tablename__ = "hiring_plans"

    id = Column(Integer, primary_key=True, index=True)
    target_month = Column(String(7), nullable=False, index=True)  # YYYY-MM
    department = Column(String(80), nullable=False)
    gender = Column(String(20), nullable=False, default="Any")  # Male | Female | Any
    headcount = Column(Integer, nullable=False)
    preferred_building_id = Column(Integer, ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
