import os
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

# Test-only credentials are generated per process and never committed as fixed passwords.
_TEST_PASSWORDS = {
    "DEMO_ADMIN_PASSWORD": "T!" + secrets.token_urlsafe(24) + "7a",
    "DEMO_MANAGER_PASSWORD": "T!" + secrets.token_urlsafe(24) + "7a",
    "DEMO_RESIDENT_PASSWORD": "T!" + secrets.token_urlsafe(24) + "7a",
}
os.environ.update(_TEST_PASSWORDS)
os.environ["JWT_SECRET"] = "test-" + secrets.token_urlsafe(48)

from app.database import Base, create_db_engine, get_db
from app.main import app
from app.seed import seed_database


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_accom.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    seed_database(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture()
def admin_headers(client):
    token = login_token(client, "admin@accom.com", _TEST_PASSWORDS["DEMO_ADMIN_PASSWORD"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def manager_headers(client):
    token = login_token(client, "manager@accom.com", _TEST_PASSWORDS["DEMO_MANAGER_PASSWORD"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def resident_headers(client):
    token = login_token(client, "omar.hassan@company.com", _TEST_PASSWORDS["DEMO_RESIDENT_PASSWORD"])
    return {"Authorization": f"Bearer {token}"}
