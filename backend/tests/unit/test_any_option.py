"""The questionnaire's exclusive "Any" option: validation and alignment semantics."""

import pytest

from src.engines.alignment_engine import dimensions_to_assess, without_any
from src.models.profile_models import Preferences, load_catalogue

pytestmark = pytest.mark.unit

ANY_FIELDS = [
    "employment_types",
    "work_modes",
    "relocation",
    "company_sizes",
    "company_stages",
    "culture",
    "management_style",
    "team_structure",
    "hierarchy",
]


def test_catalogue_offers_any_first_and_exclusive():
    fields = {f["id"]: f for s in load_catalogue()["sections"] for f in s["fields"]}
    for fid in ANY_FIELDS:
        assert fields[fid]["exclusive"] == "any", fid
        assert fields[fid]["options"][0] == {"id": "any", "label": "Any"}, fid


def test_any_cannot_be_combined():
    assert Preferences(work_modes=["any"]).work_modes == ["any"]
    with pytest.raises(ValueError, match="'any' can't be combined"):
        Preferences(company_sizes=["any", "startup"])


def test_any_means_no_preference():
    prefs = {
        "work_modes": ["any"],
        "culture": ["any"],
        "hierarchy": "any",
        "relocation": "any",
        "locations": ["Berlin"],
    }
    assert without_any(prefs) == {
        "work_modes": [],
        "culture": [],
        "hierarchy": None,
        "relocation": "yes",
        "locations": ["Berlin"],
    }
    assert dimensions_to_assess(prefs, "") == []
    assert "culture" in dimensions_to_assess({"culture": ["collaborative"]}, "")
