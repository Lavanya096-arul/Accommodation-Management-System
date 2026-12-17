from app.models import Room, Technician


def test_maintenance_lifecycle_and_dashboard(client, db_session, manager_headers, resident_headers):
    room = db_session.query(Room).filter(Room.room_number == "A-101").first()
    tech = db_session.query(Technician).first()

    # Resident raises maintenance request
    create_resp = client.post(
        "/api/maintenance",
        headers=resident_headers,
        json={
            "room_id": room.id,
            "title": "Reading lamp flickering",
            "description": "Bedside socket sparks intermittently.",
            "category": "Electrical",
            "priority": "High",
            "source": "QR",
        },
    )
    assert create_resp.status_code == 201
    ticket_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "Open"

    # Cannot jump to In Progress without assigning technician
    bad_status = client.patch(
        f"/api/maintenance/{ticket_id}/status",
        headers=manager_headers,
        json={"status": "In Progress"},
    )
    assert bad_status.status_code == 422

    # Assign technician
    assign_resp = client.patch(
        f"/api/maintenance/{ticket_id}/assign",
        headers=manager_headers,
        json={"technician_id": tech.id},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "Assigned"

    # Close ticket
    close_resp = client.patch(
        f"/api/maintenance/{ticket_id}/status",
        headers=manager_headers,
        json={"status": "Closed", "resolution_notes": "Replaced bedside switch."},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "Closed"
    assert close_resp.json()["closed_at"] is not None

    # Dashboard returns valid metrics
    dash_resp = client.get("/api/dashboard", headers=manager_headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["summary"]["total_beds"] > 0
    assert len(dash["buildings"]) == 3
    assert "upcoming_checkouts" in dash
    assert "open_maintenance" in dash
    assert "document_expiry_alerts" in dash
