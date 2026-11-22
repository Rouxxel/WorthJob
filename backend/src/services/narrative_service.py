"""
#############################################################################
### Narrative service file
###
### @file narrative_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Optional Gemini "narrative pass" (PRD §7.3, plan Phase 8): rewrites the
baseline explanation into a short, context-aware paragraph.

It's constrained to the structured findings and **validated in code**:

* every sentence must cite at least one known item id;
* every number in a sentence must already appear in the cited items or the
  recommendation (no new figures);
* at most ``MAX_SENTENCES`` sentences.

If anything fails, the deterministic baseline explanation is kept. Disabled by
default (``scoring.narrative_enabled``).
"""

# Native imports
import re
from typing import Any, Optional

# Third-party imports
from pydantic import Field

# Other files imports
from src.models.llm.clamped import ClampedModel

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.services import prompt_service
from src.services.providers.errors import ProviderError
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
MAX_SENTENCES = 6
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


class NarrativeSentence(ClampedModel):
    """One sentence and the items it's based on."""

    text: str = Field(..., max_length=400)
    item_ids: list[str] = Field(default_factory=list, max_length=6)


class Narrative(ClampedModel):
    """Output of prompt ``narrative``."""

    sentences: list[NarrativeSentence] = Field(default_factory=list, max_length=10)


def build_items(sections: dict[str, list[str]]) -> list[dict[str, str]]:
    """Number the statements the narrative may use (``i1``, ``i2``, …)."""
    items = []
    for kind, texts in sections.items():
        for text in texts:
            items.append({"id": f"i{len(items) + 1}", "kind": kind, "text": text})
    return items


def validate_narrative(
    narrative: Narrative, items: list[dict[str, str]], extra_text: str = ""
) -> Optional[str]:
    """
    Return the validated paragraph, or None when any rule is broken.

    Parameters:
        narrative (Narrative): Model output.
        items (list[dict]): Allowed items with ids and texts.
        extra_text (str): Other allowed source text (for example the baseline explanation).
    """
    by_id = {item["id"]: item["text"] for item in items}
    sentences = narrative.sentences
    if not sentences or len(sentences) > MAX_SENTENCES:
        return None
    for sentence in sentences:
        if not sentence.item_ids or any(item_id not in by_id for item_id in sentence.item_ids):
            return None
        source = " ".join(by_id[i] for i in sentence.item_ids) + " " + extra_text
        allowed = {n.replace(",", ".") for n in _NUMBER.findall(source)}
        if any(n.replace(",", ".") not in allowed for n in _NUMBER.findall(sentence.text)):
            return None
    return " ".join(s.text.strip() for s in sentences)


async def narrate(
    llm, label_text: str, baseline: str, sections: dict[str, list[str]], job_text: str
) -> Optional[str]:
    """
    Run the narrative pass if enabled; return the validated paragraph or None.

    Never raises: provider errors and invalid output fall back to the baseline.
    """
    if not config_loader["scoring"].get("narrative_enabled"):
        return None
    items = build_items(sections)
    if not items:
        return None
    prompt = prompt_service.render(
        "narrative",
        job_text,
        {"label": label_text, "baseline_explanation": baseline, "items": items},
    )
    try:
        output = await llm.generate_structured(prompt.versioned_id, prompt.text, Narrative)
    except ProviderError as exc:
        log_handler.warning("Narrative pass skipped (%s %s)", exc.provider, exc.code)
        return None
    paragraph = validate_narrative(output, items, baseline)
    if paragraph is None:
        log_handler.warning("Narrative rejected by validation; using the baseline explanation")
    return paragraph


def fake_narrative(context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic narrative for the fake LLM: restates up to three items."""
    items = context.get("items") or []
    return {"sentences": [{"text": item["text"], "item_ids": [item["id"]]} for item in items[:3]]}
