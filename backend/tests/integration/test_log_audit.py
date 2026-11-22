"""Log audit (plan Phase 10): a full flow must never log emails, CV text, tokens or passwords."""

import logging

import pytest

from src.services.investigation_runner import get_runner
from src.utils.custom_logger import log_handler
from tests.pdf_factory import CV_LINES, make_cv_pdf, make_pdf

pytestmark = pytest.mark.integration

PASSWORD = "Str0ng!Passw0rd"


class Collector(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


@pytest.mark.parametrize(
    "garbage",
    [
        b"%PDF-1.4\n" + bytes(range(256)) * 40,
        b"%PDF-" + b"\x00" * 5000,
        b"%PDF-1.7\n1 0 obj << /Type /Catalog >>",
    ],
)
async def test_full_flow_logs_no_personal_data_and_survives_fuzzed_pdfs(
    api, fake_fetch, settings_env, tmp_path, garbage
):
    settings_env(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=str(tmp_path))
    collector = Collector()
    previous_level = log_handler.level
    log_handler.setLevel(logging.DEBUG)  # audit everything, including debug and info lines
    log_handler.addHandler(collector)
    try:
        email = "audit.person@company.co.uk"
        response = await api.post("/auth/register", json={"email": email, "password": PASSWORD})
        token = response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        await api.post("/auth/login", json={"email": email, "password": "Wr0ng!Password"})
        await api.post(
            "/profile/cv",
            files={"file": ("cv.pdf", make_cv_pdf(), "application/pdf")},
            headers=headers,
        )
        fuzz = await api.post(
            "/profile/cv", files={"file": ("cv.pdf", garbage, "application/pdf")}, headers=headers
        )
        assert fuzz.status_code in {400, 202}
        await api.post(
            "/profile/cv",
            files={"file": ("cv.pdf", make_pdf([[]]), "application/pdf")},
            headers=headers,
        )
        await api.post(
            "/jobs/analyze", json={"url": "https://jobs.example.com/audit/1"}, headers=headers
        )
        await get_runner().wait_idle()
    finally:
        log_handler.removeHandler(collector)
        log_handler.setLevel(previous_level)
    text = "\n".join(collector.lines)
    assert collector.lines  # the flow does log
    for secret in (
        email,
        PASSWORD,
        "Wr0ng!Password",
        token,
        "alex.example@mail.example",
        "2345 6789",
        *CV_LINES[3:],
    ):
        assert secret not in text, secret
