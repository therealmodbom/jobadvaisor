"""`/alert-mails` endpoints
(`openspec/changes/archive/2026-11-16-alert-mail-intake/design.md` → API)."""

import re
import threading
import time
from pathlib import Path

import httpx
import pytest
from conftest import FakeStructuredModel, ScriptedModel, write_json
from fastapi.testclient import TestClient
from test_alert_mail import fixture
from test_alert_mail_model import Broken, FlagAll, number_of
from test_guard import THRESHOLDS, StubClassifier
from test_triage_graph import POLICY_PACK, Harness, add_posting

import jobadvaisor.api.app as app_module
import jobadvaisor.intake.alert_runs as runs_module
from jobadvaisor.api.app import create_app
from jobadvaisor.intake import alert_mail
from jobadvaisor.intake.alert_runs import PastedLogins, RunEntry
from jobadvaisor.intake.duplicates import Duplicate, normalize_url
from jobadvaisor.intake.postings import Intake, PostingNotFoundError
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

DOCS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}  # FastAPI's own pages


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    add_posting(root, "p1", "Engineer 1")
    return root


def client(tmp_path, root, model=None, classifier=None) -> TestClient:
    harness = Harness(tmp_path, root)
    guard = ContentGuard(classifier, THRESHOLDS if classifier else {})
    intake = Intake(root, model or FakeStructuredModel(), guard)
    return TestClient(create_app(Runs(harness.graph, harness.context), intake,
                                 frontend=root / "no-frontend-build"),
                      raise_server_exceptions=False)


def store_linkedin_job(root):
    path = root / "postings" / "p1.json"
    path.write_text(path.read_text().replace(
        '"source_type"', '"urls": ["https://www.linkedin.com/jobs/view/4100000101"], '
        '"source_type"', 1))


def test_preview_of_a_rule_mail_marks_a_stored_posting(tmp_path, root):
    store_linkedin_job(root)
    answer = client(tmp_path, root).post("/alert-mails/preview", json={
        "html": fixture("linkedin-digest.html"), "text": ""})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["entries"][0]["duplicate"] == {"posting_id": "p1", "title": "Engineer 1"}
    assert len(body["entries"]) == 6 and body["read_by"] == ["linkedin"]
    assert body["unread_hosts"] == [] and body["screening"] is False
    assert set(body) == {"entries", "read_by", "unread_hosts", "held", "model_skipped",
                         "screening", "truncated"}
    assert (tmp_path / "state").exists()


def test_preview_names_unread_hosts(tmp_path, root):
    html = fixture("linkedin-digest.html") + fixture("unknown-jobid.html")
    body = client(tmp_path, root).post("/alert-mails/preview", json={"html": html}).json()
    assert {"host": "jobs.example.net", "links": 4} in body["unread_hosts"]


def test_preview_held_by_a_flagging_classifier(tmp_path, root):
    body = client(tmp_path, root, classifier=FlagAll()).post("/alert-mails/preview", json={
        "html": fixture("injection.html")}).json()
    assert body["held"] is True and body["entries"] == [] and body["screening"] is True


def test_preview_without_a_classifier_skips_the_model(tmp_path, root):
    body = client(tmp_path, root).post("/alert-mails/preview", json={
        "html": fixture("unknown-jobid.html")}).json()
    assert body["model_skipped"] == "screening off" and body["entries"] == []


def test_preview_with_a_failing_classifier_is_502(tmp_path, root):
    answer = client(tmp_path, root, classifier=Broken()).post("/alert-mails/preview", json={
        "html": fixture("unknown-jobid.html")})
    assert answer.status_code == 502 and answer.json()["error"] == "screening failed"


def test_preview_with_a_failing_model_is_502(tmp_path, root):
    class Failing:
        def with_structured_output(self, schema):
            raise RuntimeError("provider down")

    answer = client(tmp_path, root, Failing(), StubClassifier()).post(
        "/alert-mails/preview", json={"html": fixture("unknown-jobid.html")})
    assert answer.status_code == 502 and answer.json()["error"] == "finder failed"


def test_preview_through_the_model(tmp_path, root):
    html = fixture("unknown-jobid.html")
    model = FakeStructuredModel({"postings": [
        {"link": number_of(html, "Produktmanager"), "title": "Produktmanager (f/m/d)"}]})
    body = client(tmp_path, root, model, StubClassifier()).post(
        "/alert-mails/preview", json={"html": html}).json()
    assert body["read_by"] == ["model"] and [e["url"] for e in body["entries"]] == [
        "https://jobs.example.net/de_DE/externaljobs/JobDetail?jobId=700001"]


@pytest.mark.parametrize("body", [
    {"html": None, "text": "  "}, {"html": "", "text": ""}, {"text": "x" * 2_000_001},
    {"html": "x" * 2_000_001, "text": ""}, {"html": 5, "text": ""}])
def test_preview_rejects_empty_and_oversized_input(tmp_path, root, body):
    answer = client(tmp_path, root).post("/alert-mails/preview", json=body)
    assert answer.status_code == 422 and answer.json()["error"] == "invalid request"


@pytest.mark.parametrize("html", ["", "   "])
def test_a_blank_html_part_falls_back_to_the_text(tmp_path, root, html):
    text = "Senior Dev\nhttps://www.linkedin.com/jobs/view/4100000123"
    answer = client(tmp_path, root).post("/alert-mails/preview", json={"html": html, "text": text})
    assert [e["url"] for e in answer.json()["entries"]] == [
        "https://www.linkedin.com/jobs/view/4100000123"]


def fake_add(outcomes):
    def add(intake, url, *, allow_text_duplicate=False, login=None):
        posting_id, reason = outcomes[url]
        if reason == "text" and allow_text_duplicate:
            return "neu", None, None, []
        return posting_id, None, reason and Duplicate(
            posting_id, reason, 100 if reason == "text" else None), []
    return add


def settled(http: TestClient, run_id: str) -> dict:
    deadline = time.monotonic() + 10
    while (state := http.get(f"/alert-mails/runs/{run_id}").json())["status"] == "running":
        assert time.monotonic() < deadline, "run never settled"
        time.sleep(0.02)
    return state


A, B = "https://jobs.example.org/stelle/1", "https://jobs.example.org/stelle/2"


def test_a_run_is_started_and_polled_to_done(tmp_path, root, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({A: ("a", None), B: ("p1", "url")}))
    http = client(tmp_path, root)
    answer = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"},
                                                              {"url": B, "title": "B"}]})
    assert answer.status_code == 202
    state = settled(http, answer.json()["run_id"])
    assert state["status"] == "done" and state["done"] == state["total"] == 2
    assert [(e["state"], e.get("duplicate_by"), e.get("similarity"))
            for e in state["entries"]] == [("stored", None, None), ("duplicate", "url", None)]


def test_force_stores_a_text_duplicate_and_defaults_to_false(tmp_path, root, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({A: ("p1", "text")}))
    http = client(tmp_path, root)
    plain = settled(http, http.post("/alert-mails/runs", json={
        "entries": [{"url": A, "title": "A"}]}).json()["run_id"])
    forced = settled(http, http.post("/alert-mails/runs", json={
        "entries": [{"url": A, "title": "A", "force": True}]}).json()["run_id"])
    assert (plain["entries"][0]["duplicate_by"], plain["entries"][0]["similarity"]) == (
        "text", 100)
    assert (forced["entries"][0]["state"], forced["entries"][0]["posting_id"]) == ("stored", "neu")


def test_a_second_run_is_409_naming_the_first(tmp_path, root, monkeypatch):
    import threading
    release = threading.Event()

    def held(intake, url, *, allow_text_duplicate=False, login=None):
        release.wait(30)
        return "a", None, None, []
    monkeypatch.setattr(runs_module, "add_from_url", held)
    http = client(tmp_path, root)
    first = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]})
    second = http.post("/alert-mails/runs", json={"entries": [{"url": B, "title": "B"}]})
    release.set()
    assert second.status_code == 409
    assert second.json()["error"] == "alert run in progress"
    assert second.json()["run_id"] == first.json()["run_id"]


def test_an_unknown_run_is_404(tmp_path, root):
    assert client(tmp_path, root).get("/alert-mails/runs/nope").status_code == 404


def test_a_cancel_is_202_while_running_and_the_run_ends_cancelled(tmp_path, root, monkeypatch):
    import threading
    entered, release = threading.Event(), threading.Event()

    def held(intake, url, *, allow_text_duplicate=False, login=None):
        entered.set()
        release.wait(30)
        return "a", None, None, []
    monkeypatch.setattr(runs_module, "add_from_url", held)
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [
        {"url": A, "title": "A"}, {"url": B, "title": "B"}]}).json()["run_id"]
    assert entered.wait(10)
    answer = http.post(f"/alert-mails/runs/{run_id}/cancel")
    assert answer.status_code == 202 and answer.json() == {"run_id": run_id}
    assert http.get(f"/alert-mails/runs/{run_id}").json()["cancel_requested"] is True
    release.set()
    state = settled(http, run_id)
    assert (state["status"], state["done"], state["total"]) == ("cancelled", 1, 2)
    assert [e["state"] for e in state["entries"]] == ["stored", "waiting"]


def test_a_cancel_of_an_ended_run_is_409_and_of_an_unknown_run_404(tmp_path, root, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({A: ("a", None)}))
    http = client(tmp_path, root)
    run_id = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]}
                       ).json()["run_id"]
    settled(http, run_id)
    ended = http.post(f"/alert-mails/runs/{run_id}/cancel")
    assert ended.status_code == 409 and ended.json()["error"] == "run not running"
    unknown = http.post("/alert-mails/runs/nope/cancel")
    assert unknown.status_code == 404 and unknown.json()["error"] == "not found"


def test_a_raw_link_is_cleaned_on_start(tmp_path, root, monkeypatch):
    seen = []

    def add(intake, url, *, allow_text_duplicate=False, login=None):
        seen.append(url)
        return "a", None, None, []
    monkeypatch.setattr(runs_module, "add_from_url", add)
    http = client(tmp_path, root)
    raw = "https://www.linkedin.com/comm/jobs/view/4100000101/?otpToken=TOKEN-7&trk=TOKEN-4"
    state = settled(http, http.post("/alert-mails/runs", json={
        "entries": [{"url": raw, "title": "A"}]}).json()["run_id"])
    assert seen == ["https://www.linkedin.com/jobs/view/4100000101"]
    assert state["entries"][0]["url"] == "https://www.linkedin.com/jobs/view/4100000101"


@pytest.mark.parametrize("body", [
    {"entries": []}, {"entries": [{"url": "ftp://x.example.com/1", "title": "A"}]},
    {"entries": [{"url": "http://127.1/job/1", "title": "A"}]},
    {"entries": [{"url": "http://169.254.169.254/latest", "title": "A"}]},
    {"entries": [{"url": A, "title": "A"}] * 1001}, {"entries": [{"url": A, "force": "yes"}]}])
def test_a_run_rejects_invalid_entries(tmp_path, root, body):
    answer = client(tmp_path, root).post("/alert-mails/runs", json=body)
    assert answer.status_code == 422 and answer.json()["error"] == "invalid request"


# --- the login addresses of a pasted preview (`207-tracking-link-read` design → D2) ---------------

TECHNIK_LINK = "https://jobs.example.com/stellen/leitung-technik-101"
DATEN_LINK = "https://jobs.example.com/stellen/leitung-daten-202"
TECHNIK_LOGIN, DATEN_LOGIN = f"{TECHNIK_LINK}?sso=MARKERQ7-A", f"{DATEN_LINK}?sso=MARKERQ7-B"
TRACKED = fixture("unknown-redirect.html")


def pick(needle: str) -> dict:
    """The model's answer with the one posting of `TRACKED` whose link text holds `needle`."""
    return {"postings": [{"link": number_of(TRACKED, needle), "title": needle}]}


@pytest.fixture
def pasted(root, monkeypatch) -> PastedLogins:
    """The `PastedLogins` the app under test keeps. The two job links of `TRACKED` redirect to
    their postings with a login marker."""
    from test_tracking_links import Tracker, trk  # that module imports this one

    write_json(root / "policy-pack.json", POLICY_PACK | {"tracking_hosts": ["trk.example.com"]})
    tracker = Tracker({trk(2): (302, TECHNIK_LOGIN), trk(90): (302, DATEN_LOGIN)})
    monkeypatch.setattr(alert_mail, "tracking_transport", lambda: httpx.MockTransport(tracker))
    holder = PastedLogins()
    monkeypatch.setattr(app_module, "PastedLogins", lambda: holder)
    return holder


def no_marker(tmp_path, pasted, *answers) -> None:
    """No login marker in the answers, the record of the previews or the holder's repr."""
    record, = (tmp_path / "state").rglob("alert-mails.jsonl")
    for text in (*(answer.text for answer in answers), record.read_text(), repr(pasted)):
        assert "MARKERQ7" not in text


def test_a_pasted_preview_keeps_its_login_addresses_in_memory_only(tmp_path, root, pasted):
    """posting-intake → Scenario: Pasted mail with tracking links."""
    http = client(tmp_path, root, FakeStructuredModel(pick("Leitung Technik")), StubClassifier())
    answer = http.post("/alert-mails/preview", json={"html": TRACKED})
    assert [e["url"] for e in answer.json()["entries"]] == [TECHNIK_LINK]
    assert pasted._logins == {normalize_url(TECHNIK_LINK): TECHNIK_LOGIN}
    assert repr(pasted) == "PastedLogins(1 held)"
    no_marker(tmp_path, pasted, answer)


@pytest.mark.parametrize(("second", "held"), [
    ({"html": TRACKED}, {normalize_url(DATEN_LINK): DATEN_LOGIN}),
    ({"html": fixture("linkedin-digest.html")}, {})])  # a mail without a tracking link
def test_a_second_pasted_preview_replaces_the_addresses_of_the_first(
        tmp_path, root, pasted, second, held):
    model = FakeStructuredModel(pick("Leitung Technik"), pick("Leitung Daten"))
    http = client(tmp_path, root, model, StubClassifier())
    first = http.post("/alert-mails/preview", json={"html": TRACKED})
    assert list(pasted._logins.values()) == [TECHNIK_LOGIN]
    answer = http.post("/alert-mails/preview", json=second)
    assert answer.status_code == 200 and pasted._logins == held
    no_marker(tmp_path, pasted, first, answer)


def test_a_failed_pasted_preview_drops_the_addresses_of_the_previous_one(tmp_path, root, pasted):
    """posting-intake → Scenario: Failed pasted preview."""
    http = client(tmp_path, root, FakeStructuredModel(pick("Leitung Technik")), StubClassifier())
    first = http.post("/alert-mails/preview", json={"html": TRACKED})
    assert list(pasted._logins.values()) == [TECHNIK_LOGIN]
    failed = http.post("/alert-mails/preview", json={"html": TRACKED})  # the model has no answer
    assert failed.status_code == 502 and pasted._logins == {}
    no_marker(tmp_path, pasted, first, failed)


def test_an_older_preview_that_ends_after_a_newer_one_keeps_no_address(tmp_path, root, pasted):
    """posting-intake → Scenario: Overlapping pasted previews."""
    entered = {name: threading.Event() for name in ("ERSTE", "ZWEITE")}
    release = {name: threading.Event() for name in entered}

    def scripted(schema, prompt):
        name = next(name for name in entered if name in prompt)
        entered[name].set()
        assert release[name].wait(10), "the test never released the preview"
        return pick("Leitung Technik" if name == "ERSTE" else "Leitung Daten")

    http = client(tmp_path, root, ScriptedModel(scripted), StubClassifier())
    answers = {}

    def paste(name):
        answers[name] = http.post("/alert-mails/preview", json={"html": f"{TRACKED}<p>{name}</p>"})

    threads = {name: threading.Thread(target=paste, args=(name,)) for name in entered}
    for name in ("ERSTE", "ZWEITE"):
        threads[name].start()
        assert entered[name].wait(10)
    for name in ("ZWEITE", "ERSTE"):
        release[name].set()
        threads[name].join(10)
    assert [answers[name].json()["entries"][0]["url"] for name in entered] == [
        TECHNIK_LINK, DATEN_LINK]
    assert pasted._logins == {normalize_url(DATEN_LINK): DATEN_LOGIN}
    no_marker(tmp_path, pasted, *answers.values())


def test_take_removes_and_returns_the_addresses_of_the_entries_only():
    pasted = PastedLogins()
    pasted.replace(pasted.begin(), {normalize_url(TECHNIK_LINK): TECHNIK_LOGIN,
                                    normalize_url(DATEN_LINK): DATEN_LOGIN})
    chosen = [RunEntry(f"{TECHNIK_LINK}/", "A"), RunEntry(A, "B"),
              RunEntry(DATEN_LINK, "C", tracking=True)]  # a refused entry gets no address
    assert pasted.take(chosen) == {normalize_url(TECHNIK_LINK): TECHNIK_LOGIN}
    assert pasted.take(chosen) == {}
    assert pasted._logins == {normalize_url(DATEN_LINK): DATEN_LOGIN}
    assert "MARKERQ7" not in repr(pasted)


def previewed(tmp_path, root, monkeypatch, *outcomes):
    """The app after a pasted preview of the Technik posting, and the login address each entry of
    its runs got. Each entry ends with the next of `outcomes`: `(posting ID, duplicate reason)` or
    an exception."""
    ended, got = iter(outcomes), []

    def add(intake, url, *, allow_text_duplicate=False, login=None):
        got.append((url, login and login.address))
        outcome = next(ended)
        if isinstance(outcome, Exception):
            raise outcome
        posting_id, reason = outcome
        return posting_id, None, reason and Duplicate(posting_id, reason, 100), []
    monkeypatch.setattr(runs_module, "add_from_url", add)
    http = client(tmp_path, root, FakeStructuredModel(pick("Leitung Technik")), StubClassifier())
    assert http.post("/alert-mails/preview", json={"html": TRACKED}).status_code == 200
    return http, got


def run_of(http, link: str = TECHNIK_LINK, **body) -> dict:
    """The final state of a run of `link`, which shows no login address."""
    answer = http.post("/alert-mails/runs", json={"entries": [{"url": link, "title": "A"} | body]})
    state = settled(http, answer.json()["run_id"])
    assert "MARKERQ7" not in str(state) + http.get("/unsettled-links").text
    return state["entries"][0]


def test_a_retry_of_an_entry_that_was_read_reads_the_cleaned_link(
        tmp_path, root, pasted, monkeypatch):
    """posting-intake → Scenario: Retry from „Offene Links“."""
    http, got = previewed(tmp_path, root, monkeypatch, PostingNotFoundError([]), ("a", None))
    assert run_of(http)["state"] == "failed" and pasted._logins == {}
    row, = http.get("/unsettled-links").json()["links"]
    assert run_of(http, row["url"])["state"] == "stored"
    assert got == [(TECHNIK_LINK, TECHNIK_LOGIN), (TECHNIK_LINK, None)]


def test_a_retry_before_the_first_run_reads_through_the_held_login_address(
        tmp_path, root, pasted, monkeypatch):
    """posting-intake → Scenario: Retry before the first run. The link has a row from before."""
    at = "2026-12-01T09:00:00Z"
    write_json(root / "unsettled-links.json", {"schema_version": "1", "links": [
        {"url": TECHNIK_LINK, "title": "A", "source": "mailbox", "state": "unread", "tries": 1,
         "added_at": at}]})
    http, got = previewed(tmp_path, root, monkeypatch, ("a", None))
    assert run_of(http)["state"] == "stored" and got == [(TECHNIK_LINK, TECHNIK_LOGIN)]


def test_a_text_duplicate_stored_anyway_reads_the_cleaned_link(
        tmp_path, root, pasted, monkeypatch):
    """posting-intake → Scenario: Text duplicate stored anyway."""
    http, got = previewed(tmp_path, root, monkeypatch, ("p1", "text"), ("neu", None))
    assert run_of(http)["duplicate_by"] == "text"
    assert run_of(http, force=True)["state"] == "stored"
    assert got == [(TECHNIK_LINK, TECHNIK_LOGIN), (TECHNIK_LINK, None)]


def test_a_run_after_a_restart_reads_the_cleaned_link(tmp_path, root, pasted, monkeypatch):
    """posting-intake → Scenario: Restart, a new app over the same data. The tests above show that
    the app of the preview passes the address."""
    _, got = previewed(tmp_path, root, monkeypatch, ("a", None))
    assert pasted._logins
    monkeypatch.setattr(app_module, "PastedLogins", PastedLogins)  # not the fixture's shared one
    assert run_of(client(tmp_path, root))["state"] == "stored" and got == [(TECHNIK_LINK, None)]


def test_a_refused_run_leaves_the_login_addresses_with_the_preview(
        tmp_path, root, pasted, monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def held(intake, url, *, allow_text_duplicate=False, login=None):
        entered.set()
        release.wait(30)
        return "a", None, None, []
    http, _ = previewed(tmp_path, root, monkeypatch)
    monkeypatch.setattr(runs_module, "add_from_url", held)
    running = http.post("/alert-mails/runs", json={"entries": [{"url": A, "title": "A"}]})
    assert entered.wait(10)
    refused = http.post("/alert-mails/runs", json={"entries": [{"url": TECHNIK_LINK}]})
    release.set()
    settled(http, running.json()["run_id"])
    assert refused.status_code == 409
    assert pasted._logins == {normalize_url(TECHNIK_LINK): TECHNIK_LOGIN}


def test_the_dev_proxy_forwards_every_route_of_the_api(tmp_path, root):
    """`npm run dev` serves the pages itself and forwards only the prefixes in vite.config.ts'
    `API_ROUTES`; a prefix missing there answers 404 in dev while the built app (served by the
    backend) works, which no browser test against the build can see."""
    config = (Path(__file__).parents[2] / "frontend" / "vite.config.ts").read_text()
    routes = re.search(r"API_ROUTES = \[(.*?)\]", config).group(1)
    forwarded = set(re.findall(r"'(/[^']+)'", routes))
    served = {"/" + route.path.split("/")[1] for route in client(tmp_path, root).app.routes
              if route.path.count("/") and route.path not in DOCS}
    assert served - forwarded == set()
