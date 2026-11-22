"""
#############################################################################
### Prompt service file
###
### @file prompt_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Loads versioned prompt files (``src/prompts/<id>.v<version>.md``) and renders
them with **fenced untrusted content** (ADR-011, prompt-injection defence):

* Job text and research snippets are placed inside dedicated tags. Any
  occurrence of the fence tag names inside the content is neutralized, so a
  job page cannot close the fence and smuggle instructions outside it.
* Structured context is serialized as JSON (no string concatenation of
  untrusted values into instructions).
* Content is length-capped before it reaches the provider.

Job prompts contain only job, company and evidence data. The CV prompt
(``cv_extraction``) receives CV text that has already been **redacted** of
contact details (``utils.redaction``); preferences are never sent.
"""

# Native imports
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

"""VARIABLES-----------------------------------------------------------"""
PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
ACTIVE_VERSIONS = {
    "job_normalization": 1,
    "evidence_analysis": 1,
    "cv_extraction": 1,
    "fit_mapping": 1,
    "alignment_signals": 1,
    "narrative": 1,
}
MAX_JOB_TEXT_CHARS = 20_000
# Ad-text budget per prompt (token optimization). Normalization reads the whole ad once and
# extracts the structured fields; later prompts get the structured data in context_json and
# only as much raw text as they need. Fit and narrative work from structured data only.
JOB_TEXT_BUDGET = {
    "job_normalization": 12_000,
    "evidence_analysis": 6_000,
    "alignment_signals": 5_000,
    "fit_mapping": 0,
    "narrative": 0,
    "cv_extraction": MAX_JOB_TEXT_CHARS,
}
MAX_CONTEXT_CHARS = 30_000
_FENCES = re.compile(
    r"</?\s*(untrusted_job_advertisement|untrusted_cv_text|context_json)\b[^>]*>", re.IGNORECASE
)
_HEADER = re.compile(r"\A<!--.*?-->\s*", re.DOTALL)


@dataclass(frozen=True)
class RenderedPrompt:
    """A prompt ready to send, with its versioned id."""

    prompt_id: str
    version: int
    text: str

    @property
    def versioned_id(self) -> str:
        """For example ``job_normalization.v1``."""
        return f"{self.prompt_id}.v{self.version}"


@lru_cache(maxsize=16)
def _load(prompt_id: str, version: int) -> str:
    path = PROMPTS_DIR / f"{prompt_id}.v{version}.md"
    return _HEADER.sub("", path.read_text(encoding="utf-8"))


def neutralize(text: str) -> str:
    """Remove fence-tag look-alikes from untrusted content."""
    return _FENCES.sub("[removed tag]", text)


def _budget(prompt_id: str, text: str) -> str:
    """Cut the untrusted text to the prompt's budget, at a paragraph or line break when possible."""
    limit = JOB_TEXT_BUDGET.get(prompt_id, MAX_JOB_TEXT_CHARS)
    if limit <= 0:
        return "(not included: use the structured job data in context_json)"
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for separator in ("\n\n", "\n", ". "):
        position = cut.rfind(separator)
        if position > limit * 0.8:
            return cut[: position + (1 if separator == ". " else 0)].rstrip()
    return cut


def render(prompt_id: str, job_text: str, context: dict[str, Any]) -> RenderedPrompt:
    """
    Render the active version of a prompt.

    Parameters:
        prompt_id (str): ``job_normalization`` or ``evidence_analysis``.
        job_text (str): Untrusted advertisement text.
        context (dict): JSON-serializable structured context.

    Returns:
        RenderedPrompt: Text plus id and version.
    """
    version = ACTIVE_VERSIONS[prompt_id]
    context_json = neutralize(json.dumps(context, ensure_ascii=False, default=str))[
        :MAX_CONTEXT_CHARS
    ]
    body = (
        _load(prompt_id, version)
        .replace("{{context_json}}", context_json)
        .replace("{{job_text}}", _budget(prompt_id, neutralize(job_text or "")))
    )
    return RenderedPrompt(prompt_id, version, body)
