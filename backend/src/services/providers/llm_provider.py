"""
#############################################################################
### LLM provider protocol file
###
### @file llm_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Provider-neutral interface for structured LLM calls (ADR-007).

``generate_structured`` renders a versioned prompt, asks the model for JSON
matching a Pydantic schema, validates it, and returns the model instance.
Implementations: ``GeminiProvider`` (REST) and ``FakeLLMProvider`` (tests,
offline use). Select with ``LLM_PROVIDER``.
"""

# Native imports
from typing import Any, Protocol, TypeVar

# Third-party imports
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    """Structured-output LLM interface."""

    name: str
    model: str

    async def generate_structured(self, prompt_id: str, prompt: str, schema: type[T]) -> T:
        """
        Run ``prompt`` and return a validated ``schema`` instance.

        Parameters:
            prompt_id (str): Versioned prompt id (for fakes, logs and ``prompt_versions``).
            prompt (str): Fully rendered prompt (untrusted content already fenced).
            schema (type[BaseModel]): Expected output schema.

        Raises:
            ProviderError: On timeouts, quota, auth or unavailability.
            LLMOutputError: When the output isn't valid for the schema after one repair.
        """


# Metadata, plus size/pattern constraints that make Gemini reject schemas as having
# "too many states". Pydantic still enforces every constraint on the response.
_DROPPED_SCHEMA_KEYS = frozenset(
    {"title", "default", "examples", "maxLength", "minLength", "maxItems", "minItems", "pattern"}
)


def inline_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """
    Produce a self-contained JSON Schema (no ``$ref``/``$defs``, no titles or
    defaults) suitable for provider structured-output features.

    Parameters:
        schema (type[BaseModel]): Pydantic model.

    Returns:
        dict: Inlined JSON Schema.
    """
    raw = schema.model_json_schema()
    definitions = raw.pop("$defs", {})

    def resolve(node: Any, is_properties: bool = False) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].rsplit("/", 1)[-1]
                return resolve(dict(definitions[name]))
            if is_properties:
                # Keys of a "properties" map are field names (a field may be called "title")
                return {key: resolve(value) for key, value in node.items()}
            return {
                key: resolve(value, is_properties=key == "properties")
                for key, value in node.items()
                if key not in _DROPPED_SCHEMA_KEYS
            }
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(raw)
