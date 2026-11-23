"""Plans: Free (5/day, Trust only), Plus (25/day, all engines, EUR 1.99), Pro (unlimited, EUR 3.99)."""

import pytest

from src.core_specs.configuration.config_loader import config_loader
from src.services.investigation_runner import get_runner
from tests.integration.conftest import run_sql

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


async def signed_in(api, email="plans@company.co.uk"):
    token = (await api.post("/auth/register", json={"email": email, "password": PASSWORD})).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {token}"}


async def analyze(api, headers, n):
    return await api.post(
        "/jobs/analyze", json={"url": f"https://jobs.example.com/plan/{n}"}, headers=headers
    )


def test_tier_configuration():
    plans = config_loader["plans"]
    assert (
        plans["free"]["daily_analyses"],
        plans["free"]["price_eur_month"],
        plans["free"]["upgrade_to"],
    ) == (5, None, "plus")
    assert (
        plans["plus"]["daily_analyses"],
        plans["plus"]["price_eur_month"],
        plans["plus"]["upgrade_to"],
    ) == (25, 1.99, "pro")
    assert (
        plans["pro"]["daily_analyses"],
        plans["pro"]["price_eur_month"],
        plans["pro"]["upgrade_to"],
    ) == (None, 3.99, "mcp")
    assert plans["plus"]["features"] == plans["pro"]["features"] == ["trust", "fit", "alignment"]
    # MCP: everything in Pro plus MCP access, the highest tier; Pro has no MCP
    mcp = plans["mcp"]
    assert (mcp["daily_analyses"], mcp["price_eur_month"], mcp["upgrade_to"]) == (None, 14.99, None)
    assert mcp["features"] == ["trust", "fit", "alignment", "mcp"]
    assert set(mcp["mcp"]) == {"daily_units", "monthly_units", "max_concurrent", "max_api_keys"}


async def test_free_plan_is_trust_only(api, fake_fetch, monkeypatch):
    monkeypatch.setitem(config_loader["plans"]["free"], "features", ["trust"])
    headers = await signed_in(api)
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (
        me["id"],
        me["features"],
        me["upgrade_label"],
        me["upgrade_price_eur_month"],
        me["upgrade_daily_limit"],
    ) == ("free", ["trust"], "Plus", 1.99, 25)
    created = await analyze(api, headers, 1)
    await get_runner().wait_idle()
    report = (
        await api.get(f"/reports/{created.json()['investigation_id']}", headers=headers)
    ).json()
    assert report["trust"]["availability"] == "available"
    assert report["fit"]["availability"] == report["alignment"]["availability"] == "locked"
    assert "Plus and Pro" in report["fit"]["explanation"]
    assert "Based on Trust only (Free plan)" in report["recommendation"]["explanation"]
    assert report["engine_versions"]["plan"] == "free" and report["engine_versions"][
        "features"
    ] == ["trust"]
    # confidence isn't penalised for engines the plan doesn't include
    assert "Not included: Candidate Fit" not in report["recommendation"]["explanation"]


async def test_daily_limits_per_tier(api, fake_fetch, monkeypatch, clean_db):
    monkeypatch.setitem(config_loader["plans"]["free"], "daily_analyses", 1)
    monkeypatch.setitem(config_loader["plans"]["plus"], "daily_analyses", 2)
    headers = await signed_in(api)
    assert (await analyze(api, headers, 1)).status_code == 202
    blocked = (await analyze(api, headers, 2)).json()
    assert blocked["error_code"] == "ANALYZE_QUOTA_EXCEEDED"
    assert (
        "1 analyses on the Free plan" in blocked["message"]
        and "2 analyses a day with WorthJob Plus (€1.99/month)" in blocked["message"]
    )

    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'plus'")
    assert (await analyze(api, headers, 3)).status_code == 202
    blocked = (await analyze(api, headers, 4)).json()
    assert (
        "Plus plan" in blocked["message"]
        and "Unlimited analyses with WorthJob Pro (€3.99/month)" in blocked["message"]
    )
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["id"], me["daily_limit"], me["remaining_today"], me["upgrade_label"]) == (
        "plus",
        2,
        0,
        "Pro",
    )

    run_sql(clean_db, "UPDATE worthjob.users SET plan = 'pro'")
    for n in range(5, 8):
        assert (await analyze(api, headers, n)).status_code in {202, 429}
    await get_runner().wait_idle()
    me = (await api.get("/users/me", headers=headers)).json()["plan"]
    assert (me["id"], me["daily_limit"], me["remaining_today"], me["upgrade_available"]) == (
        "pro",
        None,
        None,
        True,
    )
    # Pro is unlimited but has no MCP access; its upgrade is the MCP plan
    assert (me["upgrade_label"], me["upgrade_price_eur_month"], me["mcp_access"]) == (
        "MCP",
        14.99,
        False,
    )


async def test_admins_always_get_the_highest_tier(
    api, fake_fetch, monkeypatch, clean_db, settings_env
):
    settings_env(ADMIN_EMAILS="owner@company.co.uk")
    monkeypatch.setitem(config_loader["plans"]["free"], "features", ["trust"])
    headers = await signed_in(api, email="owner@company.co.uk")
    me = (await api.get("/users/me", headers=headers)).json()
    assert me["is_admin"] is True
    assert (
        me["plan"]["id"],
        me["plan"]["daily_limit"],
        me["plan"]["features"],
        me["plan"]["upgrade_available"],
    ) == ("mcp", None, ["trust", "fit", "alignment", "mcp"], False)
    assert me["plan"]["mcp_access"] is True
    # stored plan is untouched (still free); the admin tier is computed from ADMIN_EMAILS
    assert run_sql(
        clean_db, "SELECT plan FROM worthjob.users WHERE email = 'owner@company.co.uk'"
    ) == [("free",)]
    created = await analyze(api, headers, 99)
    await get_runner().wait_idle()
    report = (
        await api.get(f"/reports/{created.json()['investigation_id']}", headers=headers)
    ).json()
    assert report["engine_versions"]["plan"] == "mcp"
    assert report["fit"]["availability"] != "locked"
