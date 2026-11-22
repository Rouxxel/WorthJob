"""
#############################################################################
### Authentication service file
###
### @file auth_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Registration, login and the current-user view (PRD §4.1 step 1, §17).

Login protections:
* Every failure returns the same 401 ``AUTH_INVALID_CREDENTIALS`` message,
  whether the email is unknown, the password is wrong or the account is
  temporarily locked, so responses don't reveal which accounts exist.
* Unknown emails still run a password verification against a dummy hash to
  keep response timing similar.
* After ``max_failed_logins`` consecutive failures the account is locked for
  ``lockout_minutes`` (config_file.json ``auth``); IP rate limits apply on top.
"""

# Native imports
from datetime import UTC, datetime, timedelta

# Third-party imports
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.models.auth_models import LoginRequest, RegisterRequest, TokenResponse
from src.models.user_models import OnboardingState, PlanState, UserResponse
from src.resources.db.orm import UserOrm, UserProfileOrm
from src.resources.db.repositories.user_repository import (
    OnboardingRepository,
    ProfileRepository,
    UserRepository,
)
from src.services import plan_service
from src.services import analytics_service
from src.utils.custom_logger import log_handler
from src.utils.errors import AppError
from src.utils.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from src.utils.validators import validate_email_format, validate_password_format

"""VARIABLES-----------------------------------------------------------"""
INVALID_CREDENTIALS_MESSAGE = (
    "Invalid email or password. After several failed attempts, sign-in is paused for a few minutes."
)


def _invalid_credentials() -> AppError:
    """The single, generic login failure (same for every cause)."""
    return AppError(401, "AUTH_INVALID_CREDENTIALS", INVALID_CREDENTIALS_MESSAGE)


"""METHODS-----------------------------------------------------------"""


def normalize_email(email: str) -> str:
    """Canonical form used for storage and lookup (trimmed, lower-case)."""
    return email.strip().lower()


def _email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1]


async def build_user_response(session: AsyncSession, user: UserOrm) -> UserResponse:
    """
    Build the public view of a user, including onboarding progress.

    Parameters:
        session (AsyncSession): Open session.
        user (UserOrm): The account.

    Returns:
        UserResponse: Safe representation (no password data).
    """
    profile = await ProfileRepository(session, user.id).get_own()
    onboarding = OnboardingRepository(session, user.id)
    return UserResponse(
        id=user.id,
        email=user.email,
        is_admin=user.is_admin,
        created_at=user.created_at,
        display_name=profile.display_name if profile else None,
        onboarding=OnboardingState(
            has_cv=await onboarding.has_active_cv(),
            preferences_completed=await onboarding.preferences_completed(),
        ),
        plan=PlanState(**(await plan_service.usage(session, user)).to_dict()),
    )


async def _token_response(session: AsyncSession, user: UserOrm) -> TokenResponse:
    token, expires_in = create_access_token(user.id)
    return TokenResponse(
        access_token=token, expires_in=expires_in, user=await build_user_response(session, user)
    )


async def register(session: AsyncSession, payload: RegisterRequest) -> TokenResponse:
    """
    Create an account and its empty profile, and sign the user in.

    Parameters:
        session (AsyncSession): Open session (committed here).
        payload (RegisterRequest): Email, password, optional display name.

    Returns:
        TokenResponse: Access token and the new user.

    Raises:
        AppError: 400 ``AUTH_INVALID_EMAIL`` / ``AUTH_WEAK_PASSWORD``, 409 ``AUTH_EMAIL_TAKEN``.
    """
    try:
        validate_email_format(payload.email.strip())
    except HTTPException:
        raise AppError(400, "AUTH_INVALID_EMAIL", "Please enter a valid email address.") from None
    try:
        validate_password_format(payload.password)
    except HTTPException as exc:
        raise AppError(400, "AUTH_WEAK_PASSWORD", str(exc.detail)) from None

    email = normalize_email(payload.email)
    settings = get_settings()
    users = UserRepository(session)
    if await users.get_by_email(email) is not None:
        raise AppError(409, "AUTH_EMAIL_TAKEN", "An account with this email already exists.")

    is_test = _email_domain(email) in settings.test_account_domains_list
    try:
        user = await users.create(
            email=email,
            password_hash=hash_password(payload.password),
            is_admin=email in settings.admin_emails_list,
            is_test_account=is_test,
        )
        display_name = payload.display_name.strip() if payload.display_name else None
        session.add(UserProfileOrm(user_id=user.id, display_name=display_name or None))
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise AppError(
            409, "AUTH_EMAIL_TAKEN", "An account with this email already exists."
        ) from None
    await session.refresh(user)

    log_handler.info("Account created (test=%s)", is_test)
    await analytics_service.track("account_created", user_id=user.id, is_test=is_test)
    return await _token_response(session, user)


async def login(session: AsyncSession, payload: LoginRequest) -> TokenResponse:
    """
    Verify credentials and issue an access token.

    Parameters:
        session (AsyncSession): Open session (committed here).
        payload (LoginRequest): Email and password.

    Returns:
        TokenResponse: Access token and the user.

    Raises:
        AppError: 401 ``AUTH_INVALID_CREDENTIALS`` for every kind of failure.
    """
    now = datetime.now(UTC)
    user = await UserRepository(session).get_by_email(normalize_email(payload.email))
    if user is None or (user.locked_until is not None and user.locked_until > now):
        verify_password(DUMMY_HASH, payload.password)
        raise _invalid_credentials()

    if not verify_password(user.password_hash, payload.password):
        user.failed_login_count += 1
        if user.failed_login_count >= config_loader["auth"]["max_failed_logins"]:
            user.locked_until = now + timedelta(minutes=config_loader["auth"]["lockout_minutes"])
            user.failed_login_count = 0
            log_handler.warning("Account temporarily locked after repeated failed logins")
        await session.commit()
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    # ADMIN_EMAILS is the source of truth: grant or revoke admin on every sign-in
    user.is_admin = user.email in get_settings().admin_emails_list
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    await session.commit()
    await session.refresh(user)
    return await _token_response(session, user)
