import os

os.environ.update(
    # Set TAPPAY_TEST_DATABASE_URL to run the suite against PostgreSQL instead of in-memory SQLite.
    TAPPAY_DATABASE_URL=os.environ.get("TAPPAY_TEST_DATABASE_URL", "sqlite://"),
    TAPPAY_RUN_WEBHOOK_WORKER="false",
    TAPPAY_ADMIN_TOKEN="test-admin",
    TAPPAY_PUSH_ENABLED="false",
    TAPPAY_REQUIRE_PAYOUT="false",  # most tests are not about payouts; test_payout_required turns it on
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main as main_module  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import engine  # noqa: E402
from app.models import Base  # noqa: E402
from app.providers import registry  # noqa: E402
from app.ratelimit import limiter  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    registry._adapters.clear()
    limiter.reset()
    monkeypatch.setattr(main_module, "_deliver_now", lambda: None)
    monkeypatch.setattr(get_settings(), "provider_mode", "mock")
    yield


@pytest.fixture
def client():
    return TestClient(main_module.app)


@pytest.fixture
def tenant(client):
    r = client.post("/v1/admin/tenants", json={"name": "Acme"}, headers={"X-Admin-Token": "test-admin"})
    assert r.status_code == 201
    return r.json()
