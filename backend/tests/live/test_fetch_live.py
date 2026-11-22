"""Live retrieval smoke tests (real network). Local only: pytest -m live. Never run in CI."""

import pytest

from src.services.retrieval.fetcher import fetch_job_page

pytestmark = pytest.mark.live


async def test_fetch_public_page():
    result = await fetch_job_page("https://example.com/")
    assert result.outcome == "ok"
    assert "Example Domain" in result.text


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/"])
async def test_private_targets_are_never_fetched(url):
    assert (await fetch_job_page(url)).outcome == "forbidden_address"
