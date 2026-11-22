"""
#############################################################################
### Findings validation file
###
### @file findings.py
### @author WorthJob team
### @date 2026
#############################################################################

Code-level rules for model findings (plan §4.3, ADR-009), applied after every
LLM call so they hold even if a prompt is ignored:

* Evidence ids that don't exist are dropped.
* ``verified_fact`` without at least one valid evidence id is downgraded to
  ``ai_interpretation``.
* ``critical`` severity requires evidence and confidence ≥ medium; otherwise
  it's lowered to ``high`` (only evidence-backed critical findings may later
  trigger the safety gate, PRD §10.2).
* Each finding gets a stable id (``f_<category>_<n>``).
"""

# Native imports
from collections import Counter
from typing import Any
from collections.abc import Iterable

# Other files imports
from src.models.llm.analysis_schemas import LlmFinding


def validate_findings(
    findings: Iterable[LlmFinding], evidence_ids: set[str]
) -> list[dict[str, Any]]:
    """
    Apply the evidence rules and return JSON-ready finding dicts.

    Parameters:
        findings (Iterable[LlmFinding]): Model output.
        evidence_ids (set[str]): Ids of evidence stored for the investigation.

    Returns:
        list[dict]: Validated findings (report ``Finding`` shape plus ``category``).
    """
    counters: Counter[str] = Counter()
    validated = []
    for finding in findings:
        data = finding.model_dump()
        data["evidence_ids"] = [
            eid for eid in dict.fromkeys(data["evidence_ids"]) if eid in evidence_ids
        ]
        notes = []
        if data["type"] == "verified_fact" and not data["evidence_ids"]:
            data["type"] = "ai_interpretation"
            notes.append("downgraded_unsupported_fact")
        if data["severity"] == "critical" and (
            not data["evidence_ids"] or data["confidence"] == "low"
        ):
            data["severity"] = "high"
            notes.append("critical_requires_evidence")
        counters[data["category"]] += 1
        data["id"] = f"f_{data['category']}_{counters[data['category']]}"
        data["validation_notes"] = notes
        validated.append(data)
    return validated
