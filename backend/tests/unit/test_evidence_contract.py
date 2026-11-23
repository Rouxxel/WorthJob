"""The public EvidenceReportV1 contract must only change additively (ADR-0022)."""

import json
from pathlib import Path

import pytest

from src.models.public_models import EvidenceReportV1
from src.services.evidence_report_service import quality_band, risk_band

pytestmark = pytest.mark.unit

SNAPSHOT = Path(__file__).resolve().parents[1] / "contract" / "investigation_v1.schema.json"


def _fields(schema):
    """{definition name: properties} for the root model and every $defs entry."""
    out = {"EvidenceReportV1": schema.get("properties", {})}
    for name, definition in schema.get("$defs", {}).items():
        out[name] = definition.get("properties", {})
    return out


def test_contract_changes_are_additive_only():
    current = _fields(EvidenceReportV1.model_json_schema())
    snapshot = _fields(json.loads(SNAPSHOT.read_text(encoding="utf-8")))
    for definition, properties in snapshot.items():
        assert definition in current, f"definition removed: {definition}"
        for name in properties:
            assert name in current[definition], f"field removed or renamed: {definition}.{name}"


def test_snapshot_is_current():
    """After an additive change, regenerate the snapshot (see MCP_IMPLEMENTATION_PLAN.md, M2)."""
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == EvidenceReportV1.model_json_schema()


@pytest.mark.parametrize(
    ("score", "risk", "quality"),
    [
        (0, "low", "limited"),
        (34, "low", "limited"),
        (35, "moderate", "moderate"),
        (64, "moderate", "moderate"),
        (65, "high", "good"),
        (100, "high", "good"),
    ],
)
def test_bands_match_the_extension(score, risk, quality):
    assert (risk_band(score), quality_band(score)) == (risk, quality)
