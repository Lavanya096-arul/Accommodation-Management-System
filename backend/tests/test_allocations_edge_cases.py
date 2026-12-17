from datetime import date, timedelta

from app.models import Bed, Resident, Room


def test_prevent_double_booking_same_dates(client, db_session, manager_headers):
    # Create two unallocated Male residents
    r1 = Resident(
        employee_id="EMP-T1",
        full_name="Test Male 1",
        email="tm1@company.com",
        department="Engineering",
        nationality="India",
        gender="Male",
        shift_timing="Day",
        preferred_worksite="Main Site",
        contract_start=date(2026, 1, 1),
        contract_end=date(2026, 12, 31),
        status="Pending",
    )
    r2 = Resident(
        employee_id="EMP-T2",
        full_name="Test Male 2",
        email="tm2@company.com",
        department="Engineering",
        nationality="India",
        gender="Male",
        shift_timing="Day",
        preferred_worksite="Main Site",
        contract_start=date(2026, 1, 1),
        contract_end=date(2026, 12, 31),
        status="Pending",
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    bed = db_session.query(Bed).filter(Bed.bed_code == "B-101-1").first()

    # First booking succeeds
    resp1 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": r1.id,
            "bed_id": bed.id,
            "start_date": "2026-06-01",
            "end_date": "2026-06-30",
        },
    )
    assert resp1.status_code == 201

    # Overlapping booking on same bed fails with 409 Conflict
    resp2 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": r2.id,
            "bed_id": bed.id,
            "start_date": "2026-06-15",
            "end_date": "2026-07-15",
        },
    )
    assert resp2.status_code == 409

    # Sequential non-overlapping booking after end_date succeeds
    resp3 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": r2.id,
            "bed_id": bed.id,
            "start_date": "2026-07-01",
            "end_date": "2026-07-31",
        },
    )
    assert resp3.status_code == 201


def test_enforce_gender_and_building_policies(client, db_session, manager_headers):
    female_res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1002").first()
    male_res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()

    male_bld_bed = db_session.query(Bed).filter(Bed.bed_code == "A-103-1").first()  # Building A is Male
    female_bld_bed = db_session.query(Bed).filter(Bed.bed_code == "C-201-1").first()  # Building C is Female
    female_room_in_mixed = db_session.query(Bed).filter(Bed.bed_code == "B-103-2").first()  # Room B-103 is Female

    # Female resident cannot be allocated into Male Building A
    r1 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": female_res.id,
            "bed_id": male_bld_bed.id,
            "start_date": "2026-12-20",
            "end_date": "2026-12-30",
        },
    )
    assert r1.status_code == 422
    assert "Gender policy violation" in r1.json()["error"]["message"]

    # Male resident cannot be allocated into Female Building C
    r2 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": male_res.id,
            "bed_id": female_bld_bed.id,
            "start_date": "2026-12-20",
            "end_date": "2026-12-30",
        },
    )
    assert r2.status_code == 422

    # Male resident cannot be allocated into Female-policy Room B-103 inside Mixed Building B
    r3 = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": male_res.id,
            "bed_id": female_room_in_mixed.id,
            "start_date": "2026-12-20",
            "end_date": "2026-12-30",
        },
    )
    assert r3.status_code == 422


def test_maintenance_room_cannot_be_allocated(client, db_session, manager_headers):
    male_res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()
    maint_room = db_session.query(Room).filter(Room.room_number == "A-202").first()
    assert maint_room.status == "Under Maintenance"
    maint_bed = maint_room.beds[0]

    resp = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": male_res.id,
            "bed_id": maint_bed.id,
            "start_date": str(date.today()),
            "end_date": str(date.today() + timedelta(days=30)),
        },
    )
    assert resp.status_code == 409
    assert "Under Maintenance" in resp.json()["error"]["message"]


def test_checkout_before_checkin_rejected_and_transfer_works(client, db_session, manager_headers):
    male_res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()
    bed1 = db_session.query(Bed).filter(Bed.bed_code == "B-101-2").first()
    bed2 = db_session.query(Bed).filter(Bed.bed_code == "B-201-2").first()

    # Create allocation & check in on Dec 10
    create_resp = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": male_res.id,
            "bed_id": bed1.id,
            "start_date": "2026-12-10",
            "end_date": "2027-03-31",
            "check_in_now": True,
        },
    )
    assert create_resp.status_code == 201
    alloc_id = create_resp.json()["id"]

    # Check-out before check-in rejected
    bad_co = client.post(
        f"/api/allocations/{alloc_id}/check-out",
        headers=manager_headers,
        json={"check_out_date": "2026-12-05"},
    )
    assert bad_co.status_code == 422

    # Transfer to bed2 on Dec 16 succeeds and creates handovers
    tr_resp = client.post(
        f"/api/allocations/{alloc_id}/transfer",
        headers=manager_headers,
        json={
            "target_bed_id": bed2.id,
            "transfer_date": "2026-12-16",
            "remarks": "Closer to team",
        },
    )
    assert tr_resp.status_code == 200
    new_alloc = tr_resp.json()
    assert new_alloc["bed_code"] == "B-201-2"
    assert new_alloc["status"] == "Checked In"
    assert len(new_alloc["handovers"]) >= 1

    # Valid check-out after check-in succeeds
    good_co = client.post(
        f"/api/allocations/{new_alloc['id']}/check-out",
        headers=manager_headers,
        json={"check_out_date": "2026-12-28", "remarks": "Keys returned"},
    )
    assert good_co.status_code == 200
    assert good_co.json()["status"] == "Checked Out"
