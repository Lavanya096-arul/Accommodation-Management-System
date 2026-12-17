import secrets

from app.models import Resident, User
from conftest import _TEST_PASSWORDS


def test_signup_hashes_password_and_logs_in(client, db_session):
    password = "T!" + secrets.token_urlsafe(24) + "7a"
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "new.staff@company.com",
            "full_name": "New Staff",
            "password": password,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["role"] == "resident"
    assert data["access_token"]

    user = db_session.query(User).filter(User.email == "new.staff@company.com").first()
    assert user is not None
    assert user.password_hash != password
    assert user.password_hash.startswith("$2")

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "new.staff@company.com", "password": password},
    )
    assert login_resp.status_code == 200


def test_manager_links_prior_signup_when_creating_verified_resident(client, db_session, manager_headers):
    signup_password = "T!" + secrets.token_urlsafe(24) + "7a"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "link.me@company.com",
            "full_name": "Link Me",
            "password": signup_password,
        },
    )
    assert signup.status_code == 201
    user_id = db_session.query(User).filter(User.email == "link.me@company.com").first().id

    resident = client.post(
        "/api/residents",
        headers=manager_headers,
        json={
            "employee_id": "EMP-LINK1",
            "full_name": "Link Me",
            "email": "link.me@company.com",
            "department": "Engineering",
            "nationality": "India",
            "gender": "Male",
            "contract_start": "2026-01-01",
            "contract_end": "2026-12-31",
        },
    )
    assert resident.status_code == 201
    assert resident.json()["user_id"] == user_id
    assert client.post(
        "/api/auth/login",
        json={"email": "link.me@company.com", "password": signup_password},
    ).status_code == 200


def test_public_signup_cannot_claim_employee_profile(client, db_session):
    resident = db_session.query(Resident).filter(Resident.employee_id == "EMP-1003").first()
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "attacker@company.com",
            "full_name": "Unverified User",
            "password": "T!" + secrets.token_urlsafe(24) + "7a",
            "employee_id": resident.employee_id,
        },
    )
    assert resp.status_code == 201
    user = db_session.query(User).filter(User.email == "attacker@company.com").first()
    assert user is not None
    assert resident.user_id is None

    claimed_email = client.post(
        "/api/auth/signup",
        json={
            "email": resident.email,
            "full_name": resident.full_name,
            "password": "T!" + secrets.token_urlsafe(24) + "7a",
        },
    )
    assert claimed_email.status_code == 409
    assert resident.user_id is None


def test_manager_can_provision_verified_resident_login(client, db_session, manager_headers):
    resident = db_session.query(Resident).filter(Resident.employee_id == "EMP-1003").first()
    password = "T!" + secrets.token_urlsafe(24) + "7a"
    response = client.post(
        f"/api/residents/{resident.id}/account",
        headers=manager_headers,
        json={"password": password},
    )
    assert response.status_code == 201
    assert response.json()["user_id"] is not None
    login = client.post("/api/auth/login", json={"email": resident.email, "password": password})
    assert login.status_code == 200


def test_invalid_login_returns_401(client):
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@accom.com", "password": "WrongPassword"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == 401


def test_rbac_enforcement(client, admin_headers, manager_headers, resident_headers):
    # Unauthenticated blocked
    assert client.get("/api/dashboard").status_code == 401

    # Resident cannot view manager dashboard, property tree, create allocations, or list users
    assert client.get("/api/dashboard", headers=resident_headers).status_code == 403
    assert client.get("/api/properties/tree", headers=resident_headers).status_code == 403
    assert client.get("/api/auth/users", headers=resident_headers).status_code == 403
    assert client.post(
        "/api/billing/generate",
        json={"billing_month": "2026-12"},
        headers=resident_headers,
    ).status_code == 403

    # Manager can access dashboard, cannot manage user roles
    assert client.get("/api/dashboard", headers=manager_headers).status_code == 200
    assert client.get("/api/auth/users", headers=manager_headers).status_code == 403

    # Admin can list users
    assert client.get("/api/auth/users", headers=admin_headers).status_code == 200


def test_signup_rejects_weak_passwords(client):
    for weak in ("short", "alllowercase1", "ALLUPPERCASE1", "NoDigitsHere"):
        resp = client.post(
            "/api/auth/signup",
            json={
                "email": "weak.user@company.com",
                "full_name": "Weak User",
                "password": weak,
            },
        )
        assert resp.status_code == 422, f"Expected 422 for weak password {weak!r}"


def test_forgot_and_reset_password_for_all_roles(client):
    for email, old_pwd in (
        ("admin@accom.com", _TEST_PASSWORDS["DEMO_ADMIN_PASSWORD"]),
        ("manager@accom.com", _TEST_PASSWORDS["DEMO_MANAGER_PASSWORD"]),
        ("omar.hassan@company.com", _TEST_PASSWORDS["DEMO_RESIDENT_PASSWORD"]),
    ):
        new_pwd = "T!" + secrets.token_urlsafe(24) + "7a"
        forgot_resp = client.post("/api/auth/forgot-password", json={"email": email})
        assert forgot_resp.status_code == 200
        reset_token = forgot_resp.json().get("reset_token")
        assert reset_token

        # Reset token must not work as a Bearer access token
        assert (
            client.get("/api/auth/me", headers={"Authorization": f"Bearer {reset_token}"}).status_code
            == 401
        )

        # Weak new password rejected
        assert (
            client.post(
                "/api/auth/reset-password",
                json={"token": reset_token, "new_password": "weak"},
            ).status_code
            == 422
        )

        # Valid reset updates password hash
        reset_resp = client.post(
            "/api/auth/reset-password",
            json={"token": reset_token, "new_password": new_pwd},
        )
        assert reset_resp.status_code == 200

        # Same reset token cannot be reused
        assert (
            client.post(
                "/api/auth/reset-password",
                json={"token": reset_token, "new_password": "T!" + secrets.token_urlsafe(24) + "7a"},
            ).status_code
            == 400
        )

        # Old password fails, new password succeeds
        assert client.post("/api/auth/login", json={"email": email, "password": old_pwd}).status_code == 401
        assert client.post("/api/auth/login", json={"email": email, "password": new_pwd}).status_code == 200


def test_forgot_password_unknown_email_does_not_leak_token(client):
    resp = client.post("/api/auth/forgot-password", json={"email": "nobody@company.com"})
    assert resp.status_code == 200
    assert resp.json().get("reset_token") is None


def test_admin_reset_user_password_and_rbac(client, admin_headers, manager_headers, resident_headers):
    users = client.get("/api/auth/users", headers=admin_headers).json()
    omar = next(u for u in users if u["email"] == "omar.hassan@company.com")

    # Manager and Resident cannot reset someone else's password
    assert (
        client.patch(
            f"/api/auth/users/{omar['id']}/password",
            json={"new_password": "T!" + secrets.token_urlsafe(24) + "7a"},
            headers=manager_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/auth/users/{omar['id']}/password",
            json={"new_password": "T!" + secrets.token_urlsafe(24) + "7a"},
            headers=resident_headers,
        ).status_code
        == 403
    )

    # Admin can reset Omar's password
    reset_password = "T!" + secrets.token_urlsafe(24) + "7a"
    ok = client.patch(
        f"/api/auth/users/{omar['id']}/password",
        json={"new_password": reset_password},
        headers=admin_headers,
    )
    assert ok.status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "omar.hassan@company.com", "password": reset_password},
        ).status_code
        == 200
    )
