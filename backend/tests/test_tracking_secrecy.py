"""No tracking link and no personal destination parameter leaves the server except in the
request to its own tracking host (`206-tracking-link-preview` → Requirement: Tracking link
confidentiality). Markers sit in the query of every tracking link of the fixture and of every
destination. The header reads run over httpx's real transport, through a local proxy that plays
the tracking service, so httpcore's own debug records are captured too. No test here leaves
the machine."""

import functools
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from conftest import FakeStructuredModel, SpacingClock, write_json
from test_alert_mail_model import number_of
from test_alert_runs import fake_add, finished
from test_api_alert_mails import client
from test_guard import THRESHOLDS, StubClassifier
from test_mailbox_checks import KEY, StubRuns, configure, connector, imap, mail, settle
from test_tracking_links import ALL_THREE, DATEN, MAIL, TECHNIK
from test_triage_graph import POLICY_PACK, add_posting

import jobadvaisor.intake.alert_runs as runs_module
from jobadvaisor.intake import alert_mail
from jobadvaisor.intake.alert_runs import AlertRuns, RunEntry
from jobadvaisor.intake.mailbox_checks import MailboxChecks
from jobadvaisor.intake.postings import Intake, PostingNotFoundError
from jobadvaisor.tools.guard import ContentGuard

MARKER = "MARKERQ7"  # in every tracking query (`upn=MARKERQ7-<n>`) and destination query
SECRET_MAIL = MAIL.replace("https://trk.", "http://trk.").replace("TOKEN-", f"{MARKER}-")
TECHNIK_URL = "https://jobs.example.com/stellen/leitung-technik-101"
DATEN_URL = "https://jobs.example.com/stellen/leitung-daten-202"


class TrackingProxy(BaseHTTPRequestHandler):
    """The tracking service behind a forward proxy: a request in absolute form for link 2 or 90
    redirects to its posting with a login token, link 3 to a sign-in page; anything else 404."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        targets = {f"{MARKER}-2": f"{TECHNIK_URL}?sso={MARKER}-sso&utm_source=mail",
                   f"{MARKER}-90": f"{DATEN_URL}?sso={MARKER}-sso",
                   f"{MARKER}-3": f"https://jobs.example.com/signin?next={MARKER}"}
        target = next((url for key, url in targets.items() if self.path.endswith(key)), None)
        self.send_response(302 if target else 404)
        if target:
            self.send_header("Location", target)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture(scope="module")
def proxy():
    server = ThreadingHTTPServer(("127.0.0.1", 0), TrackingProxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def real_transport(proxy, monkeypatch):
    monkeypatch.setattr(alert_mail, "tracking_transport",
                        functools.partial(httpx.HTTPTransport, proxy=proxy))


@pytest.fixture
def debug_log(caplog):
    caplog.set_level(logging.DEBUG)  # the root and every library logger
    return caplog


def no_marker(*texts: str) -> None:
    for text in texts:
        assert MARKER not in text


def model_with(*needles) -> FakeStructuredModel:
    answer = {"postings": [{"link": number_of(SECRET_MAIL, needle), "title": title}
                           for needle, title in needles]}
    return FakeStructuredModel(answer, answer)


PICKS = ALL_THREE + (("Digitalagentur", "Digitalagentur Stelle"),)


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    configure(root)
    write_json(root / "policy-pack.json", POLICY_PACK | {"tracking_hosts": ["trk.example.com"]})
    add_posting(root, "p1", "Engineer 1")
    return root


def files_text(*folders) -> str:
    """Every file under `folders` (the data repository, the state directory) as text."""
    return "\n".join(path.read_text(errors="replace") for folder in folders
                     for path in sorted(folder.rglob("*")) if path.is_file())


def test_the_real_transport_resolves_and_httpcore_stays_quiet(real_transport, tmp_path, root,
                                                              debug_log):
    api = client(tmp_path, root, model=model_with(*ALL_THREE), classifier=StubClassifier())
    entries = api.post("/alert-mails/preview", json={"html": SECRET_MAIL}).json()["entries"]
    assert [e["url"] for e in entries[:2]] == [TECHNIK_URL, DATEN_URL]
    assert not [record for record in debug_log.records if record.name.startswith("httpcore")]


def test_a_pasted_mail_leaves_no_marker_anywhere(real_transport, tmp_path, root, debug_log,
                                                 monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({
        TECHNIK_URL: ("p1", None), DATEN_URL: PostingNotFoundError([])}))
    model = model_with(*PICKS)
    api = client(tmp_path, root, model=model, classifier=StubClassifier())
    answer = api.post("/alert-mails/preview", json={"html": SECRET_MAIL})
    entries = answer.json()["entries"]
    assert [e["resolution_error"] for e in entries] == [None, "not_posting", None, None]
    run = api.post("/alert-mails/runs", json={"entries": [
        {"url": entries[0]["url"], "title": TECHNIK}, {"url": entries[2]["url"], "title": DATEN},
        {"url": f"http://trk.example.com/ls/click?upn={MARKER}-direct", "title": "x"}]})
    run_id = run.json()["run_id"]
    for _ in range(500):
        state = api.get(f"/alert-mails/runs/{run_id}")
        if state.json()["status"] != "running":
            break
    no_marker(answer.text, run.text, state.text, api.get("/unsettled-links").text,
              json.dumps([str(prompt) for prompt in model.prompts]), debug_log.text,
              files_text(root, tmp_path / "state"),
              "\n".join(str(r.exc_info) for r in debug_log.records))
    assert (root / "unsettled-links.json").exists()
    assert list((tmp_path / "state").rglob("alert-mails.jsonl"))  # the record was scanned


def test_a_mailbox_check_leaves_no_marker_in_its_state(real_transport, tmp_path, root,
                                                        debug_log, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({
        DATEN_URL: PostingNotFoundError([])}))
    model = model_with(*PICKS)
    intake = Intake(root, model, ContentGuard(StubClassifier(), THRESHOLDS))
    runs = AlertRuns(intake, SpacingClock().throttle())
    checks = MailboxChecks(intake, runs, record=tmp_path / "state" / "alert-mails.jsonl",
                           password_file=root / "pw", key=KEY,
                           connect=connector(imap(mail(1, html=SECRET_MAIL))))
    state = settle(checks, checks.start())
    assert state["mails"][0]["preview"]["entries"][1]["resolution_error"] == "not_posting"
    run_id = checks.finish(state["check_id"], [RunEntry(DATEN_URL, DATEN)])
    no_marker(json.dumps(state), json.dumps(finished(runs, run_id)), debug_log.text,
              json.dumps([str(prompt) for prompt in model.prompts]),
              files_text(root, tmp_path / "state"))
    assert (root / "unsettled-links.json").exists()


def test_a_transport_error_naming_the_address_leaves_no_marker(tmp_path, root, debug_log,
                                                               monkeypatch):
    """posting-intake → Scenario: Transport failure."""
    def fail(request):
        raise httpx.ConnectError(f"cannot reach {request.url}")

    monkeypatch.setattr(alert_mail, "tracking_transport", lambda: httpx.MockTransport(fail))
    api = client(tmp_path, root, model=model_with(*PICKS), classifier=StubClassifier())
    answer = api.post("/alert-mails/preview", json={"html": SECRET_MAIL})
    assert {e["resolution_error"] for e in answer.json()["entries"][:2]} == {"request_failed"}
    assert "ConnectError" in debug_log.text
    no_marker(answer.text, debug_log.text, files_text(root, tmp_path / "state"))


def test_without_the_quiet_filter_httpcore_would_log_the_destination(proxy, debug_log):
    """The control: the same header read outside `_resolver` puts the token into the log."""
    with httpx.HTTPTransport(proxy=proxy) as transport:
        transport.handle_request(httpx.Request(
            "GET", f"http://trk.example.com/ls/click?upn={MARKER}-2")).close()
    assert MARKER in debug_log.text
