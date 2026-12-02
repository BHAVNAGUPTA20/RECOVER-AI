"""Browser UI workflow tests. Start their own server on a free port with a fresh synthetic database.

Run:  python -m pytest -m e2e tests/e2e
Requires: pip install playwright && python -m playwright install chromium   (or set RECOVER_E2E_BROWSER to a Chrome path)
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
PW = "Recover@Demo2026"


@pytest.fixture(scope="module")
def server():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, RECOVER_INSTANCE_DIR=tempfile.mkdtemp(prefix="recover_e2e_"), RECOVER_PBKDF2_ITERATIONS="2000",
               RECOVER_BACKGROUND_JOBS="0", RECOVER_DATABASE_URL="")
    env.pop("RECOVER_DATABASE_URL")
    proc = subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--no-browser", "--port", str(port)], env=env, cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.5)
    yield base
    proc.terminate(); proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        path = os.environ.get("RECOVER_E2E_BROWSER") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        b = p.chromium.launch(executable_path=path, args=["--no-sandbox"]) if path else p.chromium.launch()
        yield b
        b.close()


def signin(browser, base, user, mobile=False):
    ctx = browser.new_context(viewport={"width": 430, "height": 900} if mobile else {"width": 1440, "height": 950})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/login")
    page.click(f'[data-user="{user}"]')  # demo account picker fills credentials
    page.click('button[type=submit]')
    page.wait_for_load_state("networkidle")
    return ctx, page, errors


def test_nurse_quick_assessment_routes_prompts(server, browser):
    ctx, page, errors = signin(browser, server, "nurse.asha")
    page.get_by_text("Command centre", exact=False).first.wait_for()
    assert page.locator(".pcard").count() >= 12
    page.locator('[data-mrn="RA-1002"]').get_by_role("button", name="Quick assessment").click()
    page.get_by_role("dialog").wait_for()
    for name, val in {"hr": "118", "sbp": "104", "dbp": "62", "spo2": "93", "rr": "24", "temp": "38.4"}.items():
        page.fill(f'input[name="{name}"]', val)
    page.locator(".pain-scale button", has_text="7").first.click()
    page.get_by_role("button", name="Save assessment").click()
    page.get_by_text("Assessment saved").first.wait_for()
    assert page.get_by_text("Heart rate rising across recorded observations").count() >= 1
    assert page.get_by_text("Why flagged").count() >= 1
    assert not errors
    ctx.close()


def test_resident_review_separates_facts_from_synthesis_and_signs(server, browser):
    ctx, page, errors = signin(browser, server, "resident.rohan")
    page.goto(server + "/resident/patients"); page.wait_for_load_state("networkidle")
    page.click('[data-mrn="RA-1002"]')
    page.get_by_role("tab", name="Review & notes").click()
    page.get_by_role("button", name="Generate").click()
    page.get_by_text("Recorded facts (documented data)").wait_for()
    assert page.get_by_text("Rule-based synthesis").count() >= 1
    page.fill("textarea >> nth=0", "Trend reviewed at bedside; plan discussed with consultant (synthetic).")
    page.get_by_role("button", name="Sign note").click()
    page.get_by_text("review task(s) closed").first.wait_for(timeout=5000)
    assert not errors
    ctx.close()


def test_nurse_cannot_reach_admin_or_other_ward(server, browser):
    ctx, page, errors = signin(browser, server, "nurse.asha")
    page.goto(server + "/admin"); page.wait_for_load_state("networkidle")
    assert page.url.endswith("/nurse")
    page.goto(server + "/consultant/census"); page.wait_for_load_state("networkidle")
    assert page.url.endswith("/nurse")
    ctx.close()


def test_patient_home_checkin_routes_to_team_without_reassurance(server, browser):
    ctx, page, errors = signin(browser, server, "patient.vikram", mobile=True)  # Case 4, preferred language Hindi
    page.get_by_text("आपकी रिकवरी यात्रा").wait_for()
    page.get_by_role("button", name="Language: English").click()
    page.get_by_role("button", name="Check-in").click()
    page.get_by_role("button", name="pain 6").click()
    page.locator(".yn", has_text="Fever").get_by_role("button", name="Yes").click()
    page.get_by_role("button", name="New discharge / pus").click()
    page.get_by_test_id("submit-checkin").click()
    page.get_by_text("Do not wait for a reply").wait_for()
    body = page.content().lower().replace("cannot tell you that you are safe", "")
    assert "108 / 112" in body and "you are safe" not in body and "nothing to worry" not in body
    assert not errors
    ctx.close()


def test_consultant_sees_post_discharge_concerns_and_governance(server, browser):
    ctx, page, errors = signin(browser, server, "consultant.meera")
    page.get_by_role("heading", name="Post-discharge concerns").wait_for()
    page.goto(server + "/integrations"); page.get_by_text("Mock mode (DEMO)").first.wait_for()
    assert page.get_by_text("Sandbox connected").count() >= 1  # stage shown as pending, not current
    page.goto(server + "/governance"); page.get_by_text("ADULT-REVIEW").first.wait_for()
    assert not errors
    ctx.close()


def test_admin_quality_and_audit_pages(server, browser):
    ctx, page, errors = signin(browser, server, "admin.kapoor")
    page.get_by_text("operational view").first.wait_for()
    page.goto(server + "/admin/audit"); page.get_by_text("Hash-chain verification: intact").wait_for()
    page.goto(server + "/admin/privacy"); page.get_by_text("Data protection operations").wait_for()
    ctx.close()
    ctx, page, errors2 = signin(browser, server, "quality.iyer")
    page.get_by_text("Postoperative recovery outcomes").wait_for()
    assert page.get_by_text("SYNTHETIC").count() >= 1
    assert not errors and not errors2
    ctx.close()
