"""Browser walkthrough of a second link for a stored posting: a posting that a check closed is
stored from a job board link; the single add of the employer's link, whose page holds a similar
text, adds that link to it and marks it available again (the result says so and shows the
similarity meter); „Als eigene Anzeige speichern“ asks first (cancelled once, by keyboard), and
once confirmed stores the link as a posting of its own, which leaves the first posting without it.
Real app (`create_app` served by uvicorn) over a temporary data repository, the built frontend in
Chromium, fake models and fake fetchers (no request leaves the machine). The tests share one
server and run in order, each building on the one before; run them as a set: `pytest -m e2e`
after `npm --prefix frontend run build`."""

import threading
import time

import pytest
import uvicorn
from conftest import ScriptedModel, ToolScriptModel, write_json
from playwright.sync_api import Page, expect, sync_playwright
from test_triage_graph import POLICY_PACK, Harness, add_posting

from jobadvaisor.api.app import create_app
from jobadvaisor.data.loader import load
from jobadvaisor.intake.fetch import Page as FetchedPage
from jobadvaisor.intake.postings import Intake
from jobadvaisor.settings import REPOSITORY_ROOT
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

pytestmark = pytest.mark.e2e

FRONTEND = REPOSITORY_ROOT / "frontend/dist"
BOARD_URL = "https://jobs.example.test/stellen/data-engineer-4711"  # the link p1 was stored with
EMPLOYER_URL = "https://karriere.beispiel.test/offen/data-engineer"  # the second link
TITLE = "Data Engineer"
COMPANY = "Beispiel GmbH"
# 100 distinct words; the employer's page keeps the first 90 and ends otherwise: 86 of its 96
# five-word sequences are found in the stored text, so the similarity is 89 (floor of 89.6)
STORED_TEXT = " ".join(f"wort{n}" for n in range(100))
EMPLOYER_TEXT = " ".join([f"wort{n}" for n in range(90)] + [f"neu{n}" for n in range(10)])
SIMILARITY = 89
CLOSED = {"state": "closed", "set_at": "2026-11-01T09:00:00Z", "set_by": "check"}
WAIT = 60_000  # ms; a fake fetch takes well under a second


def filled(schema, prompt) -> dict:
    """The field-fill answer for the posting stored as its own: another title than the first's."""
    return {"title": "Data Engineer (Arbeitgeber)", "company": COMPANY, "location_raw": "Berlin"}


@pytest.fixture(scope="module")
def data_root(tmp_path_factory):
    """The temporary data repository: profile, policy pack and the posting `p1`, stored from
    `BOARD_URL` and closed by a check."""
    root = tmp_path_factory.mktemp("e2e-second-link") / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    add_posting(root, "p1", TITLE, company=COMPANY, text=STORED_TEXT, source_type="url",
                urls=[BOARD_URL], availability=CLOSED)
    return root


@pytest.fixture(scope="module")
def fetched():
    """Every URL the fake fetch was asked for, in order."""
    return []


@pytest.fixture(scope="module")
def app_url(data_root, fetched, tmp_path_factory):
    """Base URL of the real app on a free localhost port over `data_root`, with the ladder's
    plain and rendered fetch replaced by a fake that serves `EMPLOYER_TEXT` for `EMPLOYER_URL`
    and no content-guard classifier. Fails with a build hint when `frontend/dist` is missing;
    stops the server afterwards."""
    if not (FRONTEND / "index.html").is_file():
        pytest.fail("frontend/dist is missing: run `npm --prefix frontend run build` first")

    def fake_page(url: str) -> FetchedPage:
        fetched.append(url)
        assert url == EMPLOYER_URL, f"the walkthrough fetched {url}"
        return FetchedPage(url, EMPLOYER_TEXT)

    patch = pytest.MonkeyPatch()
    thread = None
    try:
        patch.setenv("STATE_DIRECTORY", str(tmp_path_factory.mktemp("e2e-second-link-state")))
        patch.setattr("jobadvaisor.intake.ladder.fetch_plain", fake_page)
        patch.setattr("jobadvaisor.intake.ladder.fetch_rendered", fake_page)
        harness = Harness(tmp_path_factory.mktemp("e2e-second-link-triage"), data_root)
        app = create_app(
            Runs(harness.graph, harness.context),
            Intake(data_root, ScriptedModel(filled), ContentGuard(None, {}),
                   loop_model=ToolScriptModel(plan=[])),
            agent=lambda messages: pytest.fail("the walkthrough never chats"), frontend=FRONTEND)
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started, "the app did not start"
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        if thread:
            server.should_exit = True
            thread.join(10)
        patch.undo()


@pytest.fixture(scope="module")
def page(app_url):
    """One Chromium page for the whole walkthrough; default timeout 10 s."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(10_000)
        yield page
        browser.close()


def press(page: Page, name: str) -> None:
    """Operate the button `name` by keyboard: focus it and press Enter."""
    button = page.get_by_role("button", name=name, exact=True)
    button.focus()
    button.press("Enter")


def test_a_second_link_is_added_to_the_stored_posting_and_reopens_it(
        page, app_url, data_root, fetched):
    assert load(data_root).postings["p1"].availability.state == "closed"
    page.goto(f"{app_url}/#/hinzufuegen")
    page.get_by_label("Link zur Anzeige").fill(EMPLOYER_URL)
    page.get_by_role("button", name="Hinzufügen", exact=True).click()
    expect(page.get_by_role("heading", name="Schon gespeichert")).to_be_visible(timeout=WAIT)
    expect(page.get_by_text(
        "Der Link ist neu, aber der Anzeigentext ähnelt dieser gespeicherten Anzeige. "
        "Der Link wurde ihr hinzugefügt, sie ist wieder als verfügbar markiert.")).to_be_visible()
    meter = page.get_by_role("meter", name="Textähnlichkeit")
    expect(meter).to_have_attribute("aria-valuenow", str(SIMILARITY))
    expect(meter).to_have_attribute("aria-valuetext", f"{SIMILARITY} %")
    expect(meter.locator("span")).to_have_attribute("style", "left: 45%;")  # (89 - 80) of 20
    expect(page.get_by_text(f"{SIMILARITY} %", exact=True).last).to_be_visible()
    expect(page.get_by_text("Ab 80 % gilt ein Text als ähnlich, 100 % ist derselbe Text.")
           ).to_be_visible()
    expect(page.get_by_role("button", name="Als eigene Anzeige speichern")).to_be_visible()

    postings = load(data_root).postings
    assert list(postings) == ["p1"]  # nothing new was stored
    assert postings["p1"].urls == [BOARD_URL, EMPLOYER_URL]
    assert postings["p1"].added_urls == [EMPLOYER_URL]
    assert postings["p1"].availability.state == "available"
    assert postings["p1"].availability.set_by == "check"
    assert fetched == [EMPLOYER_URL]


def test_cancelling_the_confirmation_by_keyboard_stores_nothing(page, data_root, fetched):
    press(page, "Als eigene Anzeige speichern")  # the result of the add above is still shown
    question = page.get_by_role("group", name="Als eigene Anzeige speichern? Der Link wird von "
                                f"„{TITLE}“ bei {COMPANY} gelöst und als eigene Anzeige "
                                "gespeichert. Die Seite wird dafür noch einmal abgerufen.")
    expect(question).to_be_visible()
    expect(page.get_by_role("button", name="Als eigene Anzeige speichern", exact=True)
           ).to_have_count(0)  # the question replaces the button
    expect(page.get_by_role("button", name="Ja, als eigene Anzeige speichern")).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")  # „Abbrechen“, reached from where the focus went
    expect(question).to_have_count(0)
    expect(page.get_by_role("heading", name="Schon gespeichert")).to_be_visible()
    expect(page.get_by_role("meter", name="Textähnlichkeit")).to_be_visible()
    expect(page.get_by_role("button", name="Als eigene Anzeige speichern", exact=True)
           ).to_be_focused()  # the button is back where the user left it
    postings = load(data_root).postings
    assert list(postings) == ["p1"]
    assert postings["p1"].urls == [BOARD_URL, EMPLOYER_URL]
    assert fetched == [EMPLOYER_URL]  # nothing was fetched again


def test_confirming_by_keyboard_stores_the_link_as_its_own_posting(
        page, app_url, data_root, fetched):
    press(page, "Als eigene Anzeige speichern")
    press(page, "Ja, als eigene Anzeige speichern")
    heading = page.get_by_role("heading", name="Anzeige hinzugefügt")
    expect(heading).to_be_visible(timeout=WAIT)
    expect(heading).to_be_focused()  # the result replaces the one the user acted on
    expect(page.get_by_role("meter")).to_have_count(0)
    expect(page.get_by_role("button", name="Als eigene Anzeige speichern")).to_have_count(0)
    assert fetched == [EMPLOYER_URL, EMPLOYER_URL]  # the page was fetched again

    postings = load(data_root).postings
    assert len(postings) == 2
    (new_id,) = set(postings) - {"p1"}
    assert postings[new_id].urls == [EMPLOYER_URL]
    assert postings[new_id].added_urls is None
    assert postings[new_id].text == EMPLOYER_TEXT
    assert postings["p1"].urls == [BOARD_URL]  # the link left it
    assert postings["p1"].added_urls is None
    assert postings["p1"].availability.state == "available"  # which stays as it is
    assert postings["p1"].availability.set_by == "check"
    assert postings["p1"].title == TITLE
    assert postings["p1"].text == STORED_TEXT
    expect(page.get_by_role("link", name="Anzeige ansehen")).to_have_attribute(
        "href", f"#/anzeigen/{new_id}")


def test_the_same_link_again_is_a_duplicate_by_link_without_a_way_to_store_it(
        page, app_url, data_root, fetched):
    page.goto(f"{app_url}/#/hinzufuegen")
    page.get_by_label("Link zur Anzeige").fill(EMPLOYER_URL)
    page.get_by_role("button", name="Hinzufügen", exact=True).click()
    expect(page.get_by_role("heading", name="Schon gespeichert")).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("Diese Anzeige wurde schon einmal hinzugefügt")).to_be_visible()
    expect(page.get_by_role("meter")).to_have_count(0)
    expect(page.get_by_role("button", name="Als eigene Anzeige speichern")).to_have_count(0)
    assert len(fetched) == 2  # no further fetch happened
    assert len(load(data_root).postings) == 2


def test_the_first_posting_page_shows_it_available_by_a_check(page, app_url):
    page.goto(f"{app_url}/#/anzeigen/p1")
    expect(page.get_by_label("Verfügbarkeit", exact=True)).to_have_value("available")
    expect(page.get_by_text("laut Prüfung vom")).to_be_visible()
