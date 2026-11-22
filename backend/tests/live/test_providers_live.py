"""
Live provider tests (real Gemini and Tavily, gap G-050). Local only: ``pytest -m live``.

They use the keys in ``backend/.env`` and skip when the provider isn't configured.
Never run in CI. Each test makes 1–2 small paid calls.
"""

import pytest

from src.core_specs.configuration.settings import get_settings
from src.models.llm.analysis_schemas import JobNormalization
from src.models.llm.candidate_schemas import CandidateProfile
from src.services import prompt_service
from src.services.providers import factory
from src.utils.redaction import redact_contact_details, strip_leading_name
from tests.pdf_factory import CV_LINES

pytestmark = pytest.mark.live

AD = (
    "Data Engineer (m/f/d) at Acme Analytics GmbH, Berlin (hybrid, 2 days remote). Full-time, permanent. "
    "Salary EUR 60,000-70,000 per year. You will build batch and streaming pipelines in Python and SQL, "
    "operate Airflow on AWS and mentor junior engineers. Required: 3+ years Python, SQL, Airflow. "
    "Nice to have: Kubernetes, Terraform. Apply via careers.acme-analytics.example."
)


def _require(provider: str):
    settings = get_settings()
    configured = {
        "gemini": settings.llm_provider == "gemini",
        "tavily": settings.research_provider == "tavily",
    }
    if not configured[provider]:
        pytest.skip(f"{provider} not configured in .env")


async def test_gemini_structured_job_normalization():
    _require("gemini")
    llm = factory.get_llm_provider()
    prompt = prompt_service.render(
        "job_normalization", AD, {"extracted": {"title": "Data Engineer"}}
    )
    result = await llm.generate_structured(prompt.versioned_id, prompt.text, JobNormalization)
    assert result.title and "engineer" in result.title.lower()
    assert result.work_mode in {"hybrid", "unknown"}
    assert any("python" in r.text.lower() for r in result.requirements)
    if result.salary and result.salary.currency:
        assert result.salary.currency.upper() == "EUR"


async def test_gemini_cv_extraction_has_no_protected_fields():
    _require("gemini")
    llm = factory.get_llm_provider()
    text = strip_leading_name(redact_contact_details("\n".join(CV_LINES)))
    prompt = prompt_service.render("cv_extraction", text, {"task": "candidate_profile"})
    profile = await llm.generate_structured(prompt.versioned_id, prompt.text, CandidateProfile)
    names = {s.name.lower() for s in profile.skills}
    assert {"python", "sql"} <= names
    dumped = profile.model_dump_json().lower()
    assert "alex" not in dumped and "@" not in dumped


async def test_tavily_search_returns_results():
    _require("tavily")
    research = factory.get_research_provider()
    results = await research.search("Python Software Foundation official website", max_results=3)
    assert results
    assert all(r.url.startswith("https://") for r in results)
    assert any("python.org" in r.url for r in results)


async def test_tavily_extract_reads_a_board_that_blocks_direct_fetching():
    """Live finding (G-120): StepStone times out for direct fetching, Tavily Extract reads it."""
    _require("tavily")
    text = await factory.get_research_provider().extract(
        "https://www.stepstone.de/stellenangebote--Software-Developer-Zeuthen-Deutsches-Elektronen-Synchrotron-DESY--14756712-inline.html"
    )
    if text is None:
        pytest.skip("advertisement no longer available")
    assert "DESY" in text and "](" not in text


LONG_CV = "\n".join(
    [
        "Curriculum Vitae",
        "Senior Software Engineer with 9 years of experience building distributed backend systems, data platforms and "
        "developer tooling for e-commerce and logistics companies across Germany and Spain.",
        "EXPERIENCE",
        *[
            f"{title} at {company}, {start} - {end}. "
            + "Designed and operated event-driven microservices in Java, Kotlin and Python on Kubernetes and AWS; "
            "led migrations from monoliths, introduced observability with Prometheus and Grafana, mentored engineers, "
            "ran incident reviews, improved CI/CD pipelines with GitHub Actions and Terraform, and worked closely with "
            "product managers on roadmap planning, architecture decisions, hiring and on-call rotations. "
            * 3
            for title, company, start, end in [
                ("Senior Software Engineer", "Acme Logistics GmbH", "03/2021", "present"),
                ("Software Engineer", "ShopCo S.L.", "01/2018", "02/2021"),
                ("Junior Developer", "Example Data AG", "09/2015", "12/2017"),
            ]
        ],
        "EDUCATION",
        "MSc Computer Science, Technical University (2013 - 2015, thesis on stream processing); "
        "BSc Computer Science, University of Somewhere (2010 - 2013).",
        "SKILLS",
        ", ".join(
            "Java Kotlin Python Go TypeScript SQL PostgreSQL Kafka Spark Airflow Kubernetes Docker Terraform AWS GCP "
            "Prometheus Grafana gRPC REST GraphQL Redis Elasticsearch React Linux Bash Git Scrum Kanban DDD TDD".split()
        ),
        "CERTIFICATIONS: AWS Certified Solutions Architect - Associate (2022); Certified Kubernetes Application Developer (2021).",
        "LANGUAGES: German (native), English (C1), Spanish (B2).",
        "PROJECTS: Open-source contributor to a Kafka connector; built a personal finance tracker in Go and React.",
    ]
)


async def test_gemini_cv_extraction_handles_a_long_real_world_cv():
    """Live finding: a real two-page CV failed validation twice (fields over the length limits)."""
    _require("gemini")
    llm = factory.get_llm_provider()
    prompt = prompt_service.render(
        "cv_extraction", redact_contact_details(LONG_CV), {"task": "candidate_profile"}
    )
    profile = await llm.generate_structured(prompt.versioned_id, prompt.text, CandidateProfile)
    names = {s.name.lower() for s in profile.skills}
    assert {"java", "python", "kubernetes"} <= names
    assert len(profile.experience) >= 3
    assert profile.years_of_experience is None or profile.years_of_experience >= 5
