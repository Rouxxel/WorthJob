"""
#############################################################################
### Investigation pipeline file
###
### @file investigation_pipeline.py
### @author WorthJob team
### @date 2026
#############################################################################

Orchestrates one investigation through the PRD §14 stages (plan §4.2):

    queued -> fetching -> extracting -> researching -> analyzing -> scoring -> completed
                 |             |
                 +-------------+--> needs_manual_input (user pastes the description)
                 +--> failed (URL_BLOCKED: address not allowed by the SSRF guard)

Each stage records its status and progress in its own database session.

* **Phase 3:** ``fetching`` (SSRF-safe retrieval, reusing a shared job fetched
  within ``job_refresh_hours``) and ``extracting`` (JSON-LD / meta / text, or
  the pasted description) are real. Results are stored on the shared job
  (fetched pages only) and on the investigation (``extracted_job``).
* **Phase 4:** ``extracting`` adds AI normalization (prompt
  ``job_normalization``), ``researching`` runs independent research and stores
  evidence, and ``analyzing`` runs the evidence-based analysis (prompt
  ``evidence_analysis``) with code-level finding validation. Provider failures
  *degrade* the run (recorded in ``analysis.degradations``) instead of failing it.
* ``scoring`` and the three engines are still stubs (Phases 5–8), so reports
  remain clearly labelled placeholders.
"""

# Native imports
import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Optional
from urllib.parse import urlsplit

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db.engine import get_sessionmaker
from src.engines.alignment_engine import (
    ALIGNMENT_ENGINE_VERSION,
    AlignmentAssessment,
    assess_alignment,
    dimensions_to_assess,
    llm_dealbreakers,
)
from src.engines.fit_engine import FIT_ENGINE_VERSION, FitAssessment, assess_fit
from src.engines.trust_engine import TRUST_ENGINE_VERSION, assess_trust
from src.resources.db.orm import (
    AlignmentAssessmentOrm,
    FitAssessmentOrm,
    InvestigationOrm,
    JobOrm,
    RiskReportOrm,
    UserOrm,
)
from src.resources.db.repositories.investigation_repository import PipelineRepository
from src.models.llm.analysis_schemas import EvidenceAnalysis, JobNormalization
from src.models.llm.engine_schemas import AlignmentSignals, FitMapping
from src.services import analytics_service, byok_service, prompt_service, research_service
from src.services.findings import validate_findings
from src.services.narrative_service import narrate
from src.services.recommendation_service import (
    LABEL_TEXT,
    RECOMMENDATION_VERSION,
    EngineSummary,
    Recommendation,
    recommend,
)
from src.services.job_extraction_service import ExtractedJob, extract_from_html, extract_from_text
from src.services.providers import factory as providers
from src.services.providers.errors import ProviderError
from src.services.retrieval.fetcher import FetchResult, fetch_job_page, looks_like_block_text
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
PIPELINE_VERSION = "pipeline-1.0"
EXTRACTION_VERSION = "deterministic-0.1"
STAGE_LABELS = {
    "queued": "Queued",
    "fetching": "Retrieving advertisement",
    "extracting": "Reading job details",
    "researching": "Researching employer and vacancy",
    "analyzing": "Evaluating trust, fit and alignment",
    "scoring": "Building your report",
    "completed": "Report ready",
    "needs_manual_input": "We couldn't read this page. Paste the job description.",
    "failed": "Analysis failed",
}
# (status, progress) of the stages after extraction (stubs until Phases 4–8)
LATER_STAGES: tuple[tuple[str, int], ...] = (
    ("researching", 50),
    ("analyzing", 70),
    ("scoring", 90),
)
STAGES: tuple[tuple[str, int], ...] = (("fetching", 10), ("extracting", 30), *LATER_STAGES)

MANUAL_INPUT_REASONS = {
    "manual_only": (
        "RETRIEVAL_MANUAL_ONLY",
        "This site's terms don't allow automatic reading of its job pages, so WorthJob doesn't "
        "access it. Open the ad, copy its description and paste it here to continue.",
    ),
    "blocked": (
        "RETRIEVAL_BLOCKED",
        "This site doesn't allow automatic reading (sign-in wall or bot protection). "
        "Paste the job description to continue.",
    ),
    "not_found": (
        "RETRIEVAL_NOT_FOUND",
        "The advertisement page wasn't found (it may have been removed). "
        "If you still have the text, paste it to continue.",
    ),
    "too_large": (
        "RETRIEVAL_FAILED",
        "This page is too large to read. Paste the job description to continue.",
    ),
    "unsupported": (
        "RETRIEVAL_FAILED",
        "This link isn't a web page we can read. Paste the job description to continue.",
    ),
    "unreachable": (
        "RETRIEVAL_FAILED",
        "We couldn't reach this page. Paste the job description to continue.",
    ),
    "too_little_text": (
        "TOO_LITTLE_TEXT",
        "We couldn't find the job details on this page. Paste the job description to continue.",
    ),
    "manual_too_short": (
        "TOO_LITTLE_TEXT",
        "The pasted description is too short to analyse. Paste the full job advertisement text.",
    ),
}
URL_BLOCKED_MESSAGE = (
    "This address can't be analysed because it points to a private or local network."
)


class _StopPipeline(Exception):
    """Internal: the investigation moved to a terminal state; stop processing."""


"""METHODS-----------------------------------------------------------"""


async def _stub_stage(_investigation_id: uuid.UUID, _stage: str) -> None:
    """Placeholder for real stage work (Phases 4–8); only paces the progress display."""
    delay = float(config_loader["investigations"]["stub_stage_delay_seconds"])
    if delay > 0:
        await asyncio.sleep(delay)


async def _set(investigation_id: uuid.UUID, status: str, progress: int, **values) -> None:
    async with get_sessionmaker()() as session:
        await PipelineRepository(session).set_progress(investigation_id, status, progress, **values)


async def _needs_manual_input(investigation_id: uuid.UUID, reason: str) -> None:
    code, message = MANUAL_INPUT_REASONS[reason]
    await _set(
        investigation_id,
        "needs_manual_input",
        30,
        stage=None,
        error_code=code,
        error_message_public=message,
    )
    log_handler.info("Investigation %s needs manual input (%s)", investigation_id, code)
    raise _StopPipeline


def _is_fresh(job: JobOrm) -> bool:
    if job.retrieved_at is None or not (job.structured or {}).get("extracted"):
        return False
    max_age = timedelta(hours=config_loader["investigations"]["job_refresh_hours"])
    return datetime.now(UTC) - job.retrieved_at < max_age


async def _store_fetched_job(
    job_id: uuid.UUID, result: FetchResult, extracted: ExtractedJob
) -> None:
    """Save a successfully fetched page's details on the shared job row."""
    async with get_sessionmaker()() as session:
        job = await session.get(JobOrm, job_id)
        job.title = extracted.title
        job.company = extracted.company
        job.location = extracted.location
        job.employment_type = extracted.employment_type
        job.work_mode = extracted.work_mode
        job.salary = extracted.salary
        job.description_text = extracted.description_text
        job.structured = {
            "extracted": extracted.to_dict(),
            "final_url": result.final_url,
            "redirects": result.redirects,
            "extraction_version": EXTRACTION_VERSION,
        }
        job.retrieval_method = "fetch"
        job.content_hash = result.content_hash
        job.retrieved_at = datetime.now(UTC)
        await session.commit()


def is_manual_only(url: str) -> bool:
    """
    Domains whose terms prohibit automated access (``retrieval.manual_only_domains``).

    For these, WorthJob never fetches the page (neither directly nor through a
    research provider); the user pastes the description instead. Decision record:
    SECURITY_PRIVACY.md section 2c-bis (LinkedIn, 2026-11-22).
    """
    host = (urlsplit(url).hostname or "").lower()
    return any(
        host == d or host.endswith("." + d)
        for d in config_loader["retrieval"]["manual_only_domains"]
    )


async def _extract_fallback(job: JobOrm, reason: str) -> Optional[ExtractedJob]:
    """
    Retrieval fallback for sites that block direct reading (GAPS G-120).

    Asks the research provider (Tavily Extract) for the page text when the direct
    fetch was ``blocked``, ``unreachable`` or gave too little text. The URL has
    already passed the SSRF guard, and the provider fetches from its own servers.
    Disabled per domain with ``retrieval.extract_fallback.denied_domains``.

    Returns:
        ExtractedJob | None: The extraction (``source="extract"``), or None to ask
        the user for the description.
    """
    cfg = config_loader["retrieval"]["extract_fallback"]
    host = (urlsplit(job.source_url).hostname or "").lower()
    if not cfg["enabled"] or reason not in cfg["outcomes"]:
        return None
    if any(host == d or host.endswith("." + d) for d in cfg["denied_domains"]):
        return None
    research = providers.get_research_provider()
    text = None
    for attempt in range(cfg["attempts"]):
        try:
            text = await research.extract(job.source_url)
        except ProviderError as exc:
            log_handler.warning("Extract fallback failed (%s %s)", exc.provider, exc.code)
            return None
        if text:
            break
        if attempt + 1 < cfg["attempts"]:
            await asyncio.sleep(1)
    if not text or len(text) < cfg["min_chars"]:
        log_handler.info(
            "Extract fallback for %s: %s; asking for the description",
            host,
            f"too little text ({len(text)} chars)" if text else "no content returned",
        )
        return None
    if looks_like_block_text(text):
        log_handler.info("Extract fallback for %s returned an access/browser-check page", host)
        return None
    extracted = extract_from_text(text)
    extracted.source = "extract"
    if not extracted.has_enough_text:
        return None
    async with get_sessionmaker()() as session:
        row = await session.get(JobOrm, job.id)
        row.title = extracted.title
        row.description_text = extracted.description_text
        row.structured = {
            "extracted": extracted.to_dict(),
            "retrieved_via": research.name,
            "extraction_version": EXTRACTION_VERSION,
        }
        row.retrieval_method = "extract"
        row.content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        row.retrieved_at = datetime.now(UTC)
        await session.commit()
    log_handler.info("Retrieved %s through %s extract fallback (%s)", host, research.name, reason)
    return extracted


async def _fetch_and_extract(investigation: InvestigationOrm) -> ExtractedJob:
    """Stages ``fetching`` and ``extracting`` for a URL (no pasted description)."""
    async with get_sessionmaker()() as session:
        job = await session.get(JobOrm, investigation.job_id)
    if _is_fresh(job):
        await _set(investigation.id, "extracting", 30)
        return ExtractedJob(**job.structured["extracted"])

    if is_manual_only(job.source_url):
        log_handler.info(
            "Investigation %s: manual-only domain, no automated access", investigation.id
        )
        await _needs_manual_input(investigation.id, "manual_only")
    result = await fetch_job_page(job.source_url)
    if result.outcome == "forbidden_address":
        await _set(
            investigation.id,
            "failed",
            10,
            stage=None,
            error_code="URL_BLOCKED",
            error_message_public=URL_BLOCKED_MESSAGE,
        )
        log_handler.warning(
            "Investigation %s blocked by SSRF guard (%s)", investigation.id, result.reason
        )
        raise _StopPipeline
    if result.outcome != "ok":
        log_handler.info(
            "Retrieval for %s: %s (%s)", investigation.id, result.outcome, result.reason
        )
        fallback = await _extract_fallback(job, result.outcome)
        if fallback is None:
            await _needs_manual_input(investigation.id, result.outcome)
        await _set(investigation.id, "extracting", 30)
        return fallback

    await _set(investigation.id, "extracting", 30)
    extracted = extract_from_html(result.text)
    if not extracted.has_enough_text:
        fallback = await _extract_fallback(job, "too_little_text")
        if fallback is None:
            await _needs_manual_input(investigation.id, "too_little_text")
        return fallback
    await _store_fetched_job(job.id, result, extracted)
    return extracted


def _normalization_fallback(extracted: ExtractedJob) -> JobNormalization:
    """Job fields from deterministic extraction (used when the LLM is unavailable)."""
    work_mode = (
        extracted.work_mode if extracted.work_mode in ("remote", "hybrid", "onsite") else "unknown"
    )
    return JobNormalization(
        title=extracted.title,
        company=extracted.company,
        company_website=extracted.company_url,
        location=extracted.location,
        work_mode=work_mode,
    )


async def _normalize(llm, extracted: ExtractedJob, degradations: list[str]) -> JobNormalization:
    prompt = prompt_service.render(
        "job_normalization",
        extracted.description_text,
        {"job": {k: v for k, v in extracted.to_dict().items() if k != "description_text"}},
    )
    try:
        return await llm.generate_structured(prompt.versioned_id, prompt.text, JobNormalization)
    except ProviderError as exc:
        log_handler.warning("Normalization degraded (%s %s)", exc.provider, exc.code)
        degradations.append(f"normalization:{exc.code}")
        return _normalization_fallback(extracted)


async def _analyze_evidence(
    llm, normalized: JobNormalization, job_text: str, evidence: list[dict], degradations: list[str]
) -> dict:
    context = {
        "job": normalized.model_dump(exclude={"research_queries"}),
        "evidence": [
            {
                k: item.get(k)
                for k in ("id", "source_type", "url", "title", "summary", "reliability")
            }
            for item in evidence
        ],
    }
    prompt = prompt_service.render("evidence_analysis", job_text, context)
    try:
        analysis = await llm.generate_structured(prompt.versioned_id, prompt.text, EvidenceAnalysis)
    except ProviderError as exc:
        log_handler.warning("Evidence analysis degraded (%s %s)", exc.provider, exc.code)
        degradations.append(f"evidence_analysis:{exc.code}")
        return {"available": False, "findings": [], "unknowns": ["AI analysis was unavailable."]}
    data = analysis.model_dump(exclude={"findings"})
    data["available"] = True
    data["findings"] = validate_findings(analysis.findings, {item["id"] for item in evidence})
    return data


ALL_FEATURES = ["trust", "fit", "alignment"]
LOCKED_FIT = "Candidate Fit is included in the Plus and Pro plans."
LOCKED_ALIGNMENT = "Personal Alignment is included in the Plus and Pro plans."


def _features(investigation: InvestigationOrm) -> list[str]:
    """Engines in the plan this investigation was created under (older ones: all)."""
    return list((investigation.engine_versions or {}).get("features") or ALL_FEATURES)


async def _none():
    return None


EVIDENCE_CONFIDENCE_CAP = "medium"


async def _llm_for(investigation: InvestigationOrm):
    """
    WorthJob's LLM, or for full-mode API investigations the caller's own (M8). A full-mode
    investigation whose key isn't in this process's memory fails as ``LLM_KEY_UNAVAILABLE``.
    """
    if investigation.source != "api" or investigation.analysis_mode != "full":
        return providers.get_llm_provider()
    config = byok_service.take(investigation.id)
    if config is not None:
        return byok_service.provider_for(config)
    async with get_sessionmaker()() as session:
        await PipelineRepository(session).mark_failed(
            investigation.id,
            "LLM_KEY_UNAVAILABLE",
            "The LLM key for this investigation is no longer available. Please send it again.",
        )
    raise _StopPipeline()


async def _complete_evidence_mode(
    investigation: InvestigationOrm, trust, stored_analysis: dict, extracted, is_test: bool
) -> None:
    """
    Finish an evidence-mode investigation: deterministic Trust only, no label, no narrative.

    Trust confidence is capped at ``medium`` because no LLM evidence analysis ran (ADR-0019).
    """
    if trust.confidence == "high":
        trust.confidence = EVIDENCE_CONFIDENCE_CAP
    async with get_sessionmaker()() as session:
        session.add(
            RiskReportOrm(
                investigation_id=investigation.id,
                scam_risk=trust.scam_risk,
                ghost_job_risk=trust.ghost_job_risk,
                transparency=trust.transparency,
                trust_score=trust.trust_score,
                confidence=trust.confidence,
                critical_flags=trust.critical_flags,
                findings=trust.findings,
                verification_steps=trust.verification_steps,
            )
        )
        await session.commit()
    await _set(
        investigation.id,
        "completed",
        100,
        stage=None,
        completed_at=datetime.now(UTC),
        recommendation_label=None,
        overall_score=None,
        confidence=trust.confidence,
        weights_used={"trust": trust.weights},
        analysis={**stored_analysis, "mode": "evidence", "trust_basis": "deterministic"},
        engine_versions={
            **(investigation.engine_versions or {}),
            "pipeline": PIPELINE_VERSION,
            "extraction": EXTRACTION_VERSION,
            "llm": "none",
            "research": providers.get_research_provider().name,
            "trust": TRUST_ENGINE_VERSION,
            "mode": "evidence",
        },
    )
    log_handler.info("Investigation %s completed (evidence mode)", investigation.id)
    await analytics_service.track(
        "job_scan_completed",
        user_id=investigation.user_id,
        is_test=is_test,
        properties={"pipeline": PIPELINE_VERSION, "source": extracted.source, "mode": "evidence"},
    )


def combine_engines(trust, fit, alignment, excluded: Optional[set[str]] = None) -> Recommendation:
    """Feed the three engine outputs to the recommendation service (the only place they meet)."""
    positives = [f["statement"] for f in trust.findings if f["direction"] == "reassurance"]
    concerns = [
        f["statement"]
        for f in sorted(
            trust.findings,
            key=lambda f: {"critical": 0, "high": 1, "medium": 2, "low": 3}[f["severity"]],
        )
        if f["direction"] == "risk" and f["severity"] in ("critical", "high", "medium")
    ]
    if fit.fit_score is not None:
        positives.append(
            f"You match {len(fit.matching_skills)} of {len(fit.requirements)} listed requirements."
        )
        concerns += [
            f"Required skill you said you don't have: {r['requirement']}"
            for r in fit.requirements
            if r["importance"] == "must" and r["state"] == "explicitly_lacking"
        ]
    positives += alignment.matches[:2]
    concerns += alignment.conflicts[:2]
    triggered = [d["label"] for d in alignment.dealbreakers if d["status"] == "triggered"]
    return recommend(
        trust=EngineSummary("trust", trust.trust_score, trust.confidence),
        fit=EngineSummary("fit", fit.fit_score, fit.confidence, fit.status),
        alignment=EngineSummary(
            "alignment", alignment.alignment_score, alignment.confidence, alignment.status
        ),
        critical_flags=[flag["statement"] for flag in trust.critical_flags],
        high_trust_concern=trust.has_high_concern,
        triggered_dealbreakers=triggered,
        positives=positives,
        concerns=concerns,
        excluded=excluded or set(),
    )


def _requirements(normalized: JobNormalization) -> list[dict]:
    return [
        {"text": r.text, "importance": r.importance}
        for r in normalized.requirements
        if r.text.strip()
    ]


async def _fit_signals(
    llm, normalized, job_text, candidate_snapshot, degradations
) -> Optional[FitMapping]:
    """LLM requirement mapping (skipped without a profile or requirements)."""
    requirements = _requirements(normalized)
    if not candidate_snapshot or not candidate_snapshot.get("data") or not requirements:
        return None
    context = {
        "job": {
            "title": normalized.title,
            "seniority": normalized.seniority,
            "requirements": requirements,
            "responsibilities": normalized.responsibilities,
        },
        "profile": candidate_snapshot["data"],
    }
    prompt = prompt_service.render("fit_mapping", job_text, context)
    try:
        return await llm.generate_structured(prompt.versioned_id, prompt.text, FitMapping)
    except ProviderError as exc:
        log_handler.warning("Fit mapping degraded (%s %s)", exc.provider, exc.code)
        degradations.append(f"fit_mapping:{exc.code}")
        return None


async def _alignment_signals(
    llm, normalized, job_text, evidence, preferences_snapshot, career_direction, degradations
) -> Optional[AlignmentSignals]:
    """LLM soft-dimension and dealbreaker signals (skipped when there's nothing to judge)."""
    if not preferences_snapshot or not preferences_snapshot.get("data"):
        return None
    prefs = preferences_snapshot["data"]
    intent = " ".join(filter(None, [career_direction, preferences_snapshot.get("career_goals")]))
    dimensions = dimensions_to_assess(prefs, intent)
    dealbreakers = llm_dealbreakers(prefs)
    if not dimensions and not dealbreakers:
        return None
    context = {
        "preferences": {k: v for k, v in prefs.items() if k != "salary"},
        "values_in_priority_order": prefs.get("values") or [],
        "career_direction": career_direction,
        "career_goals": preferences_snapshot.get("career_goals"),
        "job": normalized.model_dump(exclude={"research_queries", "salary"}),
        "evidence": [
            {
                k: item.get(k)
                for k in ("id", "source_type", "url", "title", "summary", "reliability")
            }
            for item in evidence
        ],
        "dimensions_to_assess": dimensions,
        "dealbreakers_to_check": dealbreakers,
    }
    prompt = prompt_service.render("alignment_signals", job_text, context)
    try:
        return await llm.generate_structured(prompt.versioned_id, prompt.text, AlignmentSignals)
    except ProviderError as exc:
        log_handler.warning("Alignment signals degraded (%s %s)", exc.provider, exc.code)
        degradations.append(f"alignment_signals:{exc.code}")
        return None


async def run(investigation_id: uuid.UUID) -> None:
    """
    Run one investigation until it completes, fails or needs manual input.

    Only investigations in ``queued`` are started, so a duplicate schedule is a
    no-op. Unexpected errors propagate to the runner (``PIPELINE_ERROR``).

    Parameters:
        investigation_id (uuid.UUID): Investigation to run.
    """
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        investigation: Optional[InvestigationOrm] = await PipelineRepository(session).get(
            investigation_id
        )
        if investigation is None or investigation.status != "queued":
            return
        user = await session.get(UserOrm, investigation.user_id)
        is_test = bool(user and user.is_test_account)
        session.expunge(investigation)

    try:
        await _set(
            investigation_id,
            "fetching",
            10,
            started_at=investigation.started_at or datetime.now(UTC),
            error_code=None,
            error_message_public=None,
        )
        if investigation.manual_job_description:
            await _set(investigation_id, "extracting", 30)
            extracted = extract_from_text(investigation.manual_job_description)
            if (investigation.extracted_job or {}).get("capture") == "page":
                extracted.source = "page"
            if not extracted.has_enough_text:
                await _needs_manual_input(investigation_id, "manual_too_short")
        else:
            extracted = await _fetch_and_extract(investigation)
        llm = await _llm_for(investigation)
        degradations: list[str] = []
        # Evidence mode (public API / MCP, ADR-0019): no WorthJob LLM calls at any stage
        evidence_mode = investigation.analysis_mode == "evidence"
        normalized = (
            _normalization_fallback(extracted)
            if evidence_mode
            else await _normalize(llm, extracted, degradations)
        )
        await _set(investigation_id, "extracting", 40, extracted_job=extracted.to_dict())

        research = None
        evidence_analysis: dict = {}
        fit_mapping: Optional[FitMapping] = None
        alignment_signals: Optional[AlignmentSignals] = None
        career_direction: Optional[str] = None
        for status, progress in LATER_STAGES:
            await _set(investigation_id, status, progress)
            if status == "researching":
                async with get_sessionmaker()() as session:
                    job = await session.get(JobOrm, investigation.job_id)
                research = await research_service.research(
                    investigation_id, normalized, job.source_url, providers.get_research_provider()
                )
                if research.coverage == "none":
                    degradations.append("research:unavailable")
            elif status == "analyzing" and not evidence_mode:
                candidate_snapshot = investigation.candidate_profile_snapshot
                career_direction = ((candidate_snapshot or {}).get("data") or {}).get(
                    "career_direction"
                )
                features = _features(investigation)
                evidence_analysis, fit_mapping, alignment_signals = await asyncio.gather(
                    _analyze_evidence(
                        llm, normalized, extracted.description_text, research.evidence, degradations
                    ),
                    _fit_signals(
                        llm,
                        normalized,
                        extracted.description_text,
                        candidate_snapshot,
                        degradations,
                    )
                    if "fit" in features
                    else _none(),
                    _alignment_signals(
                        llm,
                        normalized,
                        extracted.description_text,
                        research.evidence,
                        investigation.preferences_snapshot,
                        career_direction,
                        degradations,
                    )
                    if "alignment" in features
                    else _none(),
                )
            await _stub_stage(investigation_id, status)
        stored_analysis = {
            "normalized_job": normalized.model_dump(),
            "evidence_analysis": evidence_analysis,
            "research": {
                "coverage": research.coverage,
                "queries": len(research.queries),
                "failed_queries": research.failed_queries,
                "evidence_count": len(research.evidence),
            },
            "degradations": degradations,
        }
        await _set(
            investigation_id,
            "scoring",
            95,
            analysis=stored_analysis,
            prompt_versions={}
            if evidence_mode
            else {
                "job_normalization": f"v{prompt_service.ACTIVE_VERSIONS['job_normalization']}",
                "evidence_analysis": f"v{prompt_service.ACTIVE_VERSIONS['evidence_analysis']}",
                "fit_mapping": f"v{prompt_service.ACTIVE_VERSIONS['fit_mapping']}",
                "alignment_signals": f"v{prompt_service.ACTIVE_VERSIONS['alignment_signals']}",
                "narrative": f"v{prompt_service.ACTIVE_VERSIONS['narrative']}",
            },
        )
    except _StopPipeline:
        return

    analysis = {
        "normalized_job": normalized.model_dump(),
        "evidence_analysis": evidence_analysis,
        "research": {"coverage": research.coverage},
    }
    trust = assess_trust(
        extracted=extracted.to_dict(),
        normalized=analysis["normalized_job"],
        evidence_analysis=evidence_analysis,
        evidence=research.evidence,
        research_coverage=research.coverage,
    )
    if evidence_mode:
        await _complete_evidence_mode(investigation, trust, stored_analysis, extracted, is_test)
        return
    features = _features(investigation)
    fit = (
        assess_fit(
            job_requirements=_requirements(normalized),
            candidate_snapshot=investigation.candidate_profile_snapshot,
            mapping=fit_mapping,
        )
        if "fit" in features
        else FitAssessment(status="unavailable", explanation=LOCKED_FIT)
    )
    alignment = (
        assess_alignment(
            normalized=analysis["normalized_job"],
            extracted=extracted.to_dict(),
            preferences_snapshot=investigation.preferences_snapshot,
            career_direction=career_direction,
            signals=alignment_signals,
            evidence_ids={item["id"] for item in research.evidence},
        )
        if "alignment" in features
        else AlignmentAssessment(status="unavailable", explanation=LOCKED_ALIGNMENT)
    )
    async with get_sessionmaker()() as session:
        session.add(
            FitAssessmentOrm(
                investigation_id=investigation_id,
                status=fit.status,
                fit_score=fit.fit_score,
                confidence=fit.confidence,
                matching_skills=fit.matching_skills,
                missing_or_unverified=fit.missing_or_unverified,
                relevant_experience=fit.relevant_experience,
                experience_gaps=fit.experience_gaps,
                explanation=fit.explanation,
                requirements=fit.requirements,
            )
        )
        session.add(
            AlignmentAssessmentOrm(
                investigation_id=investigation_id,
                status=alignment.status,
                alignment_score=alignment.alignment_score,
                confidence=alignment.confidence,
                matches=alignment.matches,
                conflicts=alignment.conflicts,
                unknowns=alignment.unknowns,
                dealbreakers=alignment.dealbreakers,
                explanation=alignment.explanation,
                dimensions=alignment.dimensions,
            )
        )
        session.add(
            RiskReportOrm(
                investigation_id=investigation_id,
                scam_risk=trust.scam_risk,
                ghost_job_risk=trust.ghost_job_risk,
                transparency=trust.transparency,
                trust_score=trust.trust_score,
                confidence=trust.confidence,
                critical_flags=trust.critical_flags,
                findings=trust.findings,
                verification_steps=trust.verification_steps,
            )
        )
        await session.commit()

    recommendation = combine_engines(
        trust, fit, alignment, excluded={"fit", "alignment"} - set(features)
    )
    recommendation_record = recommendation.to_dict()
    narrative = await narrate(
        llm,
        LABEL_TEXT[recommendation.label],
        recommendation.explanation,
        {
            "positives": recommendation.key_positives[:4],
            "concerns": recommendation.key_concerns[:4],
            "unknowns": alignment.unknowns[:2]
            + [f["statement"] for f in trust.findings if f["type"] == "unknown"][:2],
        },
        extracted.description_text,
    )
    if narrative:
        recommendation_record["narrative"] = narrative

    await _set(
        investigation_id,
        "completed",
        100,
        stage=None,
        completed_at=datetime.now(UTC),
        recommendation_label=recommendation.label,
        overall_score=recommendation.overall_score,
        confidence=recommendation.confidence,
        weights_used={
            "recommendation": recommendation.weights_used,
            "trust": trust.weights,
            "gates": recommendation.gates,
        },
        analysis={**stored_analysis, "recommendation": recommendation_record},
        engine_versions={
            "plan": (investigation.engine_versions or {}).get("plan", "unknown"),
            "features": features,
            "pipeline": PIPELINE_VERSION,
            "extraction": EXTRACTION_VERSION,
            "llm": f"{llm.name}:{llm.model}",
            "research": providers.get_research_provider().name,
            "trust": TRUST_ENGINE_VERSION,
            "fit": FIT_ENGINE_VERSION,
            "alignment": ALIGNMENT_ENGINE_VERSION,
            "recommendation": RECOMMENDATION_VERSION,
        },
    )
    log_handler.info("Investigation %s completed (%s)", investigation_id, recommendation.label)
    await analytics_service.track(
        "job_scan_completed",
        user_id=investigation.user_id,
        is_test=is_test,
        properties={"pipeline": PIPELINE_VERSION, "source": extracted.source},
    )
