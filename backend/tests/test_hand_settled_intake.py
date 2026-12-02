"""A link the user settled by hand is not fetched when it is entered as one link, as several links
or in a list import (posting-intake → Requirement: Hand-settled link not fetched; design D4a).
Regression tests, no model call; `closed_site` records every request, so "not fetched" is
checked on its `hits`."""

import time
from datetime import UTC, datetime

import pytest
from conftest import FakeStructuredModel, ToolScriptModel, write_json
from fastapi.testclient import TestClient
from test_intake_duplicates import FIELDS
from test_triage_graph import POLICY_PACK, Harness

from jobadvaisor.api.app import create_app
from jobadvaisor.data.loader import DataRepositoryError
from jobadvaisor.data.models import ImportMapping, UnsettledLink, UnsettledLinks
from jobadvaisor.data.writer import update_unsettled_links
from jobadvaisor.intake.entries import Entry
from jobadvaisor.intake.imports import Imports, import_entry
from jobadvaisor.intake.postings import HandSettledError, Intake, add_from_url
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

WORDS = {"closed": "geschlossen", "unreachable": "nicht erreichbar"}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    return root


@pytest.fixture
def intake(root):
    return Intake(root, FakeStructuredModel(*[FIELDS] * 6), ContentGuard(None, {}),
                  loop_model=ToolScriptModel(plan=[]))


@pytest.fixture
def http(tmp_path, root, intake):
    harness = Harness(tmp_path, root)
    return TestClient(create_app(Runs(harness.graph, harness.context), intake),
                      raise_server_exceptions=False)


def settle(root, *links: tuple[str, str]) -> None:
    """Write the list with one row settled by hand per `(url, outcome)`."""
    rows = [UnsettledLink.model_validate({
        "url": url, "title": "Old title", "source": "mailbox", "state": "unread", "tries": 1,
        "added_at": datetime(2026, 11, 20, tzinfo=UTC),
        "settled": {"outcome": outcome, "at": datetime(2026, 11, 30, tzinfo=UTC)}})
        for url, outcome in links]
    update_unsettled_links(root, lambda current: UnsettledLinks(schema_version="1", links=rows))


def break_list(root) -> None:
    (root / "unsettled-links.json").write_text("{not json")


def stored(root) -> list[str]:
    return sorted(path.stem for path in (root / "postings").glob("*.json"))


# --- add_from_url -----------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", ["closed", "unreachable"])
@pytest.mark.parametrize("force", [False, True])
def test_a_settled_link_is_refused_without_a_fetch_also_when_forced(
        intake, root, closed_site, outcome, force):
    """posting-intake → Scenarios: One link, and a forced add of a settled link refused."""
    link = f"{closed_site.url}/open"
    settle(root, (f"{link}?utm_source=mail", outcome))
    with pytest.raises(HandSettledError) as raised:
        add_from_url(intake, link, allow_text_duplicate=force)
    assert raised.value.outcome == outcome
    assert closed_site.hits == [] and stored(root) == []


def test_a_stored_and_settled_link_returns_its_posting_first(intake, root, closed_site):
    """posting-intake → Scenario: Stored and settled link entered."""
    link = f"{closed_site.url}/open"
    first = add_from_url(intake, link)[0]
    hits = list(closed_site.hits)
    settle(root, (link, "closed"))
    posting_id, _, duplicate, attempts = add_from_url(intake, link)
    assert (posting_id, duplicate.reason, attempts) == (first, "url", [])
    assert closed_site.hits == hits


def test_the_check_covers_the_submitted_link_only(intake, root, closed_site):
    """design D4a: a submitted link whose download redirects onto a settled link is fetched and
    stored; the check applies to the submitted link, not to the final URL."""
    settle(root, (f"{closed_site.url}/open", "closed"))
    posting_id, posting, duplicate, attempts = add_from_url(intake, f"{closed_site.url}/moved")
    assert duplicate is None and attempts and stored(root) == [posting_id]
    assert closed_site.hits == ["/moved", "/open"]
    assert posting.urls == [f"{closed_site.url}/moved", f"{closed_site.url}/open"]


def test_an_unreadable_list_refuses_the_link_without_a_fetch(intake, root, closed_site):
    """posting-intake → Scenario: Unreadable list."""
    break_list(root)
    with pytest.raises(DataRepositoryError, match="unsettled-links.json"):
        add_from_url(intake, f"{closed_site.url}/open")
    assert closed_site.hits == [] and stored(root) == []


# --- POST /postings ---------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", ["closed", "unreachable"])
def test_one_settled_link_answers_409_with_its_outcome_and_stores_nothing(
        http, root, closed_site, outcome):
    settle(root, (f"{closed_site.url}/open", outcome))
    answer = http.post("/postings", data={"url": f"{closed_site.url}/open"})
    assert answer.status_code == 409 and answer.json()["error"] == "settled by hand"
    assert answer.json()["settled"] == {"outcome": outcome}
    forced = http.post("/postings", data={"url": f"{closed_site.url}/open", "force": "true"})
    assert forced.status_code == 409 and forced.json()["settled"] == {"outcome": outcome}
    assert closed_site.hits == [] and stored(root) == []


def test_one_stored_and_settled_link_names_the_stored_posting(http, root, closed_site):
    first = http.post("/postings", data={"url": f"{closed_site.url}/open"}).json()["posting_id"]
    settle(root, (f"{closed_site.url}/open", "closed"))
    answer = http.post("/postings", data={"url": f"{closed_site.url}/open"})
    assert answer.status_code == 200 and answer.json()["posting_id"] == first
    assert answer.json()["duplicate_by"] == "url"


def test_one_link_is_503_for_an_unreadable_list_and_nothing_is_fetched(http, root, closed_site):
    break_list(root)
    answer = http.post("/postings", data={"url": f"{closed_site.url}/open"})
    assert answer.status_code == 503 and answer.json()["error"] == "unsettled links unreadable"
    assert answer.json()["detail"].startswith("unsettled-links.json")
    assert closed_site.hits == [] and stored(root) == []


def test_a_pasted_text_needs_no_list(http, root):
    """The check sits on the link path only: a pasted text stores whatever the list holds."""
    break_list(root)
    assert http.post("/postings", data={"text": "x " * 200}).status_code == 201


# --- POST /postings/batch ---------------------------------------------------------------------


def batch(http, *urls):
    return http.post("/postings/batch", json={"urls": list(urls)})


def test_several_links_fetch_the_others_and_answer_the_settled_one_as_settled(
        http, root, closed_site):
    """posting-intake → Scenario: Several links."""
    settle(root, (f"{closed_site.url}/filled", "unreachable"))
    first, settled, last = batch(http, f"{closed_site.url}/open", f"{closed_site.url}/filled",
                                 f"{closed_site.url}/error").json()["results"]
    assert first["outcome"] == "stored"
    assert settled == {"url": f"{closed_site.url}/filled", "outcome": "settled",
                       "settled": {"outcome": "unreachable"}}
    assert last["outcome"] == "failed"
    assert "/filled" not in closed_site.hits and stored(root) == [first["posting_id"]]


def test_several_links_name_a_stored_and_settled_one_as_a_duplicate(http, root, closed_site):
    first = batch(http, f"{closed_site.url}/open").json()["results"][0]["posting_id"]
    settle(root, (f"{closed_site.url}/open", "closed"))
    result, = batch(http, f"{closed_site.url}/open").json()["results"]
    assert (result["outcome"], result["posting_id"], result["duplicate_by"]) == (
        "duplicate", first, "url")


def test_several_links_fail_each_for_an_unreadable_list(http, root, closed_site):
    break_list(root)
    results = batch(http, f"{closed_site.url}/open", f"{closed_site.url}/alt").json()["results"]
    assert [r["outcome"] for r in results] == ["failed", "failed"]
    assert all(r["detail"].startswith("unsettled-links.json") for r in results)
    assert all(r["error"] == "unsettled links unreadable" for r in results)  # the frontend's marker
    assert closed_site.hits == [] and stored(root) == []


# --- list import ------------------------------------------------------------------------------


def entry(url: str) -> Entry:
    return Entry("Offen", "Backend Engineer", url, None, None)


@pytest.mark.parametrize("outcome", ["closed", "unreachable"])
def test_an_entry_with_a_settled_link_is_skipped_with_the_outcomes_word(
        intake, root, closed_site, outcome):
    """posting-intake → Scenario: List import."""
    link = f"{closed_site.url}/open"
    settle(root, (link, outcome))
    assert import_entry(intake, entry(link), ImportMapping()) == (
        "skipped_settled", None, WORDS[outcome])
    assert closed_site.hits == [] and stored(root) == []


def test_an_entry_with_a_stored_and_settled_link_is_a_duplicate(intake, root, closed_site):
    link = f"{closed_site.url}/open"
    first = add_from_url(intake, link)[0]
    settle(root, (link, "closed"))
    outcome, _, reason = import_entry(intake, entry(link), ImportMapping())
    assert (outcome, reason) == ("duplicate", None) and stored(root) == [first]


def test_an_entry_fails_for_an_unreadable_list_without_a_fetch(intake, root, closed_site):
    break_list(root)
    outcome, _, reason = import_entry(intake, entry(f"{closed_site.url}/open"), ImportMapping())
    assert (outcome, reason) == ("failed", "Liste der offenen Links nicht lesbar")
    assert closed_site.hits == []


def test_the_import_counts_and_lists_a_settled_entry(intake, root, closed_site):
    settle(root, (f"{closed_site.url}/filled", "closed"))
    imports = Imports(intake)
    listed = [entry(f"{closed_site.url}/open"), entry(f"{closed_site.url}/filled")]
    import_id = imports.start(listed, ImportMapping(), [])
    for _ in range(600):
        state = imports.read(import_id)
        if state["status"] != "running":
            break
        time.sleep(0.05)
    assert state["status"] == "done"
    assert state["counts"] == {"imported": 1, "duplicate": 0, "skipped_status": 0,
                               "skipped_gone": 0, "skipped_settled": 1, "failed": 0}
    assert state["not_imported"] == [{
        "row": "Backend Engineer", "url": f"{closed_site.url}/filled", "outcome": "skipped_settled",
        "reason": "geschlossen"}]
    assert "/filled" not in closed_site.hits
