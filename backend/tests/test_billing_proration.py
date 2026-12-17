from datetime import date

from app.models import Bed, Resident
from app.services.billing_service import calculate_prorated_charge


def test_prorated_charge_math():
    # 30-day month (April), 15 days active -> exact half
    days, dim, amt = calculate_prorated_charge(600.0, "2026-04", date(2026, 4, 16), date(2026, 4, 30))
    assert days == 15
    assert dim == 30
    assert amt == 300.0

    # Full month
    days2, dim2, amt2 = calculate_prorated_charge(450.0, "2026-05", date(2026, 1, 1), None)
    assert days2 == 31
    assert dim2 == 31
    assert amt2 == 450.0


def test_transfer_month_proration_and_statement_access(client, db_session, manager_headers, resident_headers):
    res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()
    bed1 = db_session.query(Bed).filter(Bed.bed_code == "B-101-3").first()  # 340/mo
    bed2 = db_session.query(Bed).filter(Bed.bed_code == "B-202-1").first()  # 740/mo

    # Assign from Nov 1 to Dec 31 in bed1, then transfer to bed2 on Nov 16
    a_resp = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": res.id,
            "bed_id": bed1.id,
            "start_date": "2026-11-01",
            "end_date": "2026-12-31",
            "check_in_now": True,
        },
    )
    assert a_resp.status_code == 201
    alloc_id = a_resp.json()["id"]

    tr_resp = client.post(
        f"/api/allocations/{alloc_id}/transfer",
        headers=manager_headers,
        json={"target_bed_id": bed2.id, "transfer_date": "2026-11-16"},
    )
    assert tr_resp.status_code == 200

    gen_resp = client.post(
        "/api/billing/generate",
        headers=manager_headers,
        json={"billing_month": "2026-11", "charge_type": "Payroll Deduction"},
    )
    assert gen_resp.status_code == 200

    stmt_resp = client.get(f"/api/billing/statements/{res.id}/2026-11", headers=manager_headers)
    assert stmt_resp.status_code == 200
    stmt = stmt_resp.json()
    # Nov has 30 days: 15 days at 340 (170.0) + 15 days at 740 (370.0) = 540.0
    assert len(stmt["line_items"]) == 2
    assert sum(i["billable_days"] for i in stmt["line_items"]) == 30
    assert stmt["total_amount"] == 540.0

    # Resident Omar (EMP-1001) cannot view EMP-1009's statement
    forbidden = client.get(f"/api/billing/statements/{res.id}/2026-11", headers=resident_headers)
    assert forbidden.status_code == 403


def test_same_day_transfer_does_not_double_bill(client, db_session, manager_headers):
    res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()
    bed1 = db_session.query(Bed).filter(Bed.bed_code == "B-101-4").first()  # 340/mo
    bed2 = db_session.query(Bed).filter(Bed.bed_code == "B-203-1").first()  # 460/mo

    a_resp = client.post(
        "/api/allocations",
        headers=manager_headers,
        json={
            "resident_id": res.id,
            "bed_id": bed1.id,
            "start_date": "2026-10-01",
            "end_date": "2026-10-31",
            "check_in_now": True,
        },
    )
    assert a_resp.status_code == 201
    alloc_id = a_resp.json()["id"]

    tr_resp = client.post(
        f"/api/allocations/{alloc_id}/transfer",
        headers=manager_headers,
        json={"target_bed_id": bed2.id, "transfer_date": "2026-10-01"},
    )
    assert tr_resp.status_code == 200

    gen_resp = client.post(
        "/api/billing/generate",
        headers=manager_headers,
        json={"billing_month": "2026-10", "charge_type": "Payroll Deduction"},
    )
    assert gen_resp.status_code == 200

    stmt_resp = client.get(f"/api/billing/statements/{res.id}/2026-10", headers=manager_headers)
    assert stmt_resp.status_code == 200
    stmt = stmt_resp.json()
    assert len(stmt["line_items"]) == 1
    assert stmt["line_items"][0]["bed_code"] == "B-203-1"
    assert stmt["total_amount"] == 460.0
