"""Unit tests for the global error handlers and the 429 handler."""

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import BaseModel

from src.utils.errors import AppError, error_body
from src.utils.request_limiter import rate_limit_handler

pytestmark = pytest.mark.unit


class _Payload(BaseModel):
    count: int


@pytest.fixture
def error_app(app):
    @app.get("/boom")
    async def boom():
        raise RuntimeError("database password is hunter2")

    @app.get("/app-error")
    async def app_error():
        raise AppError(409, "AUTH_EMAIL_TAKEN", "This email is already registered.")

    @app.get("/http-error")
    async def http_error():
        raise HTTPException(status_code=400, detail="Invalid email address.")

    @app.post("/validate")
    async def validate(payload: _Payload):
        return payload

    return app


@pytest.fixture
def error_client(error_app):
    from fastapi.testclient import TestClient

    with TestClient(error_app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_unhandled_error_returns_generic_500_without_internals(error_client):
    response = error_client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error_code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text
    assert "RuntimeError" not in response.text


def test_app_error_shape(error_client):
    response = error_client.get("/app-error")
    assert response.status_code == 409
    assert response.json() == {
        "error_code": "AUTH_EMAIL_TAKEN",
        "message": "This email is already registered.",
    }


def test_http_exception_keeps_safe_detail(error_client):
    response = error_client.get("/http-error")
    assert response.json() == {"error_code": "BAD_REQUEST", "message": "Invalid email address."}


def test_method_not_allowed_shape(error_client):
    response = error_client.post("/")
    assert response.status_code == 405
    assert response.json()["error_code"] == "METHOD_NOT_ALLOWED"


def test_validation_error_does_not_echo_input(error_client):
    response = error_client.post("/validate", json={"count": "my-secret-value"})
    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert body["details"][0]["field"] == "body.count"
    assert "my-secret-value" not in response.text


async def test_rate_limit_handler_format():
    request = SimpleNamespace(url=SimpleNamespace(path="/health"))
    response = await rate_limit_handler(request, SimpleNamespace(detail="60 per 1 minute"))
    assert response.status_code == 429
    assert json.loads(response.body) == {
        "error_code": "RATE_LIMITED",
        "message": "Request rate limit exceeded. Please try again later.",
    }


def test_error_body_with_details():
    assert error_body("X", "y", [{"field": "a"}]) == {
        "error_code": "X",
        "message": "y",
        "details": [{"field": "a"}],
    }
