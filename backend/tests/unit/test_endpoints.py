"""Unit tests for the root and health endpoints, CORS, and removed starter routes."""

import pytest

from src.api_endpoints import health_endpoint

pytestmark = pytest.mark.unit


def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize(("db_status", "overall"), [("ok", "ok"), ("unavailable", "degraded")])
def test_health_reports_component_status(client, monkeypatch, db_status, overall):
    async def fake_check(_timeout):
        return db_status

    monkeypatch.setattr(health_endpoint, "check_database", fake_check)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": overall,
        "db": db_status,
        "redis": "disabled",
        "version": body["version"],
    }
    assert body["version"].count(".") == 2


def test_health_without_database_configured(client):
    body = client.get("/health").json()
    assert body["db"] == "not_configured"
    assert body["status"] == "degraded"


@pytest.mark.parametrize("path", ["/subsection/endpoint_name", "/subsection/items/demo-001"])
def test_template_example_routes_are_gone(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json() == {"error_code": "NOT_FOUND", "message": "Resource not found."}


def test_openapi_has_no_template_leftovers(client):
    schema = client.get("/openapi.json").json()
    text = str(schema)
    assert schema["info"]["title"] == "WorthJob API"
    assert "ExampleItem" not in text
    assert "tag_name" not in text
    assert "Template" not in text
    assert set(schema["paths"]) == {
        "/",
        "/health",
        "/auth/register",
        "/auth/login",
        "/users/me",
        "/jobs/analyze",
        "/jobs/{investigation_id}/status",
        "/jobs/{investigation_id}/manual-input",
        "/reports/{investigation_id}",
        "/profile",
        "/profile/questionnaire",
        "/profile/preferences",
        "/profile/cv",
        "/reports",
        "/reports/{investigation_id}/feedback",
        "/analytics/events",
        "/analytics/admin",
        "/api-keys",
        "/api-keys/usage",
        "/api-keys/{key_id}",
        "/analytics/admin/revoke-api-keys",
    }


def test_cors_allows_configured_extension_origin(client):
    response = client.options(
        "/health",
        headers={
            "Origin": "chrome-extension://testextensionid",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == (
        "chrome-extension://testextensionid"
    )


def test_cors_rejects_unknown_origin(client):
    response = client.get("/", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers
