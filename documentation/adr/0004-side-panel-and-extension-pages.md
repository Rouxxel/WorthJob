# ADR-0004: Side panel as the main UI; report and onboarding as extension pages

- **Status:** Accepted
- **Date:** 2026-11-22
- **Plan reference:** [IMPLEMENTATION_PLAN.md §2](../IMPLEMENTATION_PLAN.md#2-architecture-decisions)

## Context

PRD §5.1 describes a popup with a report preview or link. The template is an MV3 side panel, which stays open while the user browses and copies URLs.

## Decision

Use the side panel as the main UI. Show the full report, onboarding (CV and questionnaire) and settings as extension pages opened in a tab (`report.html`, `onboarding.html`, `options.html`).

## Consequences

No separate web frontend to build, host or secure in the MVP. Shareable web reports are a P1 option.

## Alternatives considered

A hosted web app for reports.
