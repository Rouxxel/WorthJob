"""
#############################################################################
### CV service file
###
### @file cv_service.py
### @author WorthJob team
### @date 2026
#############################################################################

CV lifecycle (PRD §12, plan Phase 6):

1. **Upload** (``upload``): validate → store under a random key in private
   storage → ``cv_documents`` row (``uploaded``). Any previous active CV is
   marked inactive and its file deleted (replacement semantics). Parsing is
   scheduled in the background.
2. **Parse** (``parse``): read the file → bounded text extraction → **redact
   contact details** → LLM ``cv_extraction`` → ``CandidateProfile`` stored in
   ``candidate_profiles`` (new version, ``user_reviewed_at`` reset). Skills the
   user added or marked as "don't have" survive a re-upload. The CV text itself
   is never stored or logged.
3. **Delete** (``delete``): remove the files, the ``cv_documents`` rows and the
   candidate profile. Snapshots inside past investigations remain until those
   reports are deleted (documented in SECURITY_PRIVACY.md).
"""

# Native imports
import asyncio
import uuid
from datetime import UTC, datetime
from typing import Optional

# Third-party imports
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.models.llm.candidate_schemas import CandidateProfile
from src.models.profile_models import CvStatus
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import CandidateProfileOrm, CvDocumentOrm, UserOrm
from src.services import analytics_service, prompt_service
from src.services.cv_document import MIN_CV_TEXT_CHARS, extract_text, validate_cv
from src.services.providers import factory as providers
from src.services.providers.errors import ProviderError
from src.services.storage.storage_provider import StorageError, get_storage, new_cv_key
from src.utils.custom_logger import log_handler
from src.utils.errors import AppError
from src.utils.redaction import redact_contact_details, strip_leading_name

"""VARIABLES-----------------------------------------------------------"""
NO_TEXT_MESSAGE = (
    "We couldn't read text from this PDF. If it's a scanned document, export it as a text-based "
    "PDF, or add your skills manually in your profile."
)
ANALYSIS_FAILED_MESSAGE = (
    "We couldn't analyse your CV right now. Please try uploading it again later."
)


def _storage_unavailable() -> AppError:
    return AppError(
        503, "STORAGE_UNAVAILABLE", "CV storage is temporarily unavailable. Please try again later."
    )


def to_status(cv: CvDocumentOrm) -> CvStatus:
    """Public metadata for a CV document."""
    return CvStatus(
        id=cv.id,
        original_filename=cv.original_filename,
        size_bytes=cv.size_bytes,
        uploaded_at=cv.uploaded_at,
        status=cv.status,
        parse_error=cv.parse_error,
    )


async def active_cv(session: AsyncSession, user_id: uuid.UUID) -> Optional[CvDocumentOrm]:
    """The user's current CV, if any."""
    result = await session.execute(
        select(CvDocumentOrm)
        .where(CvDocumentOrm.user_id == user_id, CvDocumentOrm.is_active.is_(True))
        .order_by(CvDocumentOrm.uploaded_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def upload(
    session: AsyncSession, user: UserOrm, data: bytes, filename: str, content_type: str
) -> CvDocumentOrm:
    """
    Validate, store and register a CV (parsing is scheduled by the caller).

    Raises:
        AppError: 400 for invalid files (see ``validate_cv``); 503 ``STORAGE_UNAVAILABLE``.
    """
    validated = validate_cv(data, filename, content_type)
    try:
        storage = get_storage()
        key = new_cv_key(user.id)
        await storage.put(key, validated.data, "application/pdf")
    except StorageError as exc:
        log_handler.error("CV upload storage failure: %s", exc)
        raise _storage_unavailable() from None

    previous = (
        (
            await session.execute(
                select(CvDocumentOrm).where(
                    CvDocumentOrm.user_id == user.id, CvDocumentOrm.is_active.is_(True)
                )
            )
        )
        .scalars()
        .all()
    )
    for old in previous:
        old.is_active = False
        try:
            await storage.delete(old.storage_key)
        except StorageError as exc:
            log_handler.warning("Could not delete replaced CV object: %s", exc)

    cv = CvDocumentOrm(
        user_id=user.id,
        storage_key=key,
        original_filename=validated.filename,
        size_bytes=validated.size_bytes,
        sha256=validated.sha256,
        uploaded_at=datetime.now(UTC),
        status="uploaded",
    )
    session.add(cv)
    await session.commit()
    await analytics_service.track(
        "cv_uploaded",
        user_id=user.id,
        is_test=user.is_test_account,
        properties={"pages": validated.pages, "replaced": bool(previous)},
    )
    return cv


async def _fail(session: AsyncSession, cv: CvDocumentOrm, message: str) -> None:
    cv.status = "failed"
    cv.parse_error = message
    await session.commit()


async def parse(cv_id: uuid.UUID) -> None:
    """
    Background task: build the candidate profile from a stored CV.

    Never raises: failures are recorded on the CV with a user-facing message.
    """
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        return
    async with sessionmaker() as session:
        cv = await session.get(CvDocumentOrm, cv_id)
        if cv is None or not cv.is_active or cv.status != "uploaded":
            return
        try:
            data = await get_storage().get(cv.storage_key)
            text = await asyncio.to_thread(extract_text, data)
        except (StorageError, Exception) as exc:  # pylint: disable=broad-exception-caught
            log_handler.error("CV %s could not be read: %s", cv_id, type(exc).__name__)
            await _fail(session, cv, ANALYSIS_FAILED_MESSAGE)
            return
        if len(text) < MIN_CV_TEXT_CHARS:
            await _fail(session, cv, NO_TEXT_MESSAGE)
            return

        llm = providers.get_llm_provider()
        prompt = prompt_service.render(
            "cv_extraction",
            strip_leading_name(redact_contact_details(text)),
            {"task": "candidate_profile"},
        )
        try:
            profile = await llm.generate_structured(
                prompt.versioned_id, prompt.text, CandidateProfile
            )
        except ProviderError as exc:
            log_handler.warning("CV %s analysis failed (%s %s)", cv_id, exc.provider, exc.code)
            await _fail(session, cv, ANALYSIS_FAILED_MESSAGE)
            return

        existing = (
            await session.execute(
                select(CandidateProfileOrm)
                .where(CandidateProfileOrm.user_id == cv.user_id)
                .order_by(CandidateProfileOrm.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        merged = _merge_user_input(profile, existing.data if existing else None)
        if existing:
            existing.data = merged
            existing.version += 1
            existing.cv_document_id = cv.id
            existing.user_reviewed_at = None
        else:
            session.add(
                CandidateProfileOrm(
                    user_id=cv.user_id, cv_document_id=cv.id, data=merged, version=1
                )
            )
        cv.status = "parsed"
        cv.parse_error = None
        await session.commit()
        log_handler.info("CV %s parsed (%d skills)", cv_id, len(merged.get("skills", [])))


def _merge_user_input(profile: CandidateProfile, previous: Optional[dict]) -> dict:
    """Keep user-added skills and "don't have" skills from the previous profile."""
    data = profile.model_dump(mode="json")
    if not previous:
        return CandidateProfile.model_validate(data).model_dump(mode="json")
    user_skills = [s for s in previous.get("skills", []) if s.get("source") == "user"]
    data["skills"] = data.get("skills", []) + user_skills
    data["explicitly_lacking_skills"] = previous.get("explicitly_lacking_skills", [])
    return CandidateProfile.model_validate(data).model_dump(mode="json")


async def delete_cv(session: AsyncSession, user: UserOrm) -> None:
    """
    Delete every CV file and row of the user, and their candidate profile.

    Raises:
        AppError: 404 ``CV_NOT_FOUND``; 503 ``STORAGE_UNAVAILABLE``.
    """
    documents = (
        (await session.execute(select(CvDocumentOrm).where(CvDocumentOrm.user_id == user.id)))
        .scalars()
        .all()
    )
    if not documents:
        raise AppError(404, "CV_NOT_FOUND", "You haven't uploaded a CV.")
    try:
        storage = get_storage()
        for document in documents:
            await storage.delete(document.storage_key)
    except StorageError as exc:
        log_handler.error("CV deletion storage failure: %s", exc)
        raise _storage_unavailable() from None
    await session.execute(delete(CandidateProfileOrm).where(CandidateProfileOrm.user_id == user.id))
    await session.execute(delete(CvDocumentOrm).where(CvDocumentOrm.user_id == user.id))
    await session.commit()


async def check_storage_on_startup() -> None:
    """Log whether CV storage is reachable (startup check; never fails startup)."""
    try:
        storage = get_storage()
        ok = await storage.check()
    except StorageError as exc:
        log_handler.warning("CV storage not configured: %s", exc)
        return
    if ok:
        log_handler.info("CV storage reachable (%s)", storage.name)
    else:
        log_handler.warning("CV storage (%s) is not reachable; CV uploads will fail", storage.name)
