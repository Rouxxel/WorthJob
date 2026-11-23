"""Integration tests for registration, login, lockout, /users/me, ownership and migrations."""

import uuid
from pathlib import Path

import pytest
from fastapi import Depends

from src.api_endpoints.dependencies import get_db, require_admin
from src.resources.db.engine import get_sessionmaker
from src.resources.db.repositories.user_repository import ProfileRepository
from tests.integration.conftest import REPO_ROOT, run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


async def register(api, email="Person@Company.co.uk", password=PASSWORD, **extra):
    return await api.post("/auth/register", json={"email": email, "password": password, **extra})


async def login(api, email="person@company.co.uk", password=PASSWORD):
    return await api.post("/auth/login", json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def test_register_creates_account_profile_and_event(api, clean_db):
    response = await register(api, display_name="  Ada  ")
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 1440 * 60
    user = body["user"]
    assert user["email"] == "person@company.co.uk"
    assert user["display_name"] == "Ada"
    assert user["is_admin"] is False
    assert user["onboarding"] == {"has_cv": False, "preferences_completed": False}
    assert "password" not in response.text

    rows = run_sql(clean_db, "SELECT password_hash, is_test_account FROM worthjob.users")
    assert rows[0][0].startswith("$argon2id$")
    assert PASSWORD not in rows[0][0]
    assert rows[0][1] is False
    events = run_sql(clean_db, "SELECT event_name, is_test FROM worthjob.analytics_events")
    assert events == [("account_created", False)]


async def test_duplicate_email_is_rejected_case_insensitively(api):
    assert (await register(api)).status_code == 201
    response = await register(api, email="PERSON@company.co.uk")
    assert response.status_code == 409
    assert response.json()["error_code"] == "AUTH_EMAIL_TAKEN"


@pytest.mark.parametrize(
    ("email", "password", "code"),
    [
        ("not-an-email", PASSWORD, "AUTH_INVALID_EMAIL"),
        ("a@company.co.uk", "weakpassword", "AUTH_WEAK_PASSWORD"),
    ],
)
async def test_register_input_errors(api, email, password, code):
    response = await register(api, email=email, password=password)
    assert response.status_code == 400
    assert response.json()["error_code"] == code


async def test_admin_and_test_account_flags(api, clean_db):
    admin = (await register(api, email="Boss@Company.co.uk")).json()["user"]
    assert admin["is_admin"] is True
    await register(api, email="qa@example.com")
    rows = run_sql(clean_db, "SELECT email, is_test_account FROM worthjob.users ORDER BY email")
    assert rows == [("boss@company.co.uk", False), ("qa@example.com", True)]
    events = run_sql(clean_db, "SELECT is_test FROM worthjob.analytics_events ORDER BY occurred_at")
    assert [row[0] for row in events] == [False, True]


async def test_login_and_me(api, clean_db):
    await register(api)
    response = await login(api, email="  PERSON@company.co.uk ")
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = await api.get("/users/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["email"] == "person@company.co.uk"
    assert run_sql(clean_db, "SELECT last_login_at IS NOT NULL FROM worthjob.users") == [(True,)]


async def test_login_failures_are_indistinguishable(api):
    await register(api)
    wrong_password = await login(api, password="Wr0ng!Password")
    unknown_email = await login(api, email="nobody@company.co.uk")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error_code"] == "AUTH_INVALID_CREDENTIALS"


async def test_lockout_after_repeated_failures(api, clean_db):
    await register(api)
    for _ in range(5):
        assert (await login(api, password="Wr0ng!Password")).status_code == 401
    locked = await login(api)
    assert locked.status_code == 401
    assert locked.json()["error_code"] == "AUTH_INVALID_CREDENTIALS"

    run_sql(clean_db, "UPDATE worthjob.users SET locked_until = now() - interval '1 minute'")
    assert (await login(api)).status_code == 200
    assert run_sql(clean_db, "SELECT failed_login_count, locked_until FROM worthjob.users") == [
        (0, None)
    ]


async def test_me_requires_a_valid_token(api, clean_db):
    assert (await api.get("/users/me")).json()["error_code"] == "AUTH_REQUIRED"
    garbage = await api.get("/users/me", headers=bearer("garbage"))
    assert garbage.status_code == 401
    assert garbage.json()["error_code"] == "AUTH_INVALID_TOKEN"

    token = (await register(api)).json()["access_token"]
    run_sql(clean_db, "UPDATE worthjob.users SET deleted_at = now()")
    deleted = await api.get("/users/me", headers=bearer(token))
    assert deleted.status_code == 401
    assert deleted.json()["error_code"] == "AUTH_INVALID_TOKEN"
    assert (await login(api)).status_code == 401


async def test_require_admin(api):
    app = api._transport.app  # pylint: disable=protected-access

    @app.get("/test-admin-only")
    async def admin_only(_user=Depends(require_admin), _session=Depends(get_db)):
        return {"ok": True}

    user_token = (await register(api)).json()["access_token"]
    admin_token = (await register(api, email="boss@company.co.uk")).json()["access_token"]
    denied = await api.get("/test-admin-only", headers=bearer(user_token))
    assert denied.status_code == 403
    assert denied.json()["error_code"] == "FORBIDDEN"
    assert (await api.get("/test-admin-only", headers=bearer(admin_token))).json() == {"ok": True}


async def test_profile_repository_is_scoped_to_its_owner(api):
    alice = (await register(api, email="alice@company.co.uk")).json()["user"]
    bob = (await register(api, email="bob@company.co.uk")).json()["user"]
    async with get_sessionmaker()() as session:
        alice_repo = ProfileRepository(session, uuid.UUID(alice["id"]))
        bob_profile = await ProfileRepository(session, uuid.UUID(bob["id"])).get_own()
        assert await alice_repo.get(bob_profile.id) is None
        own = await alice_repo.get_own()
        assert await alice_repo.get(own.id) is own
        assert [p.id for p in await alice_repo.list()] == [own.id]
        await session.delete(own)
        await session.flush()
        added = await alice_repo.add(display_name="x", user_id=uuid.UUID(bob["id"]))
        assert added.user_id == uuid.UUID(alice["id"])
        await session.rollback()


async def test_register_rate_limit(api):
    statuses = [(await register(api, email=f"user{i}@company.co.uk")).status_code for i in range(6)]
    assert statuses[:5] == [201] * 5
    assert statuses[5] == 429


async def test_seed_accounts_cannot_log_in(api, clean_db):
    seed = Path(REPO_ROOT / "migrations" / "seeds" / "0001_dev_test_accounts.sql").read_text(
        encoding="utf-8"
    )
    run_sql(clean_db, seed)
    run_sql(clean_db, seed)  # idempotent
    assert run_sql(clean_db, "SELECT count(*) FROM worthjob.users WHERE is_test_account") == [(2,)]
    response = await login(api, email="seed.admin@test.local", password="anything")
    assert response.status_code == 401


def test_every_table_has_rls_and_nothing_is_public(migrated_database_url):
    no_rls = run_sql(
        migrated_database_url,
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'worthjob' AND c.relkind = 'r' AND NOT c.relrowsecurity",
    )
    tables = run_sql(
        migrated_database_url, "SELECT count(*) FROM pg_tables WHERE schemaname = 'worthjob'"
    )
    assert no_rls == []
    assert tables == [(15,)]


async def test_admin_status_follows_admin_emails_on_sign_in(api, settings_env, clean_db):
    """An account registered before its email was added to ADMIN_EMAILS becomes admin at the next sign-in."""
    from tests.integration.conftest import run_sql

    await api.post(
        "/auth/register", json={"email": "late.admin@company.co.uk", "password": "Str0ng!Passw0rd"}
    )
    assert run_sql(
        clean_db, "SELECT is_admin FROM worthjob.users WHERE email = 'late.admin@company.co.uk'"
    ) == [(False,)]
    settings_env(ADMIN_EMAILS="boss@company.co.uk,late.admin@company.co.uk")
    login = await api.post(
        "/auth/login", json={"email": "late.admin@company.co.uk", "password": "Str0ng!Passw0rd"}
    )
    assert login.json()["user"]["is_admin"] is True
    settings_env(ADMIN_EMAILS="boss@company.co.uk")
    login = await api.post(
        "/auth/login", json={"email": "late.admin@company.co.uk", "password": "Str0ng!Passw0rd"}
    )
    assert login.json()["user"]["is_admin"] is False
