"""Browser walkthrough of the check count in the pool head after a status change (#202): a status
change in a pool row updates „Verfügbarkeit prüfen (N)“ at once, without a reload, to the count
`GET /pool` then serves; a change that leaves the check's coverage alone, a posting without a link
a check can read and a failed save keep it; a change on the posting page shows on the return to
the pool. Real app (`create_app` served by uvicorn) over a copy of the demo persona (150 postings,
all open, 104 with a link a check can read), the built frontend in Chromium. The tests share one
server and run in order, each building on the one before; run them as a set: `pytest -m e2e`
after `npm --prefix frontend run build`."""

import re
import shutil
import threading
import time

import httpx
import pytest
import uvicorn
from conftest import ScriptedModel, ToolScriptModel
from playwright.sync_api import Page, expect, sync_playwright
from test_triage_graph import Harness

from jobadvaisor.api.app import create_app
from jobadvaisor.availability import check_batch
from jobadvaisor.data.demo_persona import FIXTURE_DIRECTORY
from jobadvaisor.data.loader import load
from jobadvaisor.intake.postings import Intake
from jobadvaisor.settings import REPOSITORY_ROOT
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

pytestmark = pytest.mark.e2e

FRONTEND = REPOSITORY_ROOT / "frontend/dist"
LINKED = "demo-002"  # open, with a link a check can read
UNLINKED = "demo-033"  # open, no link: no check covers it
ON_PAGE = "demo-003"  # open, with a link; its status changes on the posting page
COVERED = 104


@pytest.fixture(scope="module")
def data_root(tmp_path_factory):
    """A copy of the demo persona."""
    root = tmp_path_factory.mktemp("e2e-status-count") / "data"
    shutil.copytree(FIXTURE_DIRECTORY, root)
    return root


@pytest.fixture(scope="module")
def app_url(data_root, tmp_path_factory):
    """Base URL of the real app on a free localhost port over `data_root`; fails with a build hint
    when `frontend/dist` is missing and stops the server afterwards."""
    if not (FRONTEND / "index.html").is_file():
        pytest.fail("frontend/dist is missing: run `npm --prefix frontend run build` first")
    harness = Harness(tmp_path_factory.mktemp("e2e-status-count-state"), data_root)
    app = create_app(
        Runs(harness.graph, harness.context),
        Intake(data_root, ScriptedModel(lambda schema, prompt: {}), ContentGuard(None, {}),
               loop_model=ToolScriptModel(plan=[])),
        agent=lambda messages: pytest.fail("the walkthrough never chats"), frontend=FRONTEND)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "the app did not start"
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(scope="module")
def page(app_url):
    """One Chromium page for the whole walkthrough, desktop width; default timeout 10 s. The pool
    is opened once, so every step runs without a page reload."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(10_000)
        page.goto(f"{app_url}/#/pool")
        yield page
        browser.close()


def pool_row(page: Page, posting_id: str):
    """The pool row of the posting `posting_id`, found by its link (demo titles repeat)."""
    return page.get_by_role("list", name="Anzeigen").get_by_role("listitem").filter(
        has=page.locator(f'a[href="#/anzeigen/{posting_id}"]'))


def set_status(page: Page, posting_id: str, status: str) -> None:
    pool_row(page, posting_id).get_by_role("combobox", name=re.compile("Bewerbungsstatus")) \
        .select_option(status)


def check_button(page: Page, total: int):
    return page.get_by_role("button", name=f"Verfügbarkeit prüfen ({total})")


def served(app_url: str) -> int:
    return httpx.get(f"{app_url}/pool").json()["next_check"]["total"]


def test_the_demo_persona_counts_104_postings_for_the_check(page, app_url, data_root):
    repository = load(data_root)
    assert LINKED in check_batch(repository) and UNLINKED not in check_batch(repository)
    assert httpx.get(f"{app_url}/postings/{LINKED}").json()["checkable"] is True
    assert httpx.get(f"{app_url}/postings/{UNLINKED}").json()["checkable"] is False
    expect(check_button(page, COVERED)).to_be_visible()


def test_a_checkable_posting_waiting_for_an_answer_lowers_the_count(page, app_url):
    set_status(page, LINKED, "applied")
    expect(check_button(page, COVERED - 1)).to_be_visible()
    assert served(app_url) == COVERED - 1
    expect(pool_row(page, LINKED)).to_have_count(0)  # it no longer fits „Offen“


def test_the_same_posting_back_to_open_restores_the_count(page, app_url):
    page.get_by_role("combobox", name="Filter").select_option(label="Wartet auf Antwort")
    set_status(page, LINKED, "open")
    expect(check_button(page, COVERED)).to_be_visible()
    assert served(app_url) == COVERED
    page.get_by_role("combobox", name="Filter").select_option(label="Offen")
    expect(pool_row(page, LINKED)).to_be_visible()


def test_in_arbeit_keeps_the_count(page, app_url):
    set_status(page, LINKED, "in_progress")
    expect(page.get_by_text(re.compile(r"Bewerbungsstatus in Arbeit\."))).to_be_attached()
    expect(check_button(page, COVERED)).to_be_visible()
    assert served(app_url) == COVERED


def test_a_posting_without_a_checkable_link_keeps_the_count(page, app_url):
    set_status(page, UNLINKED, "applied")
    expect(pool_row(page, UNLINKED)).to_have_count(0)
    expect(check_button(page, COVERED)).to_be_visible()
    assert served(app_url) == COVERED


def test_a_failed_save_keeps_the_count(page, app_url):
    page.route(f"**/postings/{ON_PAGE}", lambda route: route.fulfill(
        status=500, json={"error": "internal error", "detail": "x"})
        if route.request.method == "PATCH" else route.continue_())
    set_status(page, ON_PAGE, "applied")
    expect(page.get_by_text("Der Bewerbungsstatus wurde nicht gespeichert.")).to_be_visible()
    expect(check_button(page, COVERED)).to_be_visible()
    page.unroute(f"**/postings/{ON_PAGE}")


def test_a_change_on_the_posting_page_shows_on_the_return_to_the_pool(page, app_url):
    pool_row(page, ON_PAGE).locator(f'a[href="#/anzeigen/{ON_PAGE}"]').first.click()
    page.get_by_role("combobox", name=re.compile("Bewerbungsstatus")).select_option("applied")
    expect(page.get_by_text("wird gespeichert…")).to_have_count(0)
    page.get_by_role("link", name="Zurück zur Liste").first.click()
    expect(check_button(page, COVERED - 1)).to_be_visible()
    assert served(app_url) == COVERED - 1
