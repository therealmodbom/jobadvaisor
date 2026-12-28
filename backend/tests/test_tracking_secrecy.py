"""No tracking link and no personal destination parameter leaves the server except in the
request to its own tracking host (`206-tracking-link-preview` → Requirement: Tracking link
confidentiality). Markers sit in the query of every tracking link of the fixture and of every
destination. The header reads run over httpx's real transport, through a local proxy that plays
the tracking service, so httpcore's own debug records are captured too. The last section reads a
posting through its login address in the real browser, over the same kind of proxy
(`207-tracking-link-read` design → Regression coverage). No test here leaves the machine."""

import functools
import gc
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import httpx
import pytest
from conftest import FakeStructuredModel, SpacingClock, ToolScriptModel, write_json
from fastapi.testclient import TestClient
from test_alert_mail_model import number_of
from test_alert_runs import fake_add, finished
from test_api_alert_mails import client
from test_guard import THRESHOLDS, StubClassifier
from test_mailbox_checks import KEY, configure, connector, imap, mail, settle
from test_tracking_links import ALL_THREE, DATEN, MAIL, TECHNIK
from test_triage_graph import POLICY_PACK, Harness, add_posting

import jobadvaisor.intake.alert_runs as runs_module
from jobadvaisor.api.app import create_app
from jobadvaisor.data.loader import load
from jobadvaisor.intake import alert_mail
from jobadvaisor.intake.alert_runs import AlertRuns, RunEntry
from jobadvaisor.intake.mailbox_checks import MailboxChecks
from jobadvaisor.intake.postings import Intake, PostingNotFoundError
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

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


# --- the read through a login address (`207-tracking-link-read` design → Regression coverage) -----

LINK = "http://jobs.example.com/stellen/leitung-technik-101"
LOGIN = f"{LINK}?sso={MARKER}-sso&utm_source=mail"
SESSION = f"{LINK}?session={MARKER}-session"  # on the link's host, and the final address
PAGE = (f"<main>{'Wir suchen eine Leitung Technik. ' * 30}</main><img src='/logo'>"
        "<img src='http://cdn.example.org/direct'><img src='/to-cdn'>"
        "<img src='http://trk.example.com/pixel'><img src='/to-trk'>")
FIELDS = {"title": TECHNIK, "company": "Beispiel GmbH", "location_raw": "Musterstadt"}


class ChainProxy(BaseHTTPRequestHandler):
    """The internet behind a forward proxy: the tracking link leads to `LOGIN`, that to `SESSION`,
    and that shows the posting page, which sends its full address as `Referer`. The cleaned link
    shows a sign-in page. With `server.failure` `request`, `SESSION` gets no answer; with
    `browser`, it answers 204, which the browser reports with the address. `requests` records
    `(url, Referer, browser)` of every request, `browser` true for a page the browser opened. The
    browser asks for a tunnel (`CONNECT`) even for http, so a request names its host in `Host`."""

    protocol_version = "HTTP/1.1"  # a tunnel's requests come over the same connection

    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        url = self.path if "://" in self.path else f"http://{self.headers['Host']}{self.path}"
        self.server.requests.append((url, self.headers.get("Referer", ""),
                                     "Upgrade-Insecure-Requests" in self.headers))
        moved = {f"http://trk.example.com/ls/click?upn={MARKER}-2": LOGIN, LOGIN: SESSION,
                 "http://jobs.example.com/to-cdn": "http://cdn.example.org/redirected",
                 "http://jobs.example.com/to-trk": "http://trk.example.com/redirected"}
        failure = self.server.failure if url == SESSION else None
        if failure == "request":
            self.close_connection = True
            return
        page = {SESSION: PAGE, LINK: "<main>Bitte anmelden</main>"}.get(url, "")
        self.send_response(204 if failure else 302 if url in moved else 200)
        if url in moved:
            self.send_header("Location", moved[url])
        self.send_header("Content-Type", "text/html")
        self.send_header("Referrer-Policy", "unsafe-url")
        if not failure:
            self.send_header("Content-Length", str(len(page.encode())))
        self.end_headers()
        if not failure:
            self.wfile.write(page.encode())


@pytest.fixture
def internet(monkeypatch):
    """A running `ChainProxy` that every client of the app uses: the header reads, the plain fetch
    and the browser with its `route.fetch`."""
    from playwright.sync_api import BrowserType

    server = ThreadingHTTPServer(("127.0.0.1", 0), ChainProxy)
    server.requests, server.failure = [], None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address, launch = f"http://127.0.0.1:{server.server_port}", BrowserType.launch
    monkeypatch.setattr(alert_mail, "tracking_transport",
                        functools.partial(httpx.HTTPTransport, proxy=address))
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.setenv(name, address)  # the plain fetch
    monkeypatch.setattr(BrowserType, "launch", lambda self, **options: launch(
        self, proxy={"server": address}, args=["--disable-features=LocalNetworkAccessChecks,"
                                               "BlockInsecurePrivateNetworkRequests"], **options))
    yield server
    server.shutdown()


class RecordingClassifier(StubClassifier):
    """The classifier of the content guard; `texts` holds everything the guard screened."""

    def __init__(self):
        super().__init__()
        self.texts = []

    def classify(self, text):
        self.texts.append(text)
        return super().classify(text)


@pytest.mark.parametrize(("source", "failure"), [
    ("paste", None), ("mailbox", None), ("paste", "request"), ("paste", "browser")])
def test_a_read_through_a_login_address_leaves_no_trace_of_the_chain(
        internet, tmp_path, root, debug_log, capfd, monkeypatch, source, failure):
    """posting-intake → Scenario: No trace of the chain, and Browser failure in a read through a
    login address: from the mail to the stored posting, or to the open link of a failed read. The
    objects that carry the address between the modules show it in no repr either."""
    internet.failure = failure
    pick = {"postings": [{"link": number_of(SECRET_MAIL, "Leitung Technik"), "title": TECHNIK}]}
    model, loop = FakeStructuredModel(pick, FIELDS), ToolScriptModel(plan=[])
    classifier, reprs = RecordingClassifier(), []
    intake = Intake(root, model, ContentGuard(classifier, THRESHOLDS), loop_model=loop)
    runs = AlertRuns(intake, SpacingClock().throttle())
    find, add = alert_mail.find_postings, runs_module.add_from_url

    def found(*args, **options):
        result = find(*args, **options)
        reprs.append(repr(result))
        return result

    def added(*args, **options):
        reprs.append(repr(options))
        return add(*args, **options)
    monkeypatch.setattr(alert_mail, "find_postings", found)
    monkeypatch.setattr(runs_module, "add_from_url", added)

    harness = Harness(tmp_path, root)
    api = TestClient(create_app(Runs(harness.graph, harness.context), intake,
                                frontend=root / "none", alert_runs=runs))
    if source == "paste":
        preview = api.post("/alert-mails/preview", json={"html": SECRET_MAIL}).text
        run_id = api.post("/alert-mails/runs", json={"entries": [
            {"url": LINK, "title": TECHNIK}]}).json()["run_id"]
    else:
        checks = MailboxChecks(intake, runs, record=tmp_path / "state" / "alert-mails.jsonl",
                               password_file=root / "pw", key=KEY,
                               connect=connector(imap(mail(1, html=SECRET_MAIL))))
        check_id = checks.start()
        preview = json.dumps(settle(checks, check_id))
        reprs.append(repr(checks._checks[check_id]))
        run_id = checks.finish(check_id, [RunEntry(LINK, TECHNIK)])
    for _ in range(6000):
        state = api.get(f"/alert-mails/runs/{run_id}")
        if state.json()["status"] != "running":
            break
        time.sleep(0.01)

    entry, = state.json()["entries"]
    if failure:
        assert entry["state"] == "failed"
        assert entry["attempts"][0] == {"step": "login", "url": LINK, "outcome": "browser failed"}
    else:
        assert entry["state"] == "stored", entry
        assert load(root).postings[entry["posting_id"]].urls == [LINK]
        assert any("Wir suchen eine Leitung" in text for text in classifier.texts)
    gc.collect()  # asyncio reports an unread exception when its task is collected
    no_marker(preview, state.text, api.get("/unsettled-links").text,
              api.get("/postings").text, files_text(root, tmp_path / "state"), debug_log.text,
              "".join(capfd.readouterr()), str(model.prompts), loop.seen_text(),
              *classifier.texts, *reprs)

    asked = [(url, browser) for url, _, browser in internet.requests]
    tries = 2 if failure else 1  # a read whose browser fails is tried once more
    assert asked.count((LOGIN, True)) == asked.count((SESSION, True)) == tries
    assert not any(MARKER in url for url, browser in asked
                   if not browser and "trk.example.com" not in url)  # no plain request held it
    assert [url for url, _ in asked if "trk.example.com" in url] == [
        f"http://trk.example.com/ls/click?upn={MARKER}-2"]  # the preview's header read only
    sent = {url: referer for url, referer, _ in internet.requests}
    assert not any(MARKER in referer for url, referer in sent.items()
                   if urlsplit(url).hostname != "jobs.example.com")
    if failure:  # the control: the plain fetch of the fallback does come through the proxy
        assert (LINK, False) in asked
    else:  # the control: the page does send its address, and does load from elsewhere
        assert sent["http://jobs.example.com/logo"] == SESSION
        assert {"http://cdn.example.org/direct", "http://cdn.example.org/redirected"} <= set(sent)
