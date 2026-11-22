"""
#############################################################################
### Clamped LLM output base model file
###
### @file clamped.py
### @author WorthJob team
### @date 2026
#############################################################################

Base model for LLM outputs: text and lists longer than a field's ``max_length``
are **trimmed** instead of failing validation.

Gemini doesn't receive length constraints (its structured-output engine rejects
schemas with many of them, gap G-050), so a real CV can produce a 700-character
summary where 600 are allowed. Rejecting the whole profile for that loses
everything; trimming keeps the data within the stored limits. Everything else
stays strict: unknown keys (``extra="forbid"``), types, enums, numeric ranges and
protected-characteristic checks still fail validation.
"""

# Native imports
from typing import Any

# Third-party imports
from annotated_types import MaxLen
from pydantic import BaseModel, model_validator


class ClampedModel(BaseModel):
    """Trims over-long strings and lists to each field's ``max_length`` before validation."""

    @model_validator(mode="before")
    @classmethod
    def _clamp_lengths(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        clamped = dict(data)
        for name, field in cls.model_fields.items():
            key = field.alias or name
            value = clamped.get(key)
            limit = next((m.max_length for m in field.metadata if isinstance(m, MaxLen)), None)
            if limit is not None and isinstance(value, (str, list)) and len(value) > limit:
                clamped[key] = value[:limit]
        return clamped
