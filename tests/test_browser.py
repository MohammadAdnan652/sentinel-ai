"""One complete journey in a real browser, against a real server process."""

import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from tests.conftest import PASSWORD, link_token

PAGES = ("/", "/evaluate", "/knowledge", "/brain", "/playground", "/compare", "/test-cases", "/risk", "/review",
         "/runs", "/audit", "/methodology", "/settings")  # fmt: skip
pytestmark = pytest.mark.browser
sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def page(settings):
    with sync_api.sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome", None):
            try:
                browser = p.chromium.launch(channel=channel)
                break
            except sync_api.Error:
                continue
        if browser is None:
            pytest.skip("no Edge, Chrome or Playwright Chromium is installed")
        yield browser.new_page()
        browser.close()


@pytest.fixture
def address(settings, request):
    """Start `python -m sentinel serve`, as a user would."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "SENTINEL_ADMIN_PASSWORD": PASSWORD}
    cli = [sys.executable, "-m", "sentinel"]
    create = ["create-admin", "--email", "admin@example.invalid", "--name", "Test Admin"]
    if getattr(request, "param", "") != "empty":
        subprocess.run([*cli, *create], env=env, check=True, capture_output=True)
    server = subprocess.Popen(
        [*cli, "serve", "--port", str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(url + "/healthz", timeout=1)  # noqa: S310
                break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail("the server did not start")
        yield url
    finally:
        server.terminate()
        server.wait(10)


def test_sign_in_evaluate_review_and_download(page, address):
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)

    page.goto(address)
    assert page.url.endswith("/login")
    page.fill("[name=email]", "admin@example.invalid")
    page.fill("[name=password]", PASSWORD)
    page.click("main button")
    page.wait_for_url(address + "/")
    assert "No evaluations yet" in page.inner_text("main")

    page.click("nav >> text=Evaluation Lab")
    page.fill("[name=question]", "How long is the warranty?")
    page.fill("[name=response]", "Every lamp has a five-year warranty.")
    page.fill("[name=context]", "Every lamp has a two-year warranty.")
    page.click("button:has-text('Evaluate response')")
    page.wait_for_url("**/runs/*")
    # The page must follow the background run by itself, without a manual reload.
    page.wait_for_selector("text=Download PDF report", timeout=60_000)
    assert "0 of 1" in page.inner_text("main")
    run_url = page.url

    with page.expect_download() as download:
        page.click("text=Download PDF report")
    assert open(download.value.path(), "rb").read(5) == b"%PDF-"

    page.click("table a")
    body = page.inner_text("main")
    assert "Contradicted claim" in body and "Every lamp has a two-year warranty." in body
    page.click("button:text-is('Confirm finding')")
    assert "Confirmed by Test Admin" in page.inner_text("main")
    page.fill("[name=comment]", "Wrong number of years")
    page.click("button:has-text('Reject')")
    page.click("#confirm-yes")
    page.wait_for_selector("text=Your review was saved.")
    assert "Wrong number of years" in page.inner_text("main")

    page.goto(run_url)
    assert "Rejected" in page.inner_text("main")
    for name in ("Dashboard", "Knowledge Base", "Playground", "Model Comparison", "Test Cases",
                 "Risk Analysis", "Human Review", "Runs & Reports", "Audit Log", "Methodology",
                 "Settings"):  # fmt: skip
        page.click(f"nav >> text={name}")
        assert page.locator("h1").count() == 1, name
    page.click("[aria-label='Sign out']")
    assert page.url.endswith("/login")
    assert problems == []


def test_phone_layout_has_no_sideways_scroll(page, address):
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(address)
    page.fill("[name=email]", "admin@example.invalid")
    page.fill("[name=password]", PASSWORD)
    page.click("main button")
    page.wait_for_url(address + "/")
    assert not page.is_visible("nav >> text=Settings")
    page.click("[aria-label='Menu']")
    page.click("nav >> text=Settings")
    for path in PAGES:
        page.goto(address + path)
        extra = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert extra <= 0, path


def test_forgotten_password(page, mailbox, address):
    page.goto(address + "/login")
    field, link = (page.locator(s).bounding_box() for s in ("[name=password]", ".forgot a"))
    assert link["y"] > field["y"] + field["height"]
    assert abs(link["x"] + link["width"] - field["x"] - field["width"]) < 2  # right aligned
    page.click("text=Forgot password?")
    page.fill("[name=email]", "admin@example.invalid")
    page.click("main button")
    page.wait_for_selector("text=Check your email")
    for _ in range(50):
        if mailbox.messages:
            break
        time.sleep(0.1)
    page.goto(f"{address}/reset-password?token={link_token(mailbox.messages[0])}")
    page.fill("[name=password]", "seven green kettles")
    page.fill("[name=repeat]", "seven green kettle!")
    page.click("main button")
    page.wait_for_selector("text=The two passwords do not match.")
    page.fill("[name=password]", "seven green kettles")
    page.fill("[name=repeat]", "seven green kettles")
    page.click("main button")
    page.wait_for_selector("text=Your password was changed.")
    page.fill("[name=email]", "admin@example.invalid")
    page.fill("[name=password]", "seven green kettles")
    page.click("main button")
    page.wait_for_url(address + "/")


@pytest.mark.parametrize("address", ["empty"], indirect=True)
def test_a_new_person_gets_started_without_the_terminal(page, address):
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto(address)
    page.click("text=Create the first account")
    page.fill("[name=name]", "New Person")
    page.fill("[name=email]", "new@example.invalid")
    page.fill("[name=password]", "too short")
    assert page.inner_text("#length") == "9 of 12 characters"
    page.fill("[name=repeat]", PASSWORD)
    page.click("button:has-text('Create account')")
    assert page.url.endswith("/signup")  # the browser points at the short password
    page.fill("[name=password]", PASSWORD)
    assert page.inner_text("#length") == "Long enough"
    page.check("text=Show password")
    assert page.get_attribute("[name=password]", "type") == "text"
    page.click("button:has-text('Create account')")
    page.wait_for_url(address + "/")
    assert "Welcome, New Person" in page.inner_text("body")

    page.click("button:has-text('Add sample data')")
    page.wait_for_url("**/runs/*")
    page.wait_for_selector("text=Download PDF report", timeout=120_000)
    page.goto(address)
    assert "Synthetic sample data" in page.inner_text("main")
    assert problems == []
