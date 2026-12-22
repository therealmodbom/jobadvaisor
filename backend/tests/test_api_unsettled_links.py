"""`/unsettled-links` and the list upkeep of `POST /alert-mails/runs`
(`openspec/changes/archive/2026-11-27-182-unsettled-links-list/design.md` D7). Regression tests,
no model call."""

import logging
import threading
from datetime import UTC, datetime

import pytest
from conftest import FakeStructuredModel, write_json
from fastapi.testclient import TestClient
from test_alert_mail import fixture
from test_api_alert_mails import client, settled
from test_intake_duplicates import SIMILAR, TEXT
from test_triage_graph import POLICY_PACK, Harness, add_posting

import jobadvaisor.api.app as app_module
import jobadvaisor.data.writer as writer_module
import jobadvaisor.intake.alert_runs as runs_module
import jobadvaisor.intake.postings as postings_module
from jobadvaisor.api.app import create_app
from jobadvaisor.data.models import Availability, LockedEntry, UnsettledLink, UnsettledLinks
from jobadvaisor.data.writer import (
    read_posting,
    read_unsettled_links,
    update_mailbox_account,
    update_posting,
    update_unsettled_links,
)
from jobadvaisor.evals.fixture_pdf import minimal_pdf
from jobadvaisor.intake.alert_runs import AlertRuns
from jobadvaisor.intake.fetch import Page
from jobadvaisor.intake.ladder import LadderResult
from jobadvaisor.intake.postings import Intake, PostingNotFoundError
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

A, B = "https://jobs.example.org/stelle/1", "https://jobs.example.org/stelle/2"
LINKEDIN = "https://www.linkedin.com/jobs/view/4100000101"
EARLIER = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
RATE_LIMITED = [{"step": "plain", "url": A, "outcome": "HTTP 429"}]
FIELDS = {"url", "title", "source", "state", "tries", "added_at", "last_tried_at", "attempts",
          "reason", "settled", "in_run"}
HAND = {"outcome": "closed", "at": datetime(2026, 11, 30, 9, 0, tzinfo=UTC)}


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    add_posting(root, "p1", "Engineer 1")
    return root


def answering(outcomes: dict):
    """An `add_from_url` stand-in: per URL a posting ID, or an exception to raise."""
    def add(intake, url, *, allow_text_duplicate=False, login=None):
        outcome = outcomes[url]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome, None, None, []
    return add


def holding(monkeypatch):
    """An `add_from_url` that stores every link once `release` is set; `entered` is set once
    the first call is inside."""
    entered, release = threading.Event(), threading.Event()

    def add(intake, url, *, allow_text_duplicate=False, login=None):
        entered.set()
        assert release.wait(30)
        return "p", None, None, []
    monkeypatch.setattr(runs_module, "add_from_url", add)
    return entered, release


def listed(root, *links: UnsettledLink) -> None:
    update_unsettled_links(root, lambda current: UnsettledLinks(schema_version="1",
                                                                links=list(links)))


def row(url: str, **changes) -> UnsettledLink:
    """A row a mailbox run left unread with one try."""
    return UnsettledLink.model_validate({
        "url": url, "title": "Old title", "source": "mailbox", "state": "unread", "tries": 1,
        "added_at": EARLIER, "last_tried_at": EARLIER,
        "attempts": [{"step": "plain", "outcome": "HTTP 429"}]} | changes)


def run(http, entries: list[dict], **body) -> dict:
    answer = http.post("/alert-mails/runs", json={"entries": entries} | body)
    assert answer.status_code == 202, answer.text
    return settled(http, answer.json()["run_id"])


def test_a_pasted_runs_failed_entry_is_listed_with_the_source_paste(tmp_path, root,
                                                                     monkeypatch):
    """posting-intake → Scenario: Pasted mail."""
    monkeypatch.setattr(runs_module, "add_from_url", answering({
        A: PostingNotFoundError(RATE_LIMITED), B: "b"}))
    http = client(tmp_path, root)
    run(http, [{"url": A, "title": "Platform Engineer"}, {"url": B, "title": "B"}])
    answer = http.get("/unsettled-links")
    assert answer.status_code == 200
    body = answer.json()
    assert body["run_id"] is None and len(body["links"]) == 1
    link, = body["links"]
    assert set(link) == FIELDS
    assert (link["url"], link["title"], link["source"], link["state"], link["tries"],
            link["in_run"]) == (A, "Platform Engineer", "paste", "unread", 1, False)
    assert link["attempts"] == [{"step": "plain", "outcome": "HTTP 429"}]


def test_a_retry_that_stores_the_link_empties_the_list_and_marks_no_mail(tmp_path, root,
                                                                         monkeypatch):
    """posting-intake → Scenario: Retry stores a link."""
    update_mailbox_account(root, "imap.example.org", 993, "name@example.org")
    before = (root / "mailbox.json").read_bytes()
    listed(root, row(A))
    monkeypatch.setattr(runs_module, "add_from_url", answering({A: "a"}))
    http = client(tmp_path, root)
    run(http, [{"url": A, "title": "Old title"}])
    assert http.get("/unsettled-links").json()["links"] == []
    assert (root / "mailbox.json").read_bytes() == before


def test_a_retry_that_fails_again_keeps_the_row_its_source_and_first_date(tmp_path, root,
                                                                         monkeypatch):
    """posting-intake → Scenario: Retry fails again; the route cleans the posted link first,
    and the cleaned link still matches the row."""
    listed(root, row(LINKEDIN))
    monkeypatch.setattr(runs_module, "add_from_url", answering({
        LINKEDIN: PostingNotFoundError([{"step": "plain", "url": LINKEDIN,
                                         "outcome": "HTTP 999"}])}))
    http = client(tmp_path, root)
    raw = f"{LINKEDIN.replace('/jobs/', '/comm/jobs/')}/?trk=TOKEN-4"
    run(http, [{"url": raw, "title": "Old title"}])  # no `source`: a retry from the list
    again, = read_unsettled_links(root).links
    assert (again.url, again.source, again.added_at, again.tries, again.state) == (
        LINKEDIN, "mailbox", EARLIER, 2, "unread")
    assert again.last_tried_at > EARLIER
    assert [a.outcome for a in again.attempts] == ["HTTP 999"]


def test_a_retry_while_a_run_computes_is_409_naming_it(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Retry during a run."""
    listed(root, row(B))
    entered, release = holding(monkeypatch)
    http = client(tmp_path, root)
    first = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]})
    assert entered.wait(10)
    retry = http.post("/alert-mails/runs", json={"entries": [{"url": B, "title": "B"}]})
    assert retry.status_code == 409 and retry.json()["error"] == "alert run in progress"
    assert retry.json()["run_id"] == first.json()["run_id"]
    release.set()
    settled(http, first.json()["run_id"])


def test_the_list_names_the_computing_run_and_none_after_it(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: List names the computing run."""
    entered, release = holding(monkeypatch)
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]}
                       ).json()["run_id"]
    assert entered.wait(10)
    during = http.get("/unsettled-links").json()
    assert during["run_id"] == run_id
    assert [(link["url"], link["state"], link["in_run"]) for link in during["links"]] == [
        (A, "waiting", True)]
    release.set()
    settled(http, run_id)
    assert http.get("/unsettled-links").json() == {"links": [], "run_id": None, "locked": []}


def test_a_run_takes_up_to_1000_entries(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: More than 100 links."""
    links = [f"https://jobs.example.org/stelle/{n}" for n in range(1001)]
    monkeypatch.setattr(runs_module, "add_from_url", answering(dict.fromkeys(links, "p")))
    http = client(tmp_path, root)
    state = run(http, [{"url": url, "title": "t"} for url in links[:140]])
    assert state["total"] == 140 and state["status"] == "done"
    refused = http.post("/alert-mails/runs",
                        json={"entries": [{"url": url, "title": "t"} for url in links]})
    assert refused.status_code == 422 and refused.json()["error"] == "invalid request"


@pytest.mark.parametrize("source", ["mailbox", "paste"])
def test_a_run_lists_a_new_link_with_the_source_it_names(tmp_path, root, monkeypatch, source):
    monkeypatch.setattr(runs_module, "add_from_url", answering({
        A: PostingNotFoundError(RATE_LIMITED)}))
    http = client(tmp_path, root)
    run(http, [{"url": A, "title": "A"}], source=source)
    assert read_unsettled_links(root).links[0].source == source


def test_an_unknown_source_is_refused(tmp_path, root):
    answer = client(tmp_path, root).post("/alert-mails/runs", json={
        "entries": [{"url": A, "title": "A"}], "source": "mail"})
    assert answer.status_code == 422


# --- removal ----------------------------------------------------------------------------------


def delete(http, url: str):
    return http.request("DELETE", "/unsettled-links", json={"url": url})


def test_a_removal_answers_the_list_without_the_link(tmp_path, root):
    """posting-intake → Scenario: Remove a link."""
    listed(root, row(A), row(B, last_tried_at=datetime(2026, 11, 21, tzinfo=UTC)))
    http = client(tmp_path, root)
    answer = delete(http, A)
    assert answer.status_code == 200
    assert [link["url"] for link in answer.json()["links"]] == [B]
    assert set(answer.json()) == {"links"}
    assert [r.url for r in read_unsettled_links(root).links] == [B]


def test_a_removal_of_an_unknown_link_is_404(tmp_path, root):
    """posting-intake → Scenario: Unknown link."""
    listed(root, row(A))
    answer = delete(client(tmp_path, root), B)
    assert answer.status_code == 404 and answer.json()["error"] == "not found"


def test_a_removal_of_a_link_in_the_computing_run_is_409(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Remove during the run."""
    entered, release = holding(monkeypatch)
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]}
                       ).json()["run_id"]
    assert entered.wait(10)
    answer = delete(http, A)
    assert answer.status_code == 409 and answer.json()["error"] == "link in run"
    release.set()
    settled(http, run_id)


# --- locked entries ---------------------------------------------------------------------------


def with_locked(root, *titles: str) -> None:
    """The list holds row A and one locked entry per title, the later title the newer."""
    update_unsettled_links(root, lambda current: UnsettledLinks(
        schema_version="1", links=[row(A)], locked=[
            LockedEntry(title=title, reason="timeout",
                        added_at=datetime(2026, 12, 1 + n, tzinfo=UTC))
            for n, title in enumerate(titles)]))


def test_the_list_serves_the_locked_entries_newest_first(tmp_path, root):
    """posting-intake → Scenario: Locked entry listed."""
    with_locked(root, "Stelle 1", "Stelle 2")
    answer = client(tmp_path, root).get("/unsettled-links").json()
    assert answer["locked"] == [
        {"title": "Stelle 2", "reason": "timeout", "added_at": "2026-12-02T00:00:00Z"},
        {"title": "Stelle 1", "reason": "timeout", "added_at": "2026-12-01T00:00:00Z"}]
    assert client(tmp_path, root).get("/unsettled-links").json()["links"][0]["url"] == A


def test_a_list_without_locked_entries_serves_an_empty_list(tmp_path, root):
    listed(root, row(A))
    assert client(tmp_path, root).get("/unsettled-links").json()["locked"] == []


def test_a_locked_removal_answers_the_rest_and_drops_the_field_when_empty(tmp_path, root):
    """posting-intake → Scenario: Remove a locked entry; data-repository → Scenario: Last locked
    entry removed. The title compares by its key."""
    with_locked(root, "Stelle 1", "Stelle 2")
    http = client(tmp_path, root)
    answer = http.request("DELETE", "/unsettled-links/locked", json={"title": " stelle  1 "})
    assert answer.status_code == 200 and set(answer.json()) == {"locked"}
    assert [entry["title"] for entry in answer.json()["locked"]] == ["Stelle 2"]
    http.request("DELETE", "/unsettled-links/locked", json={"title": "Stelle 2"})
    assert read_unsettled_links(root).locked is None
    assert "locked" not in (root / "unsettled-links.json").read_text()
    missing = http.request("DELETE", "/unsettled-links/locked", json={"title": "Stelle 2"})
    assert missing.status_code == 404 and missing.json()["error"] == "not found"


# --- hand outcomes ----------------------------------------------------------------------------


def patch(http, url: str, outcome):
    return http.request("PATCH", "/unsettled-links", json={"url": url, "outcome": outcome})


def test_a_set_answers_the_list_with_the_outcome_and_an_undo_without(tmp_path, root):
    """posting-intake → Scenarios: Not read link set closed, Undo; the file holds no sender,
    subject or mail text."""
    update_mailbox_account(root, "imap.example.org", 993, "name@example.org")
    before = (root / "mailbox.json").read_bytes()
    listed(root, row(A), row(B, last_tried_at=datetime(2026, 11, 21, tzinfo=UTC)))
    http = client(tmp_path, root)
    answer = patch(http, A, "closed")
    assert answer.status_code == 200 and set(answer.json()) == {"links"}
    by_url = {link["url"]: link for link in answer.json()["links"]}
    assert set(by_url[A]) == FIELDS and by_url[B]["settled"] is None
    assert by_url[A]["settled"]["outcome"] == "closed" and by_url[A]["state"] == "unread"
    assert http.get("/unsettled-links").json()["links"][0]["url"] == A  # by `settled.at`
    assert set(read_unsettled_links(root).links[0].model_dump()) == FIELDS - {"in_run"}
    assert (root / "mailbox.json").read_bytes() == before
    undone = patch(http, A, None)
    assert undone.status_code == 200
    assert {link["url"]: link["settled"] for link in undone.json()["links"]} == {A: None, B: None}
    assert rows_of(root)[A] == row(A)


def rows_of(root) -> dict[str, UnsettledLink]:
    return {r.url: r for r in read_unsettled_links(root).links}


def test_a_set_of_an_unknown_link_is_404(tmp_path, root):
    listed(root, row(A))
    answer = patch(client(tmp_path, root), B, "closed")
    assert answer.status_code == 404 and answer.json()["error"] == "not found"


def test_a_set_of_a_link_in_the_computing_run_is_409(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Link still in the run."""
    entered, release = holding(monkeypatch)
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]}
                       ).json()["run_id"]
    assert entered.wait(10)
    answer = patch(http, A, "unreachable")
    assert answer.status_code == 409 and answer.json()["error"] == "link in run"
    release.set()
    settled(http, run_id)


@pytest.mark.parametrize("body", [{"url": A, "outcome": "stored"}, {"url": A},
                                  {"url": A, "outcome": "closed", "extra": 1},
                                  {"outcome": "closed"}, {"url": "", "outcome": "closed"}])
def test_another_outcome_or_body_is_422(tmp_path, root, body):
    listed(root, row(A))
    answer = client(tmp_path, root).request("PATCH", "/unsettled-links", json=body)
    assert answer.status_code == 422 and answer.json()["error"] == "invalid request"
    assert rows_of(root) == {A: row(A)}


def test_a_get_serves_the_hand_outcome_of_a_settled_row(tmp_path, root):
    listed(root, row(A, settled=HAND), row(B))
    links = {link["url"]: link for link in client(tmp_path, root).get(
        "/unsettled-links").json()["links"]}
    assert links[A]["settled"] == {"outcome": "closed", "at": "2026-11-30T09:00:00Z"}
    assert links[B]["settled"] is None


def digest(http) -> list[dict]:
    """The entries `POST /alert-mails/preview` answers for the linkedin digest fixture."""
    answer = http.post("/alert-mails/preview", json={"html": fixture("linkedin-digest.html")})
    assert answer.status_code == 200, answer.text
    return answer.json()["entries"]


def test_the_preview_marks_a_settled_link_and_a_run_skips_it(tmp_path, root, monkeypatch):
    """posting-intake → Scenarios: Pasted mail with a settled link, Settled link in a pasted
    mail's run."""
    http = client(tmp_path, root)
    first, second, *_ = digest(http)
    listed(root, row(first["url"], settled=HAND))
    marked = digest(http)
    assert [entry["settled"] for entry in marked][:2] == [{"outcome": "closed"}, None]
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", lambda intake, url, **kw: (
        seen.append(url) or "p", None, None, []))
    state = run(http, [{"url": first["url"], "title": "A"}, {"url": second["url"], "title": "B"}])
    assert seen == [second["url"]]
    assert [(e["state"], e.get("settled")) for e in state["entries"]] == [
        ("settled", {"outcome": "closed"}), ("stored", None)]
    assert state["done"] == 2


def test_an_unreadable_list_shows_the_pick_list_unmarked_and_refuses_the_run(
        tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Unreadable list at the preview."""
    http = client(tmp_path, root)
    (root / "unsettled-links.json").write_text('{"schema_version": "1", "links": [{}]}')
    entries = digest(http)
    assert len(entries) == 6 and [entry["settled"] for entry in entries] == [None] * 6
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", lambda *args, **kw: seen.append(args))
    answer = http.post("/alert-mails/runs", json={"entries": [
        {"url": entries[0]["url"], "title": "A"}]})
    assert answer.status_code == 503 and answer.json()["error"] == "unsettled links unreadable"
    assert seen == []


# --- an unreadable list -----------------------------------------------------------------------


def refuse_list_writes(monkeypatch) -> None:
    """Make every write of `unsettled-links.json` fail with an `OSError`; other files write."""
    replace = writer_module._replace

    def refusing(path, entity):
        if path.name == "unsettled-links.json":
            raise PermissionError("read-only")
        replace(path, entity)
    monkeypatch.setattr(writer_module, "_replace", refusing)


@pytest.mark.parametrize("call", ["list", "remove", "remove locked", "run", "settle",
                                  "remove: write fails", "run: write fails",
                                  "settle: write fails"])
def test_an_invalid_list_file_is_503_and_starts_nothing(tmp_path, root, monkeypatch, call):
    """posting-intake → Scenarios: Invalid list file, List cannot be written."""
    if call.endswith("write fails"):
        listed(root, row(A))
        refuse_list_writes(monkeypatch)
        call = call.split(":")[0]
    else:
        (root / "unsettled-links.json").write_text('{"schema_version": "1", "links": [{}]}')
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", lambda *args, **kwargs: seen.append(args))
    http = client(tmp_path, root)
    answer = {"list": lambda: http.get("/unsettled-links"),
              "remove": lambda: delete(http, A),
              "remove locked": lambda: http.request("DELETE", "/unsettled-links/locked",
                                                    json={"title": "Stelle"}),
              "settle": lambda: patch(http, A, "closed"),
              "run": lambda: http.post("/alert-mails/runs",
                                       json={"entries": [{"url": A, "title": "A"}]})}[call]()
    assert answer.status_code == 503, answer.text
    assert answer.json()["error"] == "unsettled links unreadable"
    assert answer.json()["detail"].startswith("unsettled-links.json")
    assert "\n" not in answer.json()["detail"] and seen == []


# --- text or PDF added for an entry -----------------------------------------------------------
# (`openspec/changes/archive/2026-12-17-215-open-link-as-text/design.md` D1 to D5)

TRACKER = "https://trk.example.com/ls/click?upn=secret"
SUPPLIED = {"title": "Backend Engineer", "company": "Harbor Freight Analytics GmbH",
            "location_raw": "Bremen"}


def app_with_runs(tmp_path, root) -> tuple[TestClient, AlertRuns]:
    """A client whose app uses the returned `AlertRuns`, so a test can start a run itself."""
    harness = Harness(tmp_path, root)
    intake = Intake(root, FakeStructuredModel(), ContentGuard(None, {}))
    runs = AlertRuns(intake)
    return TestClient(create_app(Runs(harness.graph, harness.context), intake,
                                 frontend=root / "no-frontend-build", alert_runs=runs),
                      raise_server_exceptions=False), runs


def add_text(http, text: str = TEXT, pdf: bytes | None = None, **form):
    files = {"file": ("posting.pdf", pdf, "application/pdf")} if pdf is not None else None
    data = SUPPLIED | form | ({} if pdf is not None else {"text": text})
    return http.post("/postings", data=data, files=files)


def postings_of(root) -> dict:
    return {path.stem: read_posting(root, path.stem) for path in (root / "postings").glob("*.json")}


def rows_at(root) -> list[str]:
    return [link.url for link in read_unsettled_links(root).links]


def tracking(root, *hosts: str) -> None:
    write_json(root / "policy-pack.json", POLICY_PACK | {"tracking_hosts": list(hosts)})


def test_a_text_for_an_open_link_is_stored_with_it_and_the_row_leaves(tmp_path, root):
    """posting-intake → Scenarios: Text for an open link, Row removed."""
    listed(root, row(A), row(B))
    http = client(tmp_path, root)
    answer = add_text(http, open_link=A)
    assert answer.status_code == 201, answer.text
    body = answer.json()
    assert body["entry"] == {"removed": True, "linked": True} and body["duplicate"] is False
    posting = read_posting(root, body["posting_id"])
    assert (posting.urls, posting.added_urls, posting.source_type, posting.availability) == (
        [A], None, "text", None)
    assert rows_at(root) == [B]


def test_a_pdf_for_an_unclear_open_link_is_stored_with_it(tmp_path, root):
    """posting-intake → Scenario: PDF for an open link."""
    listed(root, row(A, state="unclear"))
    answer = add_text(client(tmp_path, root), pdf=minimal_pdf(TEXT), open_link=A)
    assert answer.status_code == 201, answer.text
    posting = read_posting(root, answer.json()["posting_id"])
    assert (posting.urls, posting.source_type) == ([A], "pdf")
    assert rows_at(root) == [] and answer.json()["entry"] == {"removed": True, "linked": True}


def test_the_open_link_is_stored_cleaned(tmp_path, root):
    listed(root, row(LINKEDIN))
    answer = add_text(client(tmp_path, root),
                      open_link=f"{LINKEDIN}?trackingId=abc&refId=xyz")
    assert answer.status_code == 201, answer.text
    assert read_posting(root, answer.json()["posting_id"]).urls == [LINKEDIN]
    assert rows_at(root) == []


def test_a_link_removed_on_another_device_is_still_stored(tmp_path, root):
    """posting-intake → Scenario: Link removed on another device."""
    answer = add_text(client(tmp_path, root), open_link=A)
    assert answer.status_code == 201, answer.text
    assert read_posting(root, answer.json()["posting_id"]).urls == [A]
    assert answer.json()["entry"] == {"removed": True, "linked": True}


def test_a_text_without_an_entry_changes_no_row(tmp_path, root):
    """posting-intake → Scenario: Text without an open link."""
    listed(root, row(A, title=SUPPLIED["title"]))
    answer = add_text(client(tmp_path, root))
    assert answer.status_code == 201 and answer.json()["entry"] is None
    assert read_posting(root, answer.json()["posting_id"]).urls == []
    assert rows_at(root) == [A]


def stored_closed(root, http) -> str:
    """A posting stored from TEXT through link B, closed by a check."""
    posting_id = add_text(http, open_link=B).json()["posting_id"]
    update_posting(root, posting_id, {"availability": Availability(
        state="closed", set_at=EARLIER, set_by="check").model_dump(mode="json")})
    return posting_id


def test_a_similar_text_adds_the_link_to_the_stored_posting_which_stays_closed(tmp_path, root):
    """posting-intake → Scenario: Similar text stored."""
    http = client(tmp_path, root)
    first = stored_closed(root, http)
    listed(root, row(A))
    answer = add_text(http, SIMILAR, open_link=A)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["posting_id"], body["duplicate_by"], body["reopened"]) == (
        first, "similar_text", False)
    assert body["entry"] == {"removed": True, "linked": True}
    posting = read_posting(root, first)
    assert (posting.urls, posting.added_urls, posting.availability.state) == (
        [B, A], [A], "closed")
    assert len(postings_of(root)) == 2 and rows_at(root) == []


def test_a_link_stored_meanwhile_answers_that_posting_unchanged(tmp_path, root):
    """posting-intake → Scenario: Link stored meanwhile."""
    http = client(tmp_path, root)
    first = add_text(http, open_link=A).json()["posting_id"]
    before = (root / "postings" / f"{first}.json").read_bytes()
    listed(root, row(A))
    answer = add_text(http, "Another text entirely, about a role at another company.",
                      open_link=A)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["posting_id"], answer.json()["duplicate_by"]) == (first, "url")
    assert answer.json()["entry"] == {"removed": True, "linked": True}
    assert (root / "postings" / f"{first}.json").read_bytes() == before and rows_at(root) == []


def test_a_text_for_a_locked_entry_is_stored_without_a_link(tmp_path, root):
    """posting-intake → Scenario: Text for a locked entry; the title is compared as for a
    removal."""
    with_locked(root, "Data Engineer (m/w/d)", "Other")
    answer = add_text(client(tmp_path, root), locked_title="  data engineer  (M/W/D) ")
    assert answer.status_code == 201, answer.text
    assert read_posting(root, answer.json()["posting_id"]).urls == []
    links = read_unsettled_links(root)
    assert [entry.title for entry in links.locked] == ["Other"] and rows_at(root) == [A]
    assert answer.json()["entry"] == {"removed": True, "linked": False}


def test_a_stored_text_for_a_locked_entry_leaves_the_posting_as_it_is(tmp_path, root):
    """posting-intake → Scenario: Stored posting for a locked entry."""
    http = client(tmp_path, root)
    first = add_text(http).json()["posting_id"]
    before = (root / "postings" / f"{first}.json").read_bytes()
    with_locked(root, "Stelle")
    answer = add_text(http, locked_title="Stelle")
    assert answer.status_code == 200 and answer.json()["duplicate_by"] == "text"
    assert answer.json()["entry"] == {"removed": True, "linked": False}
    assert (root / "postings" / f"{first}.json").read_bytes() == before
    assert read_unsettled_links(root).locked is None


@pytest.mark.parametrize("named", [A, TRACKER], ids=["unlisted host", "tracking host"])
def test_a_tracking_link_is_never_stored_with_a_new_text(tmp_path, root, named):
    """posting-intake → Scenario: Host listed after the link entered the list; a link on an
    unlisted host is stored."""
    tracking(root, "trk.example.com")
    listed(root, row(named))
    answer = add_text(client(tmp_path, root), open_link=named)
    assert answer.status_code == 201, answer.text
    linked = named == A
    assert answer.json()["entry"] == {"removed": True, "linked": linked}
    urls = read_posting(root, answer.json()["posting_id"]).urls
    assert urls == ([A] if linked else []) and rows_at(root) == []
    assert "secret" not in json_of(root)


def json_of(root) -> str:
    return "".join(path.read_text() for path in (root / "postings").glob("*.json"))


@pytest.mark.parametrize("named", [A, TRACKER], ids=["unlisted host", "tracking host"])
def test_a_tracking_link_is_never_added_to_a_stored_posting(tmp_path, root, named):
    """posting-intake → Scenario: Tracking link and a stored posting."""
    http = client(tmp_path, root)
    first = stored_closed(root, http)
    tracking(root, "trk.example.com")
    listed(root, row(named))
    answer = add_text(http, SIMILAR, open_link=named)
    assert answer.status_code == 200, answer.text
    linked = named == A
    assert (answer.json()["posting_id"], answer.json()["duplicate_by"]) == (first,
                                                                            "similar_text")
    assert answer.json()["entry"] == {"removed": True, "linked": linked}
    assert read_posting(root, first).urls == ([B, A] if linked else [B])
    assert rows_at(root) == [] and len(postings_of(root)) == 2


def test_a_tracking_link_a_posting_holds_answers_it_as_a_duplicate_by_link(tmp_path, root):
    """posting-intake → Scenario: Tracking link that a posting already holds; any text."""
    http = client(tmp_path, root)
    first = add_text(http, open_link=TRACKER).json()["posting_id"]
    assert read_posting(root, first).urls == [app_module.alert_mail.clean_link(TRACKER)]
    before = (root / "postings" / f"{first}.json").read_bytes()
    tracking(root, "trk.example.com")
    listed(root, row(TRACKER))
    answer = add_text(http, "A different text about another role, which matches nothing.",
                      open_link=TRACKER)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["posting_id"], answer.json()["duplicate_by"]) == (first, "url")
    assert answer.json()["entry"] == {"removed": True, "linked": True}
    assert (root / "postings" / f"{first}.json").read_bytes() == before
    assert rows_at(root) == [] and len(postings_of(root)) == 2


@pytest.mark.parametrize("form", [
    {"url": A, "open_link": A},
    {"url": A, "locked_title": "Stelle"},
    {"text": TEXT, "open_link": A, "locked_title": "Stelle"},
    {"text": TEXT, "open_link": "http://127.0.0.1/job"},
    {"text": TEXT, "open_link": "http://intranet/job"},
    {"text": TEXT, "open_link": "ftp://jobs.example.org/1"},
    {"open_link": A},
    {"text": "  ", "locked_title": "Stelle"},
], ids=["url and link", "url and title", "both", "loopback", "single label", "ftp",
        "no text", "blank text"])
def test_an_invalid_named_entry_is_422_and_stores_nothing(tmp_path, root, form):
    listed(root, row(A))
    answer = client(tmp_path, root).post("/postings", data=SUPPLIED | form)
    assert answer.status_code == 422 and answer.json()["error"] == "invalid request"
    assert list(postings_of(root)) == ["p1"] and rows_at(root) == [A]


@pytest.mark.parametrize("named", [{"open_link": A}, {"locked_title": "Stelle"}])
def test_an_unreadable_list_refuses_the_add(tmp_path, root, named):
    """posting-intake → Scenario: Unreadable list."""
    (root / "unsettled-links.json").write_text('{"schema_version": "1", "links": [{}]}')
    answer = add_text(client(tmp_path, root), **named)
    assert answer.status_code == 503 and answer.json()["error"] == "unsettled links unreadable"
    assert list(postings_of(root)) == ["p1"]


def test_an_unreadable_policy_pack_refuses_the_add(tmp_path, root):
    """posting-intake → Scenario: Unreadable policy pack."""
    listed(root, row(A))
    (root / "policy-pack.json").write_text("{")
    answer = add_text(client(tmp_path, root), open_link=A)
    assert answer.status_code == 503 and answer.json()["error"] == "policy pack unreadable"
    assert list(postings_of(root)) == ["p1"] and rows_at(root) == [A]


def test_a_link_still_in_the_run_refuses_the_add(tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Link still in the run."""
    entered, release = holding(monkeypatch)
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]}
                       ).json()["run_id"]
    assert entered.wait(10)
    answer = add_text(http, open_link=f"{A}?utm_source=mail")
    assert answer.status_code == 409 and answer.json()["error"] == "link in run"
    assert list(postings_of(root)) == ["p1"]
    release.set()
    settled(http, run_id)


def test_a_scanned_pdf_keeps_the_row(tmp_path, root):
    """posting-intake → Scenario: PDF without text."""
    listed(root, row(A))
    answer = add_text(client(tmp_path, root), pdf=minimal_pdf(""), open_link=A)
    assert answer.status_code == 422 and answer.json()["error"] == "no posting text"
    assert list(postings_of(root)) == ["p1"] and rows_at(root) == [A]


def test_a_list_not_writable_after_the_store_keeps_the_row_and_says_so(tmp_path, root,
                                                                       monkeypatch, caplog):
    """posting-intake → Scenarios: List not writable after the store, Added again after a
    failed write."""
    listed(root, row(A))
    http = client(tmp_path, root)
    with monkeypatch.context() as patched:
        refuse_list_writes(patched)
        answer = add_text(http, open_link=A)
    assert answer.status_code == 201, answer.text
    assert answer.json()["entry"] == {"removed": False, "linked": True}
    assert rows_at(root) == [A]
    assert "DataRepositoryError" in caplog.text and A not in caplog.text
    again = add_text(http, open_link=A)
    assert (again.json()["posting_id"], again.json()["duplicate_by"]) == (
        answer.json()["posting_id"], "url")
    assert again.json()["entry"] == {"removed": True, "linked": True}
    assert rows_at(root) == [] and len(postings_of(root)) == 2


# --- a run that starts during the add (D2's table), each run held by an event -----------------


def no_fetch(monkeypatch) -> list[str]:
    """`find_posting` stand-in that records each fetched link and fails, so a test sees that a
    run fetched nothing."""
    fetched = []

    def find(intake, url, hints=None, *, search_if_gone=True, login=None):
        fetched.append(url)
        return LadderResult(None, [])
    monkeypatch.setattr(postings_module, "find_posting", find)
    return fetched


def during_store(monkeypatch, before) -> None:
    """Call `before()` inside the add's step 4, before the posting is stored."""
    real = app_module.add_submission

    def add(*args, **kwargs):
        before()
        return real(*args, **kwargs)
    monkeypatch.setattr(app_module, "add_submission", add)


def wait_until(condition) -> None:
    for _ in range(500):
        if condition():
            return
        threading.Event().wait(0.01)
    raise AssertionError("condition never held")


def test_a_run_that_failed_the_link_before_the_store_lets_the_add_remove_it(tmp_path, root,
                                                                           monkeypatch):
    """posting-intake → Scenario: Run's fetch fails before the store."""
    listed(root, row(A))
    fetched = no_fetch(monkeypatch)
    http, runs = app_with_runs(tmp_path, root)
    started = []

    def run_ends_first():
        started.append(runs.start([runs_module.RunEntry(A, "A")], source="paste"))
        wait_until(lambda: runs.read(started[0])["status"] != "running")
    during_store(monkeypatch, run_ends_first)
    answer = add_text(http, open_link=A)
    assert fetched == [A] and runs.read(started[0])["entries"][0]["state"] == "failed"
    assert answer.json()["entry"] == {"removed": True, "linked": True} and rows_at(root) == []


def test_a_run_that_reaches_the_link_after_the_store_finds_it_without_a_fetch(tmp_path, root,
                                                                             monkeypatch):
    """posting-intake → Scenario: Run reaches the link after the store."""
    listed(root, row(A))
    fetched = no_fetch(monkeypatch)
    entered, release = threading.Event(), threading.Event()
    real = runs_module.add_from_url

    def add(intake, url, **kwargs):
        if url == B:
            entered.set()
            assert release.wait(30)
            return "p1", None, None, []
        return real(intake, url, **kwargs)
    monkeypatch.setattr(runs_module, "add_from_url", add)
    http, runs = app_with_runs(tmp_path, root)
    started = []

    def run_holds_the_link():
        started.append(runs.start([runs_module.RunEntry(B, "B"), runs_module.RunEntry(A, "A")],
                                  source="paste"))
        assert entered.wait(10)
    during_store(monkeypatch, run_holds_the_link)
    answer = add_text(http, open_link=A)
    assert answer.status_code == 201, answer.text
    assert answer.json()["entry"] == {"removed": False, "linked": True}
    assert A in rows_at(root)
    release.set()
    state = finished_run(runs, started[0])
    assert (state["entries"][1]["state"], state["entries"][1]["duplicate_by"]) == (
        "duplicate", "url")
    assert fetched == [] and A not in rows_at(root)


def finished_run(runs, run_id) -> dict:
    wait_until(lambda: runs.read(run_id)["status"] != "running")
    return runs.read(run_id)


@pytest.mark.parametrize("fetch_yields", [True, False], ids=["posting", "failure"])
def test_a_run_that_fetches_the_link_during_the_store(tmp_path, root, monkeypatch, fetch_yields):
    """posting-intake → Scenarios: Run's fetch fails after the store, Retry after the failed
    fetch; a fetch that yields the posting finds the stored one by its link."""
    listed(root, row(A))
    entered, release = threading.Event(), threading.Event()
    fetched = []

    def find(intake, url, hints=None, *, search_if_gone=True, login=None):
        fetched.append(url)
        entered.set()
        assert release.wait(30)
        if fetch_yields:
            return LadderResult(Page(url, TEXT), [])
        return LadderResult(None, [])
    monkeypatch.setattr(postings_module, "find_posting", find)
    http, runs = app_with_runs(tmp_path, root)
    started = []

    def run_fetches():
        started.append(runs.start([runs_module.RunEntry(A, "A")], source="paste"))
        assert entered.wait(10)
    during_store(monkeypatch, run_fetches)
    answer = add_text(http, open_link=A)
    assert answer.status_code == 201, answer.text
    assert answer.json()["entry"] == {"removed": False, "linked": True}
    release.set()
    state = finished_run(runs, started[0])
    assert len(postings_of(root)) == 2
    if fetch_yields:
        assert (state["entries"][0]["state"], state["entries"][0]["duplicate_by"]) == (
            "duplicate", "url")
        assert rows_at(root) == []
        return
    assert state["entries"][0]["state"] == "failed"
    kept, = read_unsettled_links(root).links
    assert (kept.url, kept.state, kept.tries) == (A, "unread", 2)
    monkeypatch.setattr(postings_module, "find_posting", lambda *args, **kwargs: pytest.fail(
        "a retry fetched a stored link"))
    retry = finished_run(runs, runs.start([runs_module.RunEntry(A, "A")], source="paste"))
    assert retry["entries"][0]["duplicate_by"] == "url"
    assert rows_at(root) == [] and len(postings_of(root)) == 2


def test_the_next_check_covers_a_text_stored_for_an_open_link(tmp_path, root):
    """posting-intake → Scenario: Next check."""
    from jobadvaisor.availability import check_batch
    from jobadvaisor.data.loader import load
    answer = add_text(client(tmp_path, root), open_link=A)
    assert answer.json()["posting_id"] in check_batch(load(root))


# --- an open link on a tracking host is never requested and never logged --------------------

QUERY = "upn=MARKERQ7-secret"
SECRET_TRACKER = f"https://trk.example.com/ls/click?{QUERY}"


@pytest.fixture
def outbound(monkeypatch) -> list[str]:
    """Every outbound request the process starts: a name lookup, a socket connect or a browser
    start. Each is recorded and refused, so a request never leaves the machine. The test client
    talks to the app in memory and opens no socket."""
    import socket

    import playwright.sync_api

    seen: list[str] = []

    def refuse(kind):
        def call(*args, **kwargs):
            seen.append(f"{kind} {args!r}")
            raise OSError(f"outbound {kind} refused by the test")
        return call
    monkeypatch.setattr(socket, "getaddrinfo", refuse("getaddrinfo"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", refuse("browser"))
    return seen


@pytest.fixture
def every_record(caplog):
    caplog.set_level(logging.DEBUG)  # the root and every library logger
    return caplog


def logged(caplog) -> str:
    """Each record's message, arguments and exception, whatever the handler's format."""
    return "\n".join(f"{record.getMessage()} {record.args!r} {record.exc_info!r} "
                     f"{record.exc_text} {record.stack_info}" for record in caplog.records
                     ) + caplog.text


def neither_requested_nor_logged(outbound, caplog) -> None:
    assert outbound == []
    text = logged(caplog)
    for needle in (SECRET_TRACKER, QUERY, "MARKERQ7", app_module.alert_mail.clean_link(
            SECRET_TRACKER)):
        assert needle not in text


def test_a_new_text_for_a_tracking_link_requests_and_logs_nothing(tmp_path, root, outbound,
                                                                  every_record):
    """posting-intake → Scenario: Open link on a tracking host, the text stored new."""
    tracking(root, "trk.example.com")
    listed(root, row(SECRET_TRACKER))
    http = client(tmp_path, root)
    outbound.clear()
    every_record.clear()
    answer = add_text(http, open_link=SECRET_TRACKER)
    assert answer.status_code == 201, answer.text
    assert answer.json()["entry"] == {"removed": True, "linked": False}
    neither_requested_nor_logged(outbound, every_record)


def test_a_similar_text_for_a_tracking_link_requests_and_logs_nothing(tmp_path, root,
                                                                      outbound, every_record):
    """posting-intake → Scenario: Tracking link and a stored posting by similar text."""
    http = client(tmp_path, root)
    first = stored_closed(root, http)
    tracking(root, "trk.example.com")
    listed(root, row(SECRET_TRACKER))
    outbound.clear()
    every_record.clear()
    answer = add_text(http, SIMILAR, open_link=SECRET_TRACKER)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["posting_id"], answer.json()["duplicate_by"]) == (first,
                                                                            "similar_text")
    neither_requested_nor_logged(outbound, every_record)


def test_a_tracking_link_a_posting_holds_requests_and_logs_nothing(tmp_path, root, outbound,
                                                                   every_record):
    """posting-intake → Scenario: Tracking link that a posting already holds."""
    http = client(tmp_path, root)
    first = add_text(http, open_link=SECRET_TRACKER).json()["posting_id"]
    tracking(root, "trk.example.com")
    listed(root, row(SECRET_TRACKER))
    outbound.clear()
    every_record.clear()
    answer = add_text(http, "A different text about another role, which matches nothing.",
                      open_link=SECRET_TRACKER)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["posting_id"], answer.json()["duplicate_by"]) == (first, "url")
    neither_requested_nor_logged(outbound, every_record)


def test_the_observers_see_a_request_and_a_record(outbound, every_record):
    """The control: a request to the link and a record naming it are both seen.

    The request ignores the proxy settings of the environment (``trust_env``
    off), so a proxy in ``ALL_PROXY`` or ``HTTPS_PROXY`` never stands between
    the request and the observer.
    """
    import httpx
    with pytest.raises(httpx.ConnectError), httpx.Client(trust_env=False) as client:
        client.get(SECRET_TRACKER)
    logging.getLogger("jobadvaisor").debug("open link %s", SECRET_TRACKER)
    with pytest.raises(AssertionError):
        neither_requested_nor_logged(outbound, every_record)
    assert outbound and SECRET_TRACKER in logged(every_record)
