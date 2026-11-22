"""Unit tests for environment settings validation (src/core_specs/configuration/settings.py)."""

import pytest

from src.core_specs.configuration import settings as settings_module
from src.core_specs.configuration.settings import (
    SettingsError,
    get_settings,
    load_settings,
    normalize_database_url,
    read_version,
)

pytestmark = pytest.mark.unit


def test_defaults_are_safe(settings_env):
    settings = settings_env()
    assert settings.app_env == "test"
    assert settings.llm_provider == "fake"
    assert settings.research_provider == "fake"
    assert settings.jwt_algorithm == "HS256"
    assert settings.db_schema == "worthjob"


@pytest.mark.parametrize(
    "secret",
    [None, "", "too-short-secret", "11111111-2222-4333-8444-555555555555"],
    ids=["missing", "empty", "short", "uuid"],
)
def test_weak_or_missing_jwt_secret_is_rejected(settings_env, secret):
    with pytest.raises(SettingsError) as error:
        settings_env(JWT_SECRET=secret)
    assert "JWT_SECRET" in str(error.value)


def test_error_messages_never_contain_secret_values(settings_env):
    leaked = "11111111-2222-4333-8444-555555555555"
    with pytest.raises(SettingsError) as error:
        settings_env(JWT_SECRET=leaked, LLM_PROVIDER="gemini", GEMINI_API_KEY=None)
    message = str(error.value)
    assert leaked not in message
    assert "GEMINI_API_KEY is required" in message


def test_invalid_enum_value_reports_variable_without_value(settings_env):
    with pytest.raises(SettingsError) as error:
        settings_env(JWT_ALGORITHM="ECC")
    assert "JWT_ALGORITHM" in str(error.value)
    assert "ECC" not in str(error.value)


@pytest.mark.parametrize(
    ("provider_var", "provider", "key_var"),
    [
        ("LLM_PROVIDER", "gemini", "GEMINI_API_KEY"),
        ("RESEARCH_PROVIDER", "tavily", "TAVILY_API_KEY"),
    ],
)
def test_real_provider_requires_key(settings_env, provider_var, provider, key_var):
    with pytest.raises(SettingsError, match=key_var):
        settings_env(**{provider_var: provider, key_var: None})
    settings = settings_env(**{provider_var: provider, key_var: "real-looking-key"})
    assert getattr(settings, provider_var.lower()) == provider


def test_supabase_project_ref_must_be_the_ref_not_the_url(settings_env):
    with pytest.raises(SettingsError, match="SUPABASE_PROJECT_REF"):
        settings_env(SUPABASE_PROJECT_REF="https://abcdefghijklmnopqrst.supabase.co")
    assert settings_env(SUPABASE_PROJECT_REF="abcdefghijklmnopqrst").supabase_project_ref


def test_placeholder_database_url_is_rejected(settings_env):
    with pytest.raises(SettingsError, match="DATABASE_URL still contains a <placeholder>"):
        settings_env(DATABASE_URL="postgresql://postgres.<ref>:<db-password>@<pooler-host>:5432/x")


def test_secrets_are_masked_in_repr(settings_env):
    settings = settings_env(GEMINI_API_KEY="super-secret-value")
    assert "super-secret-value" not in repr(settings)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "postgresql://postgres:pw@db.abc.supabase.co:5432/postgres",
            "postgresql+psycopg://postgres:pw@db.abc.supabase.co:5432/postgres?sslmode=require",
        ),
        (
            "postgres://u:p@aws-0-eu-west-1.pooler.supabase.com:5432/postgres?application_name=x",
            "postgresql+psycopg://u:p@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
            "?application_name=x&sslmode=require",
        ),
        (
            "postgresql+psycopg://u:p@db.abc.supabase.co:5432/postgres?sslmode=verify-full",
            "postgresql+psycopg://u:p@db.abc.supabase.co:5432/postgres?sslmode=verify-full",
        ),
        (
            "postgresql://postgres:pw@localhost:54329/postgres",
            "postgresql+psycopg://postgres:pw@localhost:54329/postgres",
        ),
    ],
    ids=["supabase-direct", "supabase-pooler", "keeps-sslmode", "local-no-ssl"],
)
def test_normalize_database_url(raw, expected):
    assert normalize_database_url(raw) == expected


def test_derived_urls_and_lists(settings_env):
    settings = settings_env(
        DATABASE_URL="postgresql://u:p@db.abc.supabase.co:5432/postgres",
        MIGRATIONS_DATABASE_URL=None,
        ALLOWED_ORIGINS=" http://localhost:8000 , chrome-extension://abc ,",
        ADMIN_EMAILS="Admin@Example.org",
        TEST_ACCOUNT_DOMAINS="Example.com, test.local",
    )
    assert settings.sqlalchemy_database_url.startswith("postgresql+psycopg://")
    assert settings.sqlalchemy_migrations_url == settings.sqlalchemy_database_url
    assert settings.allowed_origins_list == ["http://localhost:8000", "chrome-extension://abc"]
    assert settings.admin_emails_list == ["admin@example.org"]
    assert settings.test_account_domains_list == ["example.com", "test.local"]

    settings = settings_env(MIGRATIONS_DATABASE_URL="postgresql://u:p@localhost:5432/postgres")
    assert settings.sqlalchemy_migrations_url == "postgresql+psycopg://u:p@localhost:5432/postgres"


def test_database_url_optional(settings_env):
    settings = settings_env(DATABASE_URL=None, MIGRATIONS_DATABASE_URL=None)
    assert settings.sqlalchemy_database_url is None
    assert settings.sqlalchemy_migrations_url is None


def test_version_comes_from_repository_version_file():
    version_file = settings_module.REPO_ROOT / "VERSION"
    assert read_version() == version_file.read_text(encoding="utf-8").strip()
    assert get_settings().version == read_version()


def test_env_file_path_rules(monkeypatch, tmp_path):
    monkeypatch.setenv("ENV_FILE", "")
    assert settings_module.env_file_path() is None
    monkeypatch.setenv("ENV_FILE", "None")
    assert settings_module.env_file_path() is None
    custom = tmp_path / "custom.env"
    monkeypatch.setenv("ENV_FILE", str(custom))
    assert settings_module.env_file_path() == custom
    monkeypatch.delenv("ENV_FILE")
    assert settings_module.env_file_path() == settings_module.DEFAULT_ENV_FILE


def test_dotenv_file_is_read_when_configured(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("API_TITLE=From Dotenv\n", encoding="utf-8")
    monkeypatch.setenv("ENV_FILE", str(env_file))
    monkeypatch.delenv("API_TITLE", raising=False)
    assert load_settings().api_title == "From Dotenv"
