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
        .replace("{{job_text}}", neutralize(job_text or "")[:MAX_JOB_TEXT_CHARS])
    )
    return RenderedPrompt(prompt_id, version, body)
