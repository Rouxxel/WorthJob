"""
#############################################################################
### Environment settings file
###
### @file settings.py
### @author WorthJob team
### @date 2026
#############################################################################

Typed, validated environment settings (secrets, URLs, provider switches).

Non-secret tunables (endpoint routes, rate limits, timeouts, weights) stay in
``config_file.json``; everything that differs per machine or is secret lives
in the environment / ``backend/.env`` and is read here.

Validation errors never include the offending values, only the variable
names, so secrets cannot leak into logs or terminals.
"""

# Native imports
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import parse_qs, urlsplit, urlunsplit

# Third-party imports
from pydantic import AliasChoices, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

"""VARIABLES-----------------------------------------------------------"""
BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"

# Hosts treated as local (no SSL enforced) for database URLs
_LOCAL_DB_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres", "test-db"}
_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$")
MIN_JWT_SECRET_LENGTH = 43  # secrets.token_urlsafe(32) produces 43 characters


class SettingsError(RuntimeError):
    """Raised when the environment configuration is invalid (no values included)."""


def read_version() -> str:
    """
    Read the product version from the repository ``VERSION`` file.

    Returns:
        str: The version string, or "0.0.0" when the file is missing.
    """
    for candidate in (REPO_ROOT / "VERSION", BACKEND_DIR / "VERSION", Path("/VERSION")):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8").strip()
    return "0.0.0"


def normalize_database_url(url: str) -> str:
    """
    Normalize a Postgres URL for SQLAlchemy + psycopg (v3).

    * ``postgres://`` / ``postgresql://`` become ``postgresql+psycopg://``.
    * ``sslmode=require`` is added for non-local hosts (for example Supabase)
      when no ``sslmode`` is given.

    Parameters:
        url (str): Connection string as copied from the provider dashboard.

    Returns:
        str: Normalized connection string.
    """
    parts = urlsplit(url.strip())
    scheme = parts.scheme
    if scheme in ("postgres", "postgresql"):
        scheme = "postgresql+psycopg"
    query = parts.query
    host = (parts.hostname or "").lower()
    if host and host not in _LOCAL_DB_HOSTS and "sslmode" not in parse_qs(query):
        query = f"{query}&sslmode=require" if query else "sslmode=require"
    return urlunsplit((scheme, parts.netloc, parts.path, query, parts.fragment))


class Settings(BaseSettings):
    """
    All environment-driven settings. Field names map to upper-case env vars
    (``database_url`` -> ``DATABASE_URL``). See ``backend/.env.example``.
    """

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    # --- Application ---
    app_env: Literal["local", "test", "production"] = "local"
    api_title: str = "WorthJob API"
    api_description: str = "WorthJob — know if a job is worth your time"
    log_level: str = "info"

    # --- Database (Supabase PostgreSQL) ---
    # Only the project reference (the <ref> in https://<ref>.supabase.co), not the URL
    supabase_project_ref: Optional[str] = Field(default=None, pattern=r"^[a-z0-9]{20}$")
    database_url: Optional[SecretStr] = None
    migrations_database_url: Optional[SecretStr] = None
    db_schema: str = Field(default="worthjob", pattern=r"^[a-z_][a-z0-9_]*$")
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=2, ge=0, le=50)
    test_database_url: Optional[SecretStr] = None

    # --- Authentication ---
    jwt_secret: Optional[SecretStr] = None
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_ttl_minutes: int = Field(default=1440, ge=5, le=60 * 24 * 30)

    # --- CORS ---
    allowed_origins: str = "http://localhost:8000"

    # --- MCP server and public API (MCP_IMPLEMENTATION_PLAN.md) ---
    mcp_enabled: bool = False
    # Public URL the API is served at (e.g. https://worthjob.onrender.com); its host is allowed by
    # the MCP transport's DNS-rebinding protection. Localhost is always allowed.
    public_base_url: Optional[str] = Field(default=None, pattern=r"^https?://[^/\s]+/?$")
    # Secret for HMAC-hashing API keys (ADR-0020); rotating it invalidates every key
    api_key_pepper: Optional[SecretStr] = None
    # Built-in OAuth 2.1 authorization server for MCP clients (ADR-0026)
    mcp_oauth_enabled: bool = False

    # --- AI provider ---
    llm_provider: Literal["gemini", "fake"] = "fake"
    gemini_api_key: Optional[SecretStr] = None
    gemini_model: str = "gemini-2.5-flash"
    # Generic tuning for whichever LLM provider is active; the GEMINI_* names are still
    # accepted as deprecated aliases so existing deployments don't break.
    llm_timeout_seconds: int = Field(
        default=60,
        ge=1,
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS", "GEMINI_TIMEOUT_SECONDS"),
    )
    llm_max_retries: int = Field(
        default=2,
        ge=0,
        le=10,
        validation_alias=AliasChoices("LLM_MAX_RETRIES", "GEMINI_MAX_RETRIES"),
    )
    gemini_api_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    # --- Research provider ---
    research_provider: Literal["tavily", "fake"] = "fake"
    tavily_api_key: Optional[SecretStr] = None
    # Same here: generic research tuning, with the TAVILY_* names as deprecated aliases.
    research_timeout_seconds: int = Field(
        default=20,
        ge=1,
        validation_alias=AliasChoices("RESEARCH_TIMEOUT_SECONDS", "TAVILY_TIMEOUT_SECONDS"),
    )
    research_max_queries_per_investigation: int = Field(
        default=6,
        ge=1,
        le=20,
        validation_alias=AliasChoices(
            "RESEARCH_MAX_QUERIES_PER_INVESTIGATION", "TAVILY_MAX_QUERIES_PER_INVESTIGATION"
        ),
    )
    tavily_api_base_url: str = "https://api.tavily.com"
    tavily_max_results_per_query: int = Field(default=5, ge=1, le=10)

    # --- CV storage ---
    storage_backend: Literal["supabase", "local"] = "local"
    local_storage_root: str = "./data/storage"
    cv_max_size_mb: int = Field(default=5, ge=1, le=50)
    cv_max_pages: int = Field(default=10, ge=1, le=100)
    supabase_storage_bucket: str = "cv-documents"
    supabase_storage_s3_endpoint: Optional[str] = None
    supabase_storage_s3_region: Optional[str] = None
    supabase_storage_s3_access_key_id: Optional[SecretStr] = None
    supabase_storage_s3_secret_access_key: Optional[SecretStr] = None

    # --- Job retrieval ---
    fetch_timeout_seconds: int = Field(default=10, ge=1)
    fetch_total_timeout_seconds: int = Field(default=20, ge=1)
    fetch_max_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    fetch_max_redirects: int = Field(default=5, ge=0, le=10)
    fetch_user_agent: str = "WorthJobBot/0.1"

    # --- Investigation runner ---
    max_concurrent_investigations: int = Field(default=3, ge=1)
    # Where investigations wait to run (ADR-0023): "memory" (in-process, the default) or
    # "postgres" (durable queue; survives restarts, supports separate workers)
    investigation_queue: Literal["memory", "postgres"] = "memory"
    # With the postgres queue: "all" = this API process also runs investigations, "api" = it only
    # enqueues them (run `python worker.py` separately)
    run_mode: Literal["all", "api"] = "all"
    investigation_timeout_seconds: int = Field(default=180, ge=10)

    # --- Analytics / admin ---
    admin_emails: str = ""
    test_account_domains: str = ""

    # --- Redis (optional) ---
    redis_enabled: bool = False
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: Optional[SecretStr] = None
    redis_db: int = 0

    # --- Optional integrations (disabled by default) ---
    apify_enabled: bool = False
    apify_api_token: Optional[SecretStr] = None
    community_intel_enabled: bool = False
    reddit_client_id: Optional[SecretStr] = None
    reddit_client_secret: Optional[SecretStr] = None
    reddit_user_agent: Optional[str] = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "Settings":
        """Cross-field rules. Messages name variables, never values."""
        problems = []
        secret = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
        if not secret:
            problems.append("JWT_SECRET is required")
        elif len(secret) < MIN_JWT_SECRET_LENGTH or _UUID_RE.match(secret):
            problems.append(
                f"JWT_SECRET must be a random secret of at least {MIN_JWT_SECRET_LENGTH} "
                "characters (not a UUID); generate one with "
                'python -c "import secrets; print(secrets.token_urlsafe(64))"'
            )
        if self.llm_provider == "gemini" and not _has(self.gemini_api_key):
            problems.append("GEMINI_API_KEY is required when LLM_PROVIDER=gemini")
        if self.research_provider == "tavily" and not _has(self.tavily_api_key):
            problems.append("TAVILY_API_KEY is required when RESEARCH_PROVIDER=tavily")
        for name in ("database_url", "migrations_database_url", "test_database_url"):
            value = getattr(self, name)
            if value is not None and "<" in value.get_secret_value():
                problems.append(f"{name.upper()} still contains a <placeholder>")
        if self.mcp_enabled and self.app_env == "production" and not self.public_base_url:
            problems.append("PUBLIC_BASE_URL is required when MCP_ENABLED=true in production")
        pepper = self.api_key_pepper.get_secret_value() if self.api_key_pepper else ""
        if pepper and len(pepper) < MIN_JWT_SECRET_LENGTH:
            problems.append(
                "API_KEY_PEPPER must be a random secret of at least "
                f"{MIN_JWT_SECRET_LENGTH} characters"
            )
        if self.mcp_enabled and self.app_env == "production" and not pepper:
            problems.append("API_KEY_PEPPER is required when MCP_ENABLED=true in production")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    # --- Derived values ---
    @property
    def version(self) -> str:
        """Product version from the repository VERSION file."""
        return read_version()

    @property
    def allowed_origins_list(self) -> list[str]:
        """CORS origins as a list."""
        return _split_csv(self.allowed_origins)

    @property
    def mcp_allowed_hosts(self) -> list[str]:
        """Host headers the MCP endpoint accepts: localhost plus PUBLIC_BASE_URL's host."""
        hosts = ["localhost", "127.0.0.1"]
        if self.public_base_url:
            hosts.append(self.public_base_url.split("://", 1)[1].rstrip("/").split(":")[0].lower())
        return [h for host in dict.fromkeys(hosts) for h in (host, f"{host}:*")]

    @property
    def admin_emails_list(self) -> list[str]:
        """Admin emails, lower-cased."""
        return [e.lower() for e in _split_csv(self.admin_emails)]

    @property
    def test_account_domains_list(self) -> list[str]:
        """Email domains flagged as test accounts, lower-cased."""
        return [d.lower() for d in _split_csv(self.test_account_domains)]

    @property
    def sqlalchemy_database_url(self) -> Optional[str]:
        """Normalized runtime database URL, or None when not configured."""
        if not _has(self.database_url):
            return None
        return normalize_database_url(self.database_url.get_secret_value())

    @property
    def sqlalchemy_migrations_url(self) -> Optional[str]:
        """Normalized migrations URL (falls back to the runtime URL)."""
        url = self.migrations_database_url if _has(self.migrations_database_url) else None
        if url is None:
            return self.sqlalchemy_database_url
        return normalize_database_url(url.get_secret_value())


def _has(value: Optional[SecretStr]) -> bool:
    return value is not None and bool(value.get_secret_value().strip())


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def env_file_path() -> Optional[Path]:
    """
    Resolve which dotenv file to read.

    ``ENV_FILE`` overrides the default ``backend/.env``. An empty value or
    ``none`` disables dotenv loading entirely (used by the test suite and CI;
    PowerShell cannot set an empty variable, so scripts there use ``none``).

    Returns:
        Path | None: The dotenv path, or None when disabled.
    """
    override = os.environ.get("ENV_FILE")
    if override is not None:
        disabled = override.strip().lower() in ("", "none")
        return None if disabled else Path(override)
    return DEFAULT_ENV_FILE


def load_settings() -> Settings:
    """
    Build and validate settings from the environment and the dotenv file.

    Returns:
        Settings: Validated settings.

    Raises:
        SettingsError: When configuration is invalid. Only variable names and
            rule descriptions are included, never values.
    """
    env_file = env_file_path()
    try:
        return Settings(_env_file=env_file if env_file and env_file.is_file() else None)
    except ValidationError as exc:
        details = []
        for error in exc.errors(include_input=False, include_url=False, include_context=False):
            location = ".".join(str(part).upper() for part in error.get("loc", ()))
            message = error.get("msg", "invalid value").removeprefix("Value error, ")
            details.append(f"{location}: {message}" if location else message)
        raise SettingsError("Invalid configuration: " + " | ".join(details)) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor for the application (clear with ``get_settings.cache_clear()``)."""
    return load_settings()
