import calendar
import json
import secrets
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.config import get_settings
from app.models import (
    Allocation,
    Bed,
    Building,
    Floor,
    HiringPlan,
    InventoryHandover,
    MaintenanceRequest,
    MonthlyCharge,
    Resident,
    Room,
    Technician,
    User,
)
from app.security import hash_password
from app.services.billing_service import calculate_prorated_charge


def _add_months(base_date: date, months: int) -> str:
    month_idx = (base_date.month - 1) + months
    year = base_date.year + month_idx // 12
    month = (month_idx % 12) + 1
    return f"{year:04d}-{month:02d}"


def seed_database(db: Session) -> bool:
    """Populate realistic sample data if the database is empty. Returns True if seeded."""
    if db.query(User).first() is not None:
        return False

    today = date.today()
    month_start = today.replace(day=1)
    days_in_cur_month = calendar.monthrange(today.year, today.month)[1]
    cur_month_str = f"{today.year:04d}-{today.month:02d}"

    settings = get_settings()
    admin_pwd = settings.demo_admin_password.strip()
    manager_pwd = settings.demo_manager_password.strip()
    resident_pwd = settings.demo_resident_password.strip()
    if not all((admin_pwd, manager_pwd, resident_pwd)):
        raise RuntimeError(
            "Set DEMO_ADMIN_PASSWORD, DEMO_MANAGER_PASSWORD, and DEMO_RESIDENT_PASSWORD before seeding an empty database."
        )

    # 1. Users
    admin_user = User(
        email="admin@accom.com",
        full_name="Ayesha Al Mansoori",
        password_hash=hash_password(admin_pwd),
        role="admin",
    )
    manager_user = User(
        email="manager@accom.com",
        full_name="Tariq Mahmood",
        password_hash=hash_password(manager_pwd),
        role="manager",
    )
    res_user_1 = User(
        email="omar.hassan@company.com",
        full_name="Omar Hassan",
        password_hash=hash_password(resident_pwd),
        role="resident",
    )
    res_user_2 = User(
        email="priya.nair@company.com",
        full_name="Priya Nair",
        password_hash=hash_password(resident_pwd),
        role="resident",
    )
    db.add_all([admin_user, manager_user, res_user_1, res_user_2])
    db.flush()

    # 2. Buildings -> Floors -> Rooms -> Beds
    bld_a = Building(
        code="BLD-A",
        name="Al Noor Residence",
        address="Plot 14, North Industrial Zone",
        gender_policy="Male",
        worksite_name="North Plant",
        distance_to_worksite_km=1.4,
        notes="Primary male staff block close to North Plant gate.",
    )
    bld_b = Building(
        code="BLD-B",
        name="Horizon Tower",
        address="Sector 7, Central Staff District",
        gender_policy="Mixed",
        worksite_name="Main Site",
        distance_to_worksite_km=2.8,
        notes="Mixed building with wing/room-level gender policies and team quads.",
    )
    bld_c = Building(
        code="BLD-C",
        name="Pearl Annex",
        address="Plot 22, East Garden Boulevard",
        gender_policy="Female",
        worksite_name="Main Site",
        distance_to_worksite_km=1.9,
        notes="Dedicated female staff residence with 24/7 shuttle.",
    )
    db.add_all([bld_a, bld_b, bld_c])
    db.flush()

    def add_floor_rooms(building: Building, floor_num: int, room_specs: list[dict]) -> dict[str, Room]:
        floor = Floor(building_id=building.id, floor_number=floor_num, label=f"Floor {floor_num}")
        db.add(floor)
        db.flush()
        created: dict[str, Room] = {}
        for spec in room_specs:
            room = Room(
                floor_id=floor.id,
                room_number=spec["number"],
                room_type=spec["type"],
                capacity=spec["capacity"],
                monthly_rent=spec["rent"],
                amenities=spec.get("amenities", "AC, WiFi, Wardrobe, Desk"),
                gender_policy=spec.get("gender_policy", "Inherit"),
                status=spec.get("status", "Available"),
                qr_token=f"qr-{spec['number'].lower()}-{secrets.token_hex(4)}",
            )
            db.add(room)
            db.flush()
            for idx in range(1, spec["capacity"] + 1):
                bed_status = "Under Maintenance" if room.status == "Under Maintenance" else "Available"
                bed = Bed(
                    room_id=room.id,
                    bed_code=f"{room.room_number}-{idx}",
                    label=f"Bed {idx}",
                    status=bed_status,
                )
                db.add(bed)
            created[room.room_number] = room
        db.flush()
        return created

    rooms = {}
    rooms.update(add_floor_rooms(bld_a, 1, [
        {"number": "A-101", "type": "Double", "capacity": 2, "rent": 420.0},
        {"number": "A-102", "type": "Double", "capacity": 2, "rent": 420.0},
        {"number": "A-103", "type": "Single", "capacity": 1, "rent": 650.0, "amenities": "AC, WiFi, Ensuite, Mini Fridge"},
    ]))
    rooms.update(add_floor_rooms(bld_a, 2, [
        {"number": "A-201", "type": "Quad", "capacity": 4, "rent": 310.0},
        {"number": "A-202", "type": "Double", "capacity": 2, "rent": 420.0, "status": "Under Maintenance"},
    ]))
    rooms.update(add_floor_rooms(bld_b, 1, [
        {"number": "B-101", "type": "Quad", "capacity": 4, "rent": 340.0, "gender_policy": "Male"},
        {"number": "B-102", "type": "Double", "capacity": 2, "rent": 460.0, "gender_policy": "Male"},
        {"number": "B-103", "type": "Double", "capacity": 2, "rent": 460.0, "gender_policy": "Female"},
    ]))
    rooms.update(add_floor_rooms(bld_b, 2, [
        {"number": "B-201", "type": "Quad", "capacity": 4, "rent": 350.0, "gender_policy": "Male"},
        {"number": "B-202", "type": "Studio", "capacity": 1, "rent": 740.0, "gender_policy": "Mixed", "amenities": "AC, WiFi, Kitchenette, Private Bath"},
        {"number": "B-203", "type": "Double", "capacity": 2, "rent": 460.0, "gender_policy": "Mixed"},
    ]))
    rooms.update(add_floor_rooms(bld_c, 1, [
        {"number": "C-101", "type": "Double", "capacity": 2, "rent": 480.0},
        {"number": "C-102", "type": "Single", "capacity": 1, "rent": 690.0, "amenities": "AC, WiFi, Ensuite, Balcony"},
    ]))
    rooms.update(add_floor_rooms(bld_c, 2, [
        {"number": "C-201", "type": "Double", "capacity": 2, "rent": 480.0},
    ]))

    # 3. Residents
    residents_data = [
        {
            "user_id": res_user_1.id, "employee_id": "EMP-1001", "full_name": "Omar Hassan",
            "email": "omar.hassan@company.com", "phone": "+971-50-4410001",
            "department": "Engineering", "nationality": "Egypt", "gender": "Male",
            "shift_timing": "Day", "preferred_worksite": "North Plant",
            "contract_start": today - timedelta(days=180), "contract_end": today + timedelta(days=28),
            "visa_number": "VS-88912", "visa_expiry": today + timedelta(days=22),
            "national_id_number": "ID-78419901", "id_expiry": today + timedelta(days=240),
        },
        {
            "user_id": res_user_2.id, "employee_id": "EMP-1002", "full_name": "Priya Nair",
            "email": "priya.nair@company.com", "phone": "+971-50-4410002",
            "department": "Quality Assurance", "nationality": "India", "gender": "Female",
            "shift_timing": "Day", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=150), "contract_end": today + timedelta(days=210),
            "visa_number": "VS-88945", "visa_expiry": today + timedelta(days=190),
            "national_id_number": "ID-78419902", "id_expiry": today + timedelta(days=40),
        },
        {
            "user_id": None, "employee_id": "EMP-1003", "full_name": "Mateo Silva",
            "email": "mateo.silva@company.com", "phone": "+971-50-4410003",
            "department": "Engineering", "nationality": "Philippines", "gender": "Male",
            "shift_timing": "Day", "preferred_worksite": "North Plant",
            "contract_start": today - timedelta(days=120), "contract_end": today + timedelta(days=52),
            "visa_number": "VS-88977", "visa_expiry": today + timedelta(days=120),
            "national_id_number": "ID-78419903", "id_expiry": today + timedelta(days=300),
        },
        {
            "user_id": None, "employee_id": "EMP-1004", "full_name": "Bilal Qureshi",
            "email": "bilal.qureshi@company.com", "phone": "+971-50-4410004",
            "department": "Logistics", "nationality": "Pakistan", "gender": "Male",
            "shift_timing": "Night", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=90), "contract_end": today + timedelta(days=18),
            "visa_number": "VS-89001", "visa_expiry": today + timedelta(days=15),
            "national_id_number": "ID-78419904", "id_expiry": today + timedelta(days=140),
        },
        {
            "user_id": None, "employee_id": "EMP-1005", "full_name": "Daniel Okafor",
            "email": "daniel.okafor@company.com", "phone": "+971-50-4410005",
            "department": "Engineering", "nationality": "Nigeria", "gender": "Male",
            "shift_timing": "Night", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=60), "contract_end": today + timedelta(days=260),
            "visa_number": "VS-89019", "visa_expiry": today + timedelta(days=250),
            "national_id_number": "ID-78419905", "id_expiry": today + timedelta(days=250),
        },
        {
            "user_id": None, "employee_id": "EMP-1006", "full_name": "Fatima Zahra",
            "email": "fatima.zahra@company.com", "phone": "+971-50-4410006",
            "department": "Operations", "nationality": "Morocco", "gender": "Female",
            "shift_timing": "Day", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=100), "contract_end": today + timedelta(days=78),
            "visa_number": "VS-89033", "visa_expiry": today + timedelta(days=180),
            "national_id_number": "ID-78419906", "id_expiry": today + timedelta(days=180),
        },
        {
            "user_id": None, "employee_id": "EMP-1007", "full_name": "Rohan Deshmukh",
            "email": "rohan.deshmukh@company.com", "phone": "+971-50-4410007",
            "department": "Logistics", "nationality": "India", "gender": "Male",
            "shift_timing": "Day", "preferred_worksite": "North Plant",
            "contract_start": today - timedelta(days=12), "contract_end": today + timedelta(days=340),
            "visa_number": "VS-89044", "visa_expiry": today + timedelta(days=340),
            "national_id_number": "ID-78419907", "id_expiry": today + timedelta(days=340),
        },
        {
            "user_id": None, "employee_id": "EMP-1008", "full_name": "Mei Lin Tan",
            "email": "mei.tan@company.com", "phone": "+971-50-4410008",
            "department": "Quality Assurance", "nationality": "Malaysia", "gender": "Female",
            "shift_timing": "Evening", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=45), "contract_end": today + timedelta(days=190),
            "visa_number": "VS-89058", "visa_expiry": today + timedelta(days=190),
            "national_id_number": "ID-78419908", "id_expiry": today + timedelta(days=27),
        },
        {
            "user_id": None, "employee_id": "EMP-1009", "full_name": "Tariq Al Harbi",
            "email": "tariq.harbi@company.com", "phone": "+971-50-4410009",
            "department": "Engineering", "nationality": "Jordan", "gender": "Male",
            "shift_timing": "Day", "preferred_worksite": "North Plant",
            "contract_start": today, "contract_end": today + timedelta(days=365),
            "visa_number": "VS-89080", "visa_expiry": today + timedelta(days=365),
            "national_id_number": "ID-78419909", "id_expiry": today + timedelta(days=365),
            "status": "Pending",
        },
        {
            "user_id": None, "employee_id": "EMP-1010", "full_name": "Lucas Fernandez",
            "email": "lucas.fernandez@company.com", "phone": "+971-50-4410010",
            "department": "Operations", "nationality": "Spain", "gender": "Male",
            "shift_timing": "Evening", "preferred_worksite": "Main Site",
            "contract_start": today - timedelta(days=20), "contract_end": today + timedelta(days=220),
            "visa_number": "VS-89099", "visa_expiry": today + timedelta(days=220),
            "national_id_number": "ID-78419910", "id_expiry": today + timedelta(days=220),
        },
    ]

    resident_objs: dict[str, Resident] = {}
    for rd in residents_data:
        r = Resident(**rd)
        db.add(r)
        resident_objs[rd["employee_id"]] = r
    db.flush()

    # Helper to grab bed by code
    def get_bed(code: str) -> Bed:
        return db.query(Bed).filter(Bed.bed_code == code).first()

    # 4. Allocations + Inventory Handovers + Prorated Monthly Charges
    # Note: Keep B-101 (4 beds) and B-201 (3 of 4 free) mostly open so NL search
    # "free beds in Building B for 3 people from the same team" has great matches!
    alloc_specs = [
        ("EMP-1001", "A-101-1", month_start - timedelta(days=60), resident_objs["EMP-1001"].contract_end, "Checked In"),
        ("EMP-1003", "A-101-2", month_start - timedelta(days=45), resident_objs["EMP-1003"].contract_end, "Checked In"),
        ("EMP-1004", "A-201-1", month_start - timedelta(days=30), resident_objs["EMP-1004"].contract_end, "Checked In"),
        ("EMP-1005", "B-201-1", month_start - timedelta(days=25), resident_objs["EMP-1005"].contract_end, "Checked In"),
        ("EMP-1007", "A-102-1", today.replace(day=min(12, days_in_cur_month)), resident_objs["EMP-1007"].contract_end, "Checked In"),
        ("EMP-1010", "B-102-1", month_start - timedelta(days=15), resident_objs["EMP-1010"].contract_end, "Checked In"),
        ("EMP-1002", "C-101-1", month_start - timedelta(days=40), resident_objs["EMP-1002"].contract_end, "Checked In"),
        ("EMP-1006", "C-102-1", month_start - timedelta(days=35), resident_objs["EMP-1006"].contract_end, "Checked In"),
        ("EMP-1008", "B-103-1", month_start - timedelta(days=10), resident_objs["EMP-1008"].contract_end, "Checked In"),
    ]

    default_furniture = json.dumps([
        {"item": "Bed & Mattress", "condition": "Good"},
        {"item": "Wardrobe", "condition": "Good"},
        {"item": "Study Desk & Chair", "condition": "Good"},
    ])

    for emp_id, bed_code, start_dt, end_dt, st in alloc_specs:
        res = resident_objs[emp_id]
        bed = get_bed(bed_code)
        room = bed.room
        alloc = Allocation(
            resident_id=res.id,
            bed_id=bed.id,
            start_date=start_dt,
            end_date=end_dt,
            check_in_date=start_dt,
            monthly_rate=room.monthly_rent,
            status=st,
            notes="Initial staff accommodation placement",
        )
        db.add(alloc)
        bed.status = "Occupied"
        db.flush()

        db.add(InventoryHandover(
            allocation_id=alloc.id,
            handover_type="Check-In",
            handover_date=start_dt,
            keys_count=1,
            key_card_issued=True,
            furniture_items=default_furniture,
            remarks="Standard room kit handed over cleanly.",
            recorded_by="Tariq Mahmood",
        ))

        billable_days, dim, amount = calculate_prorated_charge(
            monthly_rate=alloc.monthly_rate,
            billing_month=cur_month_str,
            start_date=alloc.start_date,
            end_date=alloc.end_date,
        )
        if billable_days > 0:
            db.add(MonthlyCharge(
                resident_id=res.id,
                allocation_id=alloc.id,
                billing_month=cur_month_str,
                charge_type="Payroll Deduction",
                base_monthly_rate=alloc.monthly_rate,
                billable_days=billable_days,
                days_in_month=dim,
                prorated_amount=amount,
                status="Deducted" if billable_days == dim else "Pending",
                notes="Prorated mid-month check-in" if billable_days < dim else "Full month deduction",
            ))

    # Refresh room statuses from bed statuses
    for room in rooms.values():
        if room.status == "Under Maintenance":
            continue
        bed_statuses = [b.status for b in room.beds]
        if all(s == "Occupied" for s in bed_statuses):
            room.status = "Occupied"
        else:
            room.status = "Available"

    # 5. Technicians & Maintenance Requests
    tech_1 = Technician(name="Saeed Al Balushi", specialty="HVAC", phone="+971-55-9011001")
    tech_2 = Technician(name="Vikram Patel", specialty="Plumbing", phone="+971-55-9011002")
    tech_3 = Technician(name="Carlos Mendez", specialty="Electrical", phone="+971-55-9011003")
    db.add_all([tech_1, tech_2, tech_3])
    db.flush()

    db.add_all([
        MaintenanceRequest(
            room_id=rooms["A-101"].id,
            bed_id=get_bed("A-101-1").id,
            resident_id=resident_objs["EMP-1001"].id,
            technician_id=tech_1.id,
            title="AC cooling weak in afternoon",
            description="Split unit blows warm air after 1 PM.",
            category="HVAC",
            priority="High",
            status="In Progress",
            source="QR",
        ),
        MaintenanceRequest(
            room_id=rooms["C-101"].id,
            bed_id=get_bed("C-101-1").id,
            resident_id=resident_objs["EMP-1002"].id,
            technician_id=tech_2.id,
            title="Bathroom sink slow drainage",
            description="Water pools in washbasin during morning hours.",
            category="Plumbing",
            priority="Medium",
            status="Assigned",
            source="Portal",
        ),
        MaintenanceRequest(
            room_id=rooms["A-202"].id,
            technician_id=tech_3.id,
            title="Full electrical panel & repainting",
            description="Scheduled refurbishment before reopening room A-202.",
            category="Electrical",
            priority="High",
            status="In Progress",
            source="Manager",
        ),
        MaintenanceRequest(
            room_id=rooms["B-102"].id,
            bed_id=get_bed("B-102-1").id,
            resident_id=resident_objs["EMP-1010"].id,
            title="Wardrobe door hinge loose",
            description="Top hinge needs screw replacement.",
            category="Furniture",
            priority="Low",
            status="Open",
            source="QR",
        ),
    ])

    # 6. Hiring Plans for 3-Month Forecast
    db.add_all([
        HiringPlan(
            target_month=_add_months(today, 1),
            department="Engineering",
            gender="Male",
            headcount=4,
            preferred_building_id=bld_a.id,
            notes="North Plant commissioning technicians",
        ),
        HiringPlan(
            target_month=_add_months(today, 2),
            department="Quality Assurance",
            gender="Female",
            headcount=3,
            preferred_building_id=bld_c.id,
            notes="Lab QA intake wave 2",
        ),
        HiringPlan(
            target_month=_add_months(today, 3),
            department="Logistics",
            gender="Any",
            headcount=5,
            preferred_building_id=bld_b.id,
            notes="Warehouse expansion staff",
        ),
    ])

    db.commit()
    return True


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        did_seed = seed_database(session)
        print("Seeded sample data." if did_seed else "Database already contains data; skipped seeding.")
