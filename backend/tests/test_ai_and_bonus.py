import io
from datetime import date

from openpyxl import Workbook

from app.models import Resident, Room


def test_ai_bed_recommender(client, db_session, manager_headers):
    pending_res = db_session.query(Resident).filter(Resident.employee_id == "EMP-1009").first()
    resp = client.post(
        "/api/ai/recommend-bed",
        headers=manager_headers,
        json={
            "resident_id": pending_res.id,
            "start_date": str(date.today()),
            "limit": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["recommendations"]) > 0
    # Must never recommend Female building C or Under Maintenance room A-202
    for rec in data["recommendations"]:
        assert rec["building_code"] != "BLD-C"
        assert rec["room_number"] != "A-202"


def test_ai_natural_language_search(client, manager_headers):
    resp = client.post(
        "/api/ai/search",
        headers=manager_headers,
        json={"query": "free beds in Building B for 3 people from the same team"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["parsed_intent"]["building_code"] == "BLD-B"
    assert data["parsed_intent"]["count"] == 3
    assert data["parsed_intent"]["same_team"] is True
    assert data["can_fulfill_total"] is True
    assert any(len(cluster["vacant_beds"]) >= 3 for cluster in data["team_room_clusters"])

    # Room numbers in query should not be misread as bed count
    room_num_resp = client.post(
        "/api/ai/search",
        headers=manager_headers,
        json={"query": "free beds in Room 101"},
    )
    assert room_num_resp.status_code == 200
    assert room_num_resp.json()["parsed_intent"]["count"] == 1


def test_ai_3_month_forecast(client, manager_headers):
    resp = client.get("/api/ai/forecast", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["months"]) == 4  # baseline + next 3 months
    assert data["months"][0]["is_baseline"] is True
    assert all("projected_occupancy_pct" in m for m in data["months"])


def test_bonus_qr_and_expiry_and_excel_import(client, db_session, manager_headers):
    # 1. QR code generation & token lookup
    room = db_session.query(Room).filter(Room.room_number == "A-101").first()
    qr_png = client.get(f"/api/properties/rooms/{room.id}/qr?base_url=http://192.168.1.50:3000")
    assert qr_png.status_code == 200
    assert qr_png.headers["content-type"] == "image/png"
    assert qr_png.content.startswith(b"\x89PNG")

    qr_info = client.get(f"/api/properties/qr/{room.qr_token}")
    assert qr_info.status_code == 200
    assert qr_info.json()["room_number"] == "A-101"

    # 2. Document expiry alerts
    alerts = client.get("/api/residents/expiry-alerts?within_days=60", headers=manager_headers)
    assert alerts.status_code == 200
    assert alerts.json()["count"] >= 2

    # 3. Excel bulk import (1 valid row + 1 invalid date row)
    wb = Workbook()
    ws = wb.active
    ws.append([
        "employee_id", "full_name", "email", "phone", "department",
        "nationality", "gender", "shift_timing", "preferred_worksite",
        "contract_start", "contract_end",
    ])
    ws.append([
        "emp-9001", "Nadia Karim", "nadia.karim@company.com", "+971-50-7770001",
        "Engineering", "Tunisia", "Female", "Day", "Main Site", "2026-05-01", "2027-05-01",
    ])
    ws.append([
        "EMP-9002", "Broken Dates", "broken@company.com", "",
        "Engineering", "Tunisia", "Male", "Day", "Main Site", "2026-05-10", "2026-01-01",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    imp = client.post(
        "/api/residents/import-excel",
        headers=manager_headers,
        files={"file": ("staff.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp.status_code == 200
    report = imp.json()
    assert report["imported_count"] == 1
    assert report["failed_count"] == 1
    assert "EMP-9001" in report["imported_ids"]
