"""Unit tests for auth helpers, analytics guards and endpoint behaviour without a database."""

import pytest

from src.services import analytics_service, auth_service

pytestmark = pytest.mark.unit


def test_normalize_email():
    assert auth_service.normalize_email("  Person@Company.CO.UK ") == "person@company.co.uk"


def test_analytics_property_cleaning():
    cleaned = analytics_service._clean_properties(  # pylint: disable=protected-access
        {
            "ok": "x" * 500,
            "count": 3,
            "flag": True,
            "none": None,
            "nested": {"no": "dicts"},
            "k" * 60: "long key dropped",
            7: "non-string key dropped",
        }
    )
    assert cleaned == {"ok": "x" * 200, "count": 3, "flag": True, "none": None}
    assert analytics_service._clean_properties(None) == {}  # pylint: disable=protected-access


async def test_analytics_rejects_unknown_events_and_never_raises():
    assert await analytics_service.track("totally_made_up") is False
    assert await analytics_service.track("account_created") is False  # no database configured


def test_auth_endpoints_report_db_unavailable_without_database(client):
    response = client.post(
        "/auth/register", json={"email": "a@company.co.uk", "password": "Str0ng!Passw0rd"}
    )
    assert response.status_code == 503
    assert response.json()["error_code"] == "DB_UNAVAILABLE"


def test_register_validation_errors_do_not_echo_password(app, client):
    from src.api_endpoints.dependencies import get_db  # pylint: disable=import-outside-toplevel

    async def no_db():
        yield None

    app.dependency_overrides[get_db] = no_db
    secret = "x" * 200
    response = client.post("/auth/register", json={"email": "a@company.co.uk", "password": secret})
    assert response.status_code == 422
    assert secret not in response.text


def test_openapi_documents_bearer_auth(client):
    schema = client.get("/openapi.json").json()
    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    assert "UserCreate" not in str(schema["paths"]["/users/me"])
