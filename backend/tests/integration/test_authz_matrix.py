"""
Authorization matrix (plan Phase 10): every endpoint × {no token, invalid token, other user, owner}.

Routes are enumerated from the OpenAPI schema, so a new endpoint fails this test
until it is classified below.
"""

import uuid

import pytest

from src.services.investigation_runner import get_runner

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"
PUBLIC = {
    ("GET", "/"),
    ("GET", "/health"),
    ("POST", "/auth/login"),
    ("POST", "/auth/register"),
    ("POST", "/analytics/events"),
}
ADMIN_ONLY = {("GET", "/analytics/admin"), ("POST", "/analytics/admin/revoke-api-keys")}
# Routes acting on another user's resource by id: must look exactly like a missing resource (404)
OWNED = {
    ("GET", "/jobs/{investigation_id}/status"),
    ("POST", "/jobs/{investigation_id}/manual-input"),
    ("GET", "/reports/{investigation_id}"),
    ("DELETE", "/reports/{investigation_id}"),
    ("POST", "/reports/{investigation_id}/feedback"),
}
BODIES = {
    ("POST", "/jobs/analyze"): {"url": "https://jobs.example.com/a"},
    ("POST", "/jobs/{investigation_id}/manual-input"): {"job_description": "x" * 300},
    ("POST", "/reports/{investigation_id}/feedback"): {"useful": True},
    ("PUT", "/profile"): {"career_goals": "x"},
    ("PUT", "/profile/preferences"): {"work_modes": ["remote"]},
    ("DELETE", "/users/me"): {"confirm": "DELETE"},
    ("POST", "/api-keys"): {"name": "matrix"},
    ("POST", "/analytics/admin/revoke-api-keys"): {"email": "someone@company.co.uk"},
}


def routes(app):
    return sorted(
        (method.upper(), path) for path, ops in app.openapi()["paths"].items() for method in ops
    )


async def call(api, method, path, headers=None, investigation_id=None):
    url = path.replace("{investigation_id}", str(investigation_id or uuid.uuid4()))
    url = url.replace("{key_id}", str(uuid.uuid4()))
    return await api.request(method, url, json=BODIES.get((method, path)), headers=headers or {})


def test_every_route_is_classified(api):
    app = api._transport.app  # pylint: disable=protected-access
    all_routes = set(routes(app))
    assert PUBLIC | ADMIN_ONLY | OWNED <= all_routes
    assert len(all_routes) == 27, "new endpoint: classify it in this test"


async def test_protected_routes_reject_missing_and_invalid_tokens(api):
    app = api._transport.app  # pylint: disable=protected-access
    for method, path in routes(app):
        if (method, path) in PUBLIC:
            continue
        for headers in (
            {},
            {"Authorization": "Bearer not-a-token"},
            {"Authorization": "Basic abc"},
        ):
            response = await call(api, method, path, headers)
            assert response.status_code == 401, (method, path, headers, response.status_code)
            assert response.json()["error_code"] in {"AUTH_REQUIRED", "AUTH_INVALID_TOKEN"}


async def test_other_users_resources_are_indistinguishable_from_missing(api, fake_fetch):
    owner_token = (
        await api.post(
            "/auth/register", json={"email": "owner@company.co.uk", "password": PASSWORD}
        )
    ).json()["access_token"]
    other_token = (
        await api.post(
            "/auth/register", json={"email": "other@company.co.uk", "password": PASSWORD}
        )
    ).json()["access_token"]
    owner = {"Authorization": f"Bearer {owner_token}"}
    other = {"Authorization": f"Bearer {other_token}"}
    investigation_id = (
        await api.post("/jobs/analyze", json={"url": "https://jobs.example.com/o/1"}, headers=owner)
    ).json()["investigation_id"]
    await get_runner().wait_idle()
    for method, path in sorted(OWNED):
        foreign = await call(api, method, path, other, investigation_id)
        missing = await call(api, method, path, other, uuid.uuid4())
        assert foreign.status_code == missing.status_code == 404, (
            method,
            path,
            foreign.status_code,
        )
        assert foreign.json()["error_code"] == missing.json()["error_code"]
    # the owner still has full access
    assert (await api.get(f"/reports/{investigation_id}", headers=owner)).status_code == 200


async def test_admin_route_requires_admin(api):
    user = (
        await api.post(
            "/auth/register", json={"email": "plain@company.co.uk", "password": PASSWORD}
        )
    ).json()["access_token"]
    admin = (
        await api.post("/auth/register", json={"email": "boss@company.co.uk", "password": PASSWORD})
    ).json()["access_token"]
    assert (
        await api.get("/analytics/admin", headers={"Authorization": f"Bearer {user}"})
    ).status_code == 403
    assert (
        await api.get("/analytics/admin", headers={"Authorization": f"Bearer {admin}"})
    ).status_code == 200
