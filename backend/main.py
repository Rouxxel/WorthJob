"""
#############################################################################
### Main backend file
###
### @file main.py
### @author Sebastian Russo
### @date 2025
#############################################################################

This module creates the WorthJob FastAPI application: settings validation,
routers, CORS, rate limiter, global error handlers, and startup/shutdown
of shared resources (database engine, optional Redis).
"""

# Native imports
import asyncio
import os
import sys
from pathlib import Path
from contextlib import AsyncExitStack, asynccontextmanager

# Third-party imports
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route
from slowapi.errors import RateLimitExceeded

# Configuration (validated first: the app refuses to start on invalid settings)
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings

# Other files imports
from src.utils.custom_logger import log_handler
from src.utils.errors import register_exception_handlers
from src.utils.limiter import limiter
from src.utils.request_limiter import rate_limit_handler

# Resources imports
from src.resources.cache.redis_client import close_redis
from src.resources.db.engine import dispose_engine, get_sessionmaker
from src.services.cv_service import check_storage_on_startup
from src.services.history_service import purge_loop
from src.services.investigation_runner import get_runner, recover_interrupted_investigations

# Endpoints imports
from src.api_endpoints.health_endpoint import router as health_router
from src.api_endpoints.root_endpoint import router as root_router
from src.api_endpoints.routers.auth.login import router as auth_login_router
from src.api_endpoints.routers.auth.register import router as auth_register_router
from src.api_endpoints.routers.jobs.analyze import router as jobs_analyze_router
from src.api_endpoints.routers.jobs.get_status import router as jobs_status_router
from src.api_endpoints.routers.jobs.submit_manual_input import router as jobs_manual_router
from src.api_endpoints.routers.reports.get_report import router as reports_get_router
from src.api_endpoints.routers.reports.list_reports import router as list_reports_router
from src.api_endpoints.routers.reports.delete_report import router as delete_report_router
from src.api_endpoints.routers.reports.submit_feedback import router as submit_feedback_router
from src.api_endpoints.routers.analytics.track_event import router as track_event_router
from src.api_endpoints.routers.analytics.admin_metrics import router as admin_metrics_router
from src.api_endpoints.routers.users.delete_me import router as delete_me_router
from src.api_endpoints.routers.profile.get_profile import router as profile_get_profile_router
from src.api_endpoints.routers.profile.update_profile import router as profile_update_profile_router
from src.api_endpoints.routers.profile.get_questionnaire import (
    router as profile_get_questionnaire_router,
)
from src.api_endpoints.routers.profile.update_preferences import (
    router as profile_update_preferences_router,
)
from src.api_endpoints.routers.profile.upload_cv import router as profile_upload_cv_router
from src.api_endpoints.routers.profile.get_cv import router as profile_get_cv_router
from src.api_endpoints.routers.profile.delete_cv import router as profile_delete_cv_router
from src.api_endpoints.routers.users.get_me import router as users_me_router
from src.api_endpoints.routers.api_keys.api_usage import router as api_keys_usage_router
from src.api_endpoints.routers.api_keys.create_api_key import router as api_keys_create_router
from src.api_endpoints.routers.api_keys.list_api_keys import router as api_keys_list_router
from src.api_endpoints.routers.api_keys.revoke_api_key import router as api_keys_revoke_router
from src.api_endpoints.routers.public_v1.check_job_url import router as v1_check_url_router
from src.api_endpoints.routers.public_v1.create_investigation import (
    router as v1_create_router,
)
from src.api_endpoints.routers.public_v1.get_evidence import router as v1_evidence_router
from src.api_endpoints.routers.public_v1.get_investigation import router as v1_get_router
from src.api_endpoints.routers.public_v1.get_schema import router as v1_schema_router
from src.api_endpoints.routers.analytics.revoke_api_keys import router as admin_revoke_keys_router
from src.mcp_server.server import ExactPathApp, build_mcp_app, build_mcp_server
from src.api_endpoints.routers.oauth.authorize import router as oauth_authorize_router
from src.api_endpoints.routers.oauth.register import router as oauth_register_router
from src.api_endpoints.routers.oauth.revoke import router as oauth_revoke_router
from src.api_endpoints.routers.oauth.token import router as oauth_token_router
from src.api_endpoints.routers.oauth.well_known import router as oauth_well_known_router
from src.services import oauth_service

# psycopg's async mode cannot run on Windows' default ProactorEventLoop
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


"""API APP-----------------------------------------------------------"""


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup and shutdown of shared resources."""
    settings = get_settings()
    log_handler.info(
        "WorthJob API %s starting (env=%s, llm=%s, research=%s, storage=%s)",
        settings.version,
        settings.app_env,
        settings.llm_provider,
        settings.research_provider,
        settings.storage_backend,
    )
    durable_queue = settings.investigation_queue == "postgres"
    # With the durable queue, interrupted jobs are re-queued by the worker instead of failed
    if config_loader["investigations"]["recover_stale_on_startup"] and not durable_queue:
        try:
            await recover_interrupted_investigations()
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.warning("Startup recovery skipped: %s", type(exc).__name__)
    await check_storage_on_startup()
    purge_task = asyncio.create_task(purge_loop(), name="retention-purge")
    if durable_queue and settings.run_mode == "all" and get_sessionmaker() is not None:
        get_runner().start_worker()
    async with AsyncExitStack() as stack:
        mcp_server = getattr(_app.state, "mcp_server", None)
        if mcp_server is not None:
            # A mounted app's own lifespan never runs: the host must start the MCP session manager
            await stack.enter_async_context(mcp_server.session_manager.run())
            log_handler.info("MCP server enabled at /mcp")
        yield
    purge_task.cancel()
    await get_runner().shutdown()
    await dispose_engine()
    close_redis()
    log_handler.info("WorthJob API shutting down")


def create_app() -> FastAPI:
    """
    Build the FastAPI application.

    Returns:
        FastAPI: Configured application instance.
    """
    settings = get_settings()
    application = FastAPI(
        lifespan=lifespan,
        title=settings.api_title,
        version=settings.version,
        description=settings.api_description,
    )

    # Rate limiter and its 429 handler
    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, rate_limit_handler)

    # Standard error responses without internals
    register_exception_handlers(application)

    # CORS: only the configured origins (the Chrome extension and local tools)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # Routers
    application.include_router(root_router)
    application.include_router(health_router)
    application.include_router(auth_register_router)
    application.include_router(auth_login_router)
    application.include_router(users_me_router)
    application.include_router(jobs_analyze_router)
    application.include_router(jobs_status_router)
    application.include_router(jobs_manual_router)
    application.include_router(list_reports_router)
    application.include_router(reports_get_router)
    application.include_router(delete_report_router)
    application.include_router(submit_feedback_router)
    application.include_router(track_event_router)
    application.include_router(admin_metrics_router)
    application.include_router(delete_me_router)
    application.include_router(profile_get_profile_router)
    application.include_router(profile_update_profile_router)
    application.include_router(profile_get_questionnaire_router)
    application.include_router(profile_update_preferences_router)
    application.include_router(profile_upload_cv_router)
    application.include_router(profile_get_cv_router)
    application.include_router(profile_delete_cv_router)
    application.include_router(api_keys_usage_router)
    application.include_router(api_keys_create_router)
    application.include_router(api_keys_list_router)
    application.include_router(api_keys_revoke_router)
    application.include_router(admin_revoke_keys_router)

    # Public API v1 and MCP server (Streamable HTTP) at /mcp, only when enabled
    # (MCP_IMPLEMENTATION_PLAN.md)
    if settings.mcp_enabled:
        for v1_router in (
            v1_create_router,
            v1_get_router,
            v1_evidence_router,
            v1_check_url_router,
            v1_schema_router,
        ):
            application.include_router(v1_router)
        mcp_server = build_mcp_server()
        application.state.mcp_server = mcp_server
        mcp_app = build_mcp_app(mcp_server)
        if oauth_service.enabled():
            # Built-in OAuth 2.1 authorization server for MCP clients (ADR-0026)
            for oauth_router in (
                oauth_well_known_router,
                oauth_register_router,
                oauth_authorize_router,
                oauth_token_router,
                oauth_revoke_router,
            ):
                application.include_router(oauth_router)
        application.router.routes.append(Route("/mcp", endpoint=ExactPathApp(mcp_app, "/mcp")))
        application.mount("/mcp", mcp_app)
    return application


app = create_app()


def _check_runtime() -> None:
    """
    Stop with a clear message when started outside the project's virtualenv.

    A global Python usually has other package versions (for example an older
    uvicorn without custom event-loop support), which fails with confusing errors.
    """
    from importlib.metadata import PackageNotFoundError, version  # pylint: disable=import-outside-toplevel

    pins = {}
    requirements = Path(__file__).with_name("requirements.txt")
    for line in requirements.read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.lstrip().startswith("#"):
            name, pinned = line.split("==", 1)
            pins[name.strip().lower()] = pinned.strip()
    mismatched = []
    for name in ("uvicorn", "fastapi", "sqlalchemy", "psycopg"):
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = "missing"
        if name in pins and installed != pins[name]:
            mismatched.append(f"{name} {installed} (requires {pins[name]})")
    if mismatched:
        venv_python = r".venv\Scripts\python" if sys.platform == "win32" else ".venv/bin/python"
        sys.exit(
            "WorthJob must run with the project's virtualenv; this Python has "
            + ", ".join(mismatched)
            + f".\nRun:  {venv_python} main.py   (or start.bat / start.sh),"
            + "\nor activate it first (.venv\\Scripts\\activate) and run:"
            + " pip install -r requirements.txt"
        )


"""Start server-----------------------------------------------------------"""
if __name__ == "__main__":
    _check_runtime()
    uvicorn.run(
        config_loader["network"]["uvicorn_app_reference"],
        host=config_loader["network"]["host"],
        # Hosts like Render and Railway assign the port through $PORT
        port=int(os.environ.get("PORT") or config_loader["network"]["server_port"]),
        reload=config_loader["network"]["reload"],
        workers=config_loader["network"]["workers"],
        proxy_headers=config_loader["network"]["proxy_headers"],
        # Off: uvicorn's access log writes client IP addresses (project rule: never log IPs)
        access_log=config_loader["network"]["access_log"],
        loop="asyncio:SelectorEventLoop",  # psycopg async needs a selector loop (Windows)
    )
    # API docs available at: http://127.0.0.1:8000/docs
