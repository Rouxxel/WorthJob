# ADR-0016: Call Gemini and Tavily over REST with httpx instead of SDKs

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §4.6](../IMPLEMENTATION_PLAN.md) (dependencies), ADR-007

## Context

The plan listed `google-genai` and `tavily-python` as candidate SDKs. The pipeline needs explicit timeouts, controlled retries, quota mapping, no secrets in URLs or logs, and fully offline tests.

## Decision

Implement `GeminiProvider` (`models/{model}:generateContent`, JSON mode with an inlined `responseJsonSchema`) and `TavilyProvider` (`POST /search`) as small `httpx` clients behind the existing `LLMProvider` / `ResearchProvider` protocols. API keys travel in headers (`x-goog-api-key`, `Authorization: Bearer`). Retries and backoff are implemented and tested explicitly.

## Consequences

Two fewer dependencies (and their transitive packages); the same `httpx`/`respx` stack as retrieval; precise error mapping. API changes must be tracked manually: if Gemini rejects `responseJsonSchema`, the provider retries in plain JSON mode, and Pydantic validation stays authoritative. The real APIs still need verifying with live keys (gap G-050).

## Alternatives considered

Official SDKs (more features, but hidden retries and less control); a generic multi-provider library (too broad for the MVP).
