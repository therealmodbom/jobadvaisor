"""Alert runs never request a listed tracking host (`206-tracking-link-preview` design → Runs):
a new submission of a tracking address ends failed without a fetch, a row or its address in
the run; a retried old row records a failed try; the fetch guards refuse such a host on every
hop of a run's intake."""

import json
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from conftest import FakeStructuredModel, SpacingClock, write_json
from test_alert_runs import fake_add, finished
from test_api_alert_mails import client
from test_triage_graph import POLICY_PACK, add_posting

import jobadvaisor.intake.alert_runs as runs_module
from jobadvaisor.data.models import ClosedRule, UnsettledLink, UnsettledLinks
from jobadvaisor.data.writer import read_unsettled_links, update_unsettled_links
from jobadvaisor.intake.alert_runs import AlertRuns
from jobadvaisor.intake.company_facts import fetch_page
from jobadvaisor.intake.duplicates import normalize_url
from jobadvaisor.intake.fetch import (
    CLOSED_REDIRECT,
    FetchError,
    closed_rules,
    download_plain,
    download_rendered,
    excluded,
    excluded_hosts,
    route_action,
)
from jobadvaisor.intake.ladder import read_through_login
from jobadvaisor.tools.guard import ContentGuard

LISTED = "https://trk.example.com/ls/click?upn=MARKER-RUN"
OLD_ROW = "https://trk.example.com/ls/click"
JOB = "https://jobs.example.org/stelle/1"


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK | {"tracking_hosts": ["trk.example.com"]})
    add_posting(root, "p1", "Engineer 1")
    return root


def run_to_end(api, entries) -> dict:
    answer = api.post("/alert-mails/runs", json={"entries": entries})
    assert answer.status_code == 202, answer.text
    run_id = answer.json()["run_id"]
    for _ in range(500):
        state = api.get(f"/alert-mails/runs/{run_id}").json()
        if state["status"] != "running":
            return state
    raise AssertionError("run did not finish")


def test_a_new_tracking_submission_fails_without_a_fetch_a_row_or_its_address(
        tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Direct tracking submission."""
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({JOB: ("p1", None)}, seen))
    api = client(tmp_path, root)
    state = run_to_end(api, [{"url": LISTED, "title": "Leitung"}, {"url": JOB, "title": "Job"}])
    assert state["entries"][0] == {"url": "", "title": "Tracking-Link", "state": "failed",
                                   "reason": "tracking host"}
    assert state["entries"][1]["state"] == "stored" and state["done"] == 2
    assert [url for url, _, _ in seen] == [JOB]
    assert "trk.example.com" not in json.dumps(state)
    assert [row.url for row in read_unsettled_links(root).links] == []


def test_two_submissions_of_one_tracking_address_both_fail(tmp_path, root, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({}))
    state = run_to_end(client(tmp_path, root), [{"url": LISTED}, {"url": LISTED + "-2"}])
    assert [entry["state"] for entry in state["entries"]] == ["failed", "failed"]
    assert all(entry["url"] == "" for entry in state["entries"])


def test_a_retried_old_row_records_a_failed_try_without_contacting_the_host(
        tmp_path, root, monkeypatch):
    """posting-intake → Scenario: Old open link."""
    update_unsettled_links(root, lambda current: UnsettledLinks(schema_version="1", links=[
        UnsettledLink(url=OLD_ROW, title="Alt", source="mailbox", state="unread", tries=2,
                      added_at=datetime(2026, 11, 20, tzinfo=UTC))]))
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({}, seen))
    state = run_to_end(client(tmp_path, root), [{"url": OLD_ROW, "title": "Alt"}])
    assert state["entries"][0]["state"] == "failed"
    assert state["entries"][0]["reason"] == "tracking host" and seen == []
    row = read_unsettled_links(root).links[0]
    assert (row.url, row.tries, row.state, row.reason) == (OLD_ROW, 3, "unread", "tracking host")


def test_an_entry_listed_after_the_start_fails_in_the_worker(tmp_path, root, monkeypatch):
    """The worker reads the current list before each entry."""
    write_json(root / "policy-pack.json", POLICY_PACK)
    seen = []
    monkeypatch.setattr(runs_module, "add_from_url", fake_add({}, seen))
    entry = runs_module.RunEntry("https://click.example.org/job/1", "A")
    write_json(root / "policy-pack.json", POLICY_PACK | {"tracking_hosts": ["click.example.org"]})
    assert runs_module.add_entry(runs_module.Intake(root, None, None), entry) == {
        "state": "failed", "reason": "tracking host"}
    assert seen == []


def test_the_single_link_intake_is_not_refused(tmp_path, root, monkeypatch):
    calls = []

    def add(intake, url, *args, **options):
        calls.append((url, excluded_hosts.get()))
        raise ValueError("stop here")

    monkeypatch.setattr("jobadvaisor.api.app.add_from_url", add)
    client(tmp_path, root).post("/postings", data={"url": OLD_ROW})
    assert calls == [(OLD_ROW, ())]


def test_a_redirect_to_an_excluded_host_is_not_sent():
    sent = []

    def answer(request):
        sent.append(str(request.url))
        return httpx.Response(302, headers={"Location": LISTED})

    http = httpx.Client(transport=httpx.MockTransport(answer), follow_redirects=True)
    token = excluded_hosts.set(("trk.example.com",))
    try:
        with pytest.raises(FetchError, match="tracking host"):
            download_plain(JOB, http, retry=False)
        with pytest.raises(FetchError, match="tracking host"):
            download_plain(LISTED, http, retry=False)
    finally:
        excluded_hosts.reset(token)
    assert sent == [JOB]


def test_the_browser_refuses_an_excluded_host(closed_site):
    token = excluded_hosts.set(("127.0.0.1",))
    try:
        with pytest.raises(FetchError, match="tracking host"):
            download_rendered(f"{closed_site.url}/open")
    finally:
        excluded_hosts.reset(token)
    assert closed_site.hits == []


def test_a_host_written_with_a_trailing_dot_is_still_excluded():
    """Review finding: `trk.example.com.` names the same host as `trk.example.com`."""
    assert excluded("https://trk.example.com./next?upn=x", ("trk.example.com",))
    assert excluded("https://sub.trk.example.com./x", ("trk.example.com",))
    assert runs_module.tracking_entry("https://trk.example.com./ls", "t", False,
                                      ["trk.example.com"]).tracking


def test_a_company_facts_lookup_does_not_reach_an_excluded_host():
    """Review finding: the lookup's own client is guarded like the posting fetch."""
    sent = []

    def handler(request):
        sent.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://trk.example.com/ls/click"})

    token = excluded_hosts.set(("trk.example.com",))
    try:
        with pytest.raises(FetchError, match="tracking host"):
            fetch_page("https://firma.example.com/about",
                       httpx.Client(transport=httpx.MockTransport(handler),
                                    follow_redirects=True))
        with pytest.raises(FetchError, match="tracking host"):
            fetch_page("https://trk.example.com/x",
                       httpx.Client(transport=httpx.MockTransport(handler)))
    finally:
        excluded_hosts.reset(token)
    assert sent == ["https://firma.example.com/about"]


TRK, POSTING = "https://trk.example.com/frame", "https://jobs.example.com/stellen/1"


@pytest.mark.parametrize(("url", "navigation", "main_frame", "action"), [
    (TRK, True, False, "abort"),  # an iframe: a navigation request, but not the page's own
    (TRK, False, False, "abort"),  # an image, a script, a beacon
    (POSTING, True, False, "continue"),
    (POSTING, False, False, "continue"),
    (TRK, True, True, "navigate"),  # the page's own navigation: `blocked` refuses it
    (POSTING, True, True, "navigate"),
])
def test_the_browser_route_aborts_every_frame_and_subresource_on_an_excluded_host(
        url, navigation, main_frame, action):
    """Review finding: a subframe navigation reached the excluded host."""
    assert route_action(url, navigation, main_frame, ("trk.example.com",)) == action


class RedirectingSite(BaseHTTPRequestHandler):
    """A page on 127.0.0.1 whose image, frame and script fetch each redirect to `localhost` (the
    stand-in for a listed tracking host), one image over two hops, one popup too; one more
    image, a second popup, a WebSocket and a service worker's fetch go to `localhost` directly.
    `hits` records each `/track-*` path that reached `localhost`. Two script POSTs redirect on
    127.0.0.1 with 303 and 307, and two script fetches with an `Authorization` header redirect
    to the same origin and to the `other` port; `posts` records the method, body and
    `Authorization` value that reached each `/after-*` target."""

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        tracker = f"http://localhost:{self.server.server_port}"
        if self.path == "/page":
            post = '{method: "POST", body: "form-body"}'
            auth = '{headers: {Authorization: "Bearer x"}}'
            self._send(200, body=(
                f'<script>fetch("{base}/auth-same", {auth}); fetch("{base}/auth-other", {auth})'
                f'</script>'
                f'<p>Stelle</p><img src="{tracker}/track-direct">'
                f'<img src="{base}/r-img"><iframe src="{base}/r-frame"></iframe>'
                f'<img src="{base}/hop-img"><script>fetch("{base}/r-fetch");'
                f'fetch("{base}/post-303", {post}); fetch("{base}/post-307", {post});'
                f'new WebSocket("ws://localhost:{self.server.server_port}/track-ws");'
                f'navigator.serviceWorker.register("/sw.js"); window.open("{base}/r-popup");'
                f'window.open("{tracker}/track-popup-direct"); fetch("{base}/slow")</script>'))
        elif self.path == "/slow":  # the page's network-idle wait covers no popup: hold it open
            time.sleep(1)
            self._send(200)
        elif self.path == "/sw.js":
            self._send(200, body=f'fetch("{tracker}/track-sw")', type="text/javascript")
        elif self.path == "/auth-same":
            self._send(302, location="/after-auth-same")
        elif self.path == "/auth-other":
            self._send(302, location=f"http://127.0.0.1:{self.server.other}/after-auth-other")
        elif self.path == "/hop-img":  # unlisted -> unlisted -> listed
            self._send(302, location=f"{base}/r-hop")
        elif self.path.startswith("/r-"):
            self._send(302, location=f"{tracker}/track-{self.path[3:]}")
        else:
            if self.path.startswith("/track-") and self.headers["Host"].startswith("localhost"):
                self.server.hits.append(self.path)
            self._record_post("GET")
            self._send(200)

    def do_POST(self):
        if self.path.startswith("/post-"):
            status = int(self.path[6:])
            self.rfile.read(int(self.headers["Content-Length"]))
            self._send(status, location=f"/after-{status}")
        else:
            self._record_post("POST")
            self._send(200)

    def _record_post(self, method):
        if self.path.startswith("/after-"):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            self.server.posts.append((self.path, method, body,
                                      self.headers.get("Authorization", "")))

    def _send(self, status, location=None, body="", type="text/html"):
        self.send_response(status)
        self.send_header("Content-Type", type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


def test_a_redirected_frame_subresource_or_fetch_never_reaches_an_excluded_host(monkeypatch):
    """Review findings: Chromium follows a subresource's server redirect without routing its
    target, so a redirect to an excluded host reached it; a popup, a service worker and a
    WebSocket passed no route either; a redirect keeps the browser's rules for the method and
    for an `Authorization` header."""
    from playwright.sync_api import BrowserType

    launch = BrowserType.launch
    # test browser only: a page fulfilled by the route counts as public, and Chromium's
    # local-network checks would otherwise block every loopback subresource of it
    monkeypatch.setattr(BrowserType, "launch", lambda self, **options: launch(
        self, args=["--disable-features=LocalNetworkAccessChecks,"
                    "BlockInsecurePrivateNetworkRequests"], **options))
    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectingSite)
    other = ThreadingHTTPServer(("127.0.0.1", 0), RedirectingSite)  # another origin, not listed
    server.hits, server.posts, server.other = [], [], other.server_port
    other.hits, other.posts = server.hits, server.posts
    for each in (server, other):
        threading.Thread(target=each.serve_forever, daemon=True).start()
    redirected = ["/track-direct", "/track-fetch", "/track-frame", "/track-hop", "/track-img",
                  "/track-popup", "/track-popup-direct", "/track-ws"]
    # the browser's rules: a 303 turns a POST into a GET without body, a 307 keeps both, and a
    # redirect to another origin drops the `Authorization` header
    posts = [("/after-303", "GET", "", ""), ("/after-307", "POST", "form-body", ""),
             ("/after-auth-other", "GET", "", ""), ("/after-auth-same", "GET", "", "Bearer x")]

    def render(hosts):
        server.hits.clear()
        server.posts.clear()
        token = excluded_hosts.set(hosts)
        try:
            _, html = download_rendered(f"http://127.0.0.1:{server.server_port}/page")
        finally:
            excluded_hosts.reset(token)
        assert "Stelle" in html
        assert sorted(server.posts) == posts
        return sorted(server.hits)

    try:
        assert render(()) == sorted([*redirected, "/track-sw"])  # the control: it can fail
        # an unlisted chain is still followed; with hosts listed no service worker starts
        assert render(("trk.example.com",)) == redirected
        assert render(("localhost",)) == []
    finally:
        server.shutdown()
        other.shutdown()


# --- the read through a login address (`207-tracking-link-read` design → D4, D5) ------------------


class LoginSite(BaseHTTPRequestHandler):
    """A posting page on 127.0.0.1 that sends its full address as `Referer` to every host
    (`unsafe-url`). It loads resources from `localhost`, the stand-in for another host: directly,
    through a redirect of 127.0.0.1, in a frame, in a popup and by a service worker. `/leave` goes
    to `localhost` by script. A posting address with `login=` in its query redirects to the same
    path with a session parameter. Every page of 127.0.0.1 sets a session cookie. `requests`
    records `(host, path, Referer, Cookie)` of each request. `/page` shows `server.page`, sent with
    the referrer policy `server.policy`. `/sync-<x>` redirects to `/synced-<x>` of `localhost` with
    its own query. A `/doc` page sends its `document.referrer` to `localhost` as
    `/report/<referrer>`. `server.extra` holds further headers of `/page`. `/relay` answers 307 to
    `/collect` of `localhost`. `/page` with `login=` in its query redirects to itself with a
    session parameter, with `drop=` it gives no answer, with `gone=<status>` that status and
    with `slow=` after 1.5 s. `sent`
    records `(host, method, path, text)` of each request, with
    its address, headers and body as the text."""

    def do_POST(self):
        self.do_GET()

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        host = self.headers["Host"].split(":")[0]
        path = self.path.split("?")[0]
        self.server.requests.append((host, path, self.headers.get("Referer", ""),
                                     self.headers.get("Cookie", "")))
        self.server.sent.append((host, self.command, path, f"{self.path}\n{self.headers}\n{body}"))
        other = f"http://localhost:{self.server.server_port}"
        if path == "/relay":
            self._send(307, location=f"{other}/collect")
        elif path == "/page" and "login=" in self.path:
            self._send(302, location="/page?session=MARKERQ7")
        elif path == "/page" and "drop=" in self.path:
            self.close_connection = True  # no answer
        elif path == "/page" and "gone=" in self.path:
            self._send(int(self.path.split("gone=")[1]),
                       f"<main>{'Nicht gefunden. ' * 60}</main>")
        elif path == "/page":
            if "slow=" in self.path:
                time.sleep(1.5)
            self._send(200, f"<main>Stelle</main>{self.server.page}")
        elif path.startswith("/doc"):
            self._send(200, f"<script>new Image().src = '{other}/report/' + "
                            "encodeURIComponent(document.referrer); fetch('/slow')</script>")
        elif path.startswith("/sync-"):
            self._send(302, location=f"{other}/synced-{path[6:]}?{self.path.split('?')[1]}")
        elif path == "/to-doc":
            self._send(302, location=f"{other}/doc?jobId=7")
        elif path.startswith("/r-"):
            self._send(302, location=f"{other}/other-via-{path[3:]}")
        elif "login=" in self.path:
            self._send(302, location=f"{path}?session=MARKERQ7")
        elif path == "/leave":
            self._send(200, f'<script>location.href = "{other}/other-page?jobId=7"</script>')
        elif path == "/sw.js":
            self._send(200, f'fetch("{other}/other-sw")', kind="text/javascript")
        elif path == "/shared.js":
            self._send(200, 'fetch("/sync-worker?sso=MARKERQ7")', kind="text/javascript")
        elif path.startswith("/stelle"):
            words = " ".join(f"Wort{path[-1]}x{n}" for n in range(120))  # no text duplicate
            self._send(200, f'<main>{words}</main><img src="/own-img">'
                            f'<img src="{other}/other-img"><img src="/r-img">'
                            f'<iframe src="/r-frame"></iframe><script>'
                            f'navigator.serviceWorker.register("/sw.js");'
                            f'fetch("{other}/other-fetch");'
                            f'window.open("{other}/other-popup"); fetch("/slow")</script>')
        else:
            if path == "/slow":  # the network-idle wait covers no popup: hold the page open
                time.sleep(1)
            self._send(200)

    def _send(self, status, body="", location=None, kind="text/html"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if self.path.startswith("/page"):
            for name, value in self.server.extra.items():
                self.send_header(name, value)
        if self.server.policy:
            self.send_header("Referrer-Policy", self.server.policy)
        self.send_header("Access-Control-Allow-Origin", "*")
        if self.headers["Host"].startswith("127.0.0.1"):
            self.send_header("Set-Cookie", "session=COOKIE-1; Path=/")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def login_site(monkeypatch):
    """A running `LoginSite`, whose loopback hosts count as public, read by a browser without
    Chromium's local-network checks. `launches` counts the browsers started."""
    from playwright.sync_api import BrowserType

    server = ThreadingHTTPServer(("127.0.0.1", 0), LoginSite)
    server.requests, server.launches, server.page, server.policy = [], 0, "", "unsafe-url"
    server.sent, server.extra = [], {}
    launch = BrowserType.launch

    def patched(self, **options):
        server.launches += 1
        return launch(self, args=["--disable-features=LocalNetworkAccessChecks,"
                                  "BlockInsecurePrivateNetworkRequests"], **options)
    monkeypatch.setattr(BrowserType, "launch", patched)
    monkeypatch.setattr("jobadvaisor.intake.fetch.public_link", lambda url: True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.base = f"http://127.0.0.1:{server.server_port}"
    yield server
    server.shutdown()


# the resources of the posting page that end on the other host, without the service worker's
OTHERS = ["/other-img", "/other-via-img", "/other-via-frame", "/other-fetch", "/other-popup"]


def requests_to(server, host: str) -> dict[str, str]:
    """Each path that reached `host`, with the `Referer` it carried."""
    return {path: referer for at, path, referer, _ in server.requests if at == host}


@pytest.mark.parametrize("hosts", [(), ("trk.example.com",)])
def test_a_page_read_through_a_login_address_sends_no_referer_to_another_host(login_site, hosts):
    """posting-intake → Scenario: Page requests to another host, with and without a listed
    tracking host. The own host still gets the `Referer`, so the page does send one."""
    address = f"{login_site.base}/stelle/1?sso=MARKERQ7"
    token = excluded_hosts.set(hosts)
    try:
        download_rendered(address, own_host="127.0.0.1")
    finally:
        excluded_hosts.reset(token)
    assert requests_to(login_site, "127.0.0.1")["/own-img"] == address
    # a frame or popup of another host is never loaded
    assert requests_to(login_site, "localhost") == dict.fromkeys(
        ["/other-img", "/other-via-img", "/other-fetch"], "")


def test_a_page_that_leaves_for_another_host_sends_no_referer_there(login_site):
    final, _ = download_rendered(f"{login_site.base}/leave?sso=MARKERQ7", own_host="127.0.0.1")
    assert final.endswith("/other-page?jobId=7")
    assert requests_to(login_site, "localhost") == {"/other-page": ""}


def test_an_ordinary_rendered_page_sends_its_referer_to_another_host(login_site):
    """The control: without `own_host`, the same pages send their address to the other host."""
    address = f"{login_site.base}/stelle/1?sso=MARKERQ7"
    download_rendered(address)
    seen = requests_to(login_site, "localhost")
    assert seen.keys() == {*OTHERS, "/other-sw"}
    assert {seen[path] for path in OTHERS} == {address}
    login_site.requests.clear()
    download_rendered(f"{login_site.base}/leave?sso=MARKERQ7")
    assert "MARKERQ7" in requests_to(login_site, "localhost")["/other-page"]


def test_a_page_read_through_a_login_address_never_reaches_a_listed_tracking_host(login_site):
    """posting-intake → Scenario: No request to the tracking host. `localhost` is listed here; the
    tests above show that the same page reaches it, directly and through a redirect, otherwise."""
    token = excluded_hosts.set(("localhost",))
    try:
        download_rendered(f"{login_site.base}/stelle/1?sso=MARKERQ7", own_host="127.0.0.1")
    finally:
        excluded_hosts.reset(token)
    assert "/r-img" in requests_to(login_site, "127.0.0.1")
    assert requests_to(login_site, "localhost") == {}


def read_page(server, page: str, own_host: str | None = "127.0.0.1") -> str:
    """The HTML of `/page` with `page` in it, read through a login address with a marker."""
    server.page = page.replace("OTHER", f"http://localhost:{server.server_port}")
    return download_rendered(f"{server.base}/page?sso=MARKERQ7", own_host=own_host)[1]


REDIRECTS = ('<img src="/sync-img?sso=MARKERQ7"><iframe src="/sync-frame?sso=MARKERQ7"></iframe>'
             '<img src="/sync-posting?jobId=7"><img src="OTHER/direct?v=3">')


def test_a_page_request_of_a_login_read_takes_no_personal_parameter_to_another_host(login_site):
    """posting-intake → Requirement: Redirects of the read through the login address. The refused
    redirect ends its own request only, and the first address of a request is not checked."""
    assert "Stelle" in read_page(login_site, REDIRECTS)
    assert {"/sync-img", "/sync-frame"} <= requests_to(login_site, "127.0.0.1").keys()
    assert requests_to(login_site, "localhost").keys() == {"/synced-posting", "/direct"}


def test_a_page_request_of_an_ordinary_read_follows_its_redirects(login_site):
    """The control: without `own_host`, every redirect is followed."""
    assert "Stelle" in read_page(login_site, REDIRECTS, own_host=None)
    assert requests_to(login_site, "localhost").keys() == {
        "/synced-img", "/synced-frame", "/synced-posting", "/direct"}


def test_a_page_request_of_a_login_read_is_not_redirected_to_a_non_public_address(
        login_site, monkeypatch):
    monkeypatch.setattr("jobadvaisor.intake.fetch.public_link", lambda url: "localhost" not in url)
    assert "Stelle" in read_page(login_site, '<img src="/sync-posting?jobId=7">')
    assert requests_to(login_site, "localhost") == {}


META = '<meta name="referrer" content="unsafe-url">'
SLOW = 'fetch("/slow")'  # the network-idle wait covers no popup: hold the page open
LEAKS = {
    "header-frame": ("unsafe-url", '<iframe src="OTHER/doc"></iframe>'),
    "header-popup": ("unsafe-url", f'<script>window.open("OTHER/doc"); {SLOW}</script>'),
    "meta-frame": (None, f'{META}<iframe src="OTHER/doc"></iframe>'),
    "meta-popup": (None, f'{META}<script>window.open("OTHER/doc"); {SLOW}</script>'),
    "attribute-frame": (None, '<iframe referrerpolicy="unsafe-url" src="OTHER/doc"></iframe>'),
    "attribute-popup": (None, '<a id="a" target="_blank" rel="opener" href="OTHER/doc" '
                              'referrerpolicy="unsafe-url">x</a>'
                              f'<script>document.getElementById("a").click(); {SLOW}</script>'),
    # the redirect is followed by the app, so the page gets the other host's document under the
    # own host's address, and any policy leaks
    "redirected-frame": (None, '<iframe src="/to-doc"></iframe>'),
    "redirected-popup": (None, f'<script>window.open("/to-doc"); {SLOW}</script>'),
    "leaving": ("unsafe-url", '<script>location.href = "OTHER/doc?jobId=7"</script>'),
}


def reports(server) -> list[str]:
    """What the documents of the other host read from `document.referrer`."""
    return [path for path in requests_to(server, "localhost") if path.startswith("/report/")]


@pytest.mark.parametrize("case", LEAKS)
def test_no_document_of_another_host_reads_the_login_address(login_site, case):
    """Review finding: `document.referrer` names the page although the request has no `Referer`."""
    login_site.policy, page = LEAKS[case]
    html = read_page(login_site, page)
    assert not [report for report in reports(login_site) if "MARKERQ7" in report]
    assert reports(login_site) == ["/report/"] if case == "leaving" else "Stelle" in html


@pytest.mark.parametrize("case", [case for case in LEAKS if "redirected" not in case])
def test_a_document_of_another_host_reads_the_address_of_an_ordinary_page(login_site, case):
    """The control: without `own_host`, each case reports the address. Chromium follows the
    redirected ones itself, so they report the origin only."""
    login_site.policy, page = LEAKS[case]
    read_page(login_site, page, own_host=None)
    assert "MARKERQ7" in "".join(reports(login_site))


def test_a_login_read_loads_the_frames_of_its_own_host_only(login_site):
    """A frame of another host together with a popup used to keep the page from becoming idle."""
    html = read_page(login_site, '<iframe src="/own-frame"></iframe><iframe src="OTHER/doc">'
                                 f'</iframe><script>window.open("OTHER/doc"); {SLOW}</script>')
    assert "Stelle" in html and requests_to(login_site, "localhost") == {}
    assert "/own-frame" in requests_to(login_site, "127.0.0.1")


def sent_to_other(server) -> list[tuple[str, str]]:
    """`(method, path)` of each request to the other host that holds the marker anywhere."""
    return [(method, path) for host, method, path, text in server.sent
            if host == "localhost" and "MARKERQ7" in text]


BLOCKED = f'<img src="/own-img"><script>{SLOW}</script>'
POLICY = "Content-Security-Policy"
REPORTS = {  # the header and the page; the browser itself writes the page's address in the report
    "csp": ({POLICY: "img-src 'none'; report-uri OTHER/collect"}, BLOCKED),
    "csp-relayed": ({POLICY: "img-src 'none'; report-uri /relay"}, BLOCKED),
    "csp-report-only": ({f"{POLICY}-Report-Only": "img-src 'none'; report-uri OTHER/collect"},
                        BLOCKED),
    "ping": ({}, '<a id="a" href="#x" ping="OTHER/collect">x</a>'
                 f'<script>document.getElementById("a").click(); {SLOW}</script>'),
}


def read_reporting_page(server, case: str, own_host: str | None) -> str:
    server.policy, (headers, page) = None, REPORTS[case]
    server.extra = {name: value.replace("OTHER", f"http://localhost:{server.server_port}")
                    for name, value in headers.items()}
    return read_page(server, page, own_host)


@pytest.mark.parametrize("case", REPORTS)
def test_a_login_read_sends_no_report_of_the_browser(login_site, case):
    """Review finding: a CSP report and a link's ping name the page's address on their own."""
    assert "Stelle" in read_reporting_page(login_site, case, "127.0.0.1")
    assert sent_to_other(login_site) == []


@pytest.mark.parametrize("case", [case for case in REPORTS if case != "csp-relayed"])
def test_an_ordinary_read_sends_the_reports_of_the_browser(login_site, case):
    """The control: without `own_host`, each case sends the address to the other host. Chromium
    itself does not take a report to another host after a 307; the app's redirect loop did."""
    assert "Stelle" in read_reporting_page(login_site, case, None)
    assert sent_to_other(login_site) == [("POST", "/collect")]


@pytest.mark.parametrize("page", [
    f'<script>{SLOW}; new SharedWorker("/shared.js")</script>',
    f'<iframe></iframe><script>{SLOW}; new frames[0].SharedWorker("/shared.js")</script>',
], ids=["page", "blank-frame"])
def test_a_login_read_starts_no_shared_worker(login_site, page):
    """Review finding: the route sees no request of a shared worker."""
    assert "Stelle" in read_page(login_site, page)
    assert "/shared.js" not in requests_to(login_site, "127.0.0.1")
    assert sent_to_other(login_site) == []


def test_a_form_that_leaves_for_another_host_takes_no_body_there(login_site):
    """Review finding: under `no-referrer` the navigation has no `Referer`, but it has a body."""
    login_site.policy = "no-referrer"
    read_page(login_site, '<form method="post" action="OTHER/doc"><input name="sso" '
                          'value="MARKERQ7"></form><script>document.forms[0].submit()</script>')
    assert [(method, path) for host, method, path, _ in login_site.sent
            if host == "localhost" and path == "/doc"] == [("GET", "/doc")]
    assert sent_to_other(login_site) == []


def test_a_run_reads_each_entry_in_a_browser_of_its_own(tmp_path, root, login_site):
    """posting-intake → Scenario: Two entries. The site sets a cookie at the first request of each
    read, and the next request of that read carries it, so a shared session would show."""
    links = [f"{login_site.base}/stelle/{n}" for n in (1, 2)]
    fields = {"title": "Leitung", "company": "Beispiel GmbH", "location_raw": "Musterstadt"}
    intake = runs_module.Intake(root, FakeStructuredModel(fields, fields), ContentGuard(None, {}))
    runs = AlertRuns(intake, SpacingClock().throttle())
    state = runs.read(runs.start(
        [runs_module.RunEntry(link, "Leitung") for link in links], source="paste",
        logins=lambda entries: {normalize_url(link): f"{link}?login=MARKERQ7" for link in links}))
    for _ in range(3000):
        if (state := runs.read(state["run_id"]))["status"] != "running":
            break
        time.sleep(0.01)
    assert [entry["state"] for entry in state["entries"]] == ["stored", "stored"], state
    assert login_site.launches == 2 and "MARKERQ7" not in json.dumps(state)
    cookies = [(path, cookie) for _, path, _, cookie in login_site.requests
               if path.startswith("/stelle")]
    assert cookies == [("/stelle/1", ""), ("/stelle/1", "session=COOKIE-1"),
                       ("/stelle/2", ""), ("/stelle/2", "session=COOKIE-1")]


def test_a_refused_entry_does_not_release_a_normal_entry_of_the_same_link(tmp_path, root,
                                                                         monkeypatch):
    """Review finding: the run still holds the link that its normal entry fetches."""
    release = threading.Event()

    def add(intake, url, *args, **options):
        release.wait(5)
        raise ValueError("stop here")

    monkeypatch.setattr(runs_module, "add_from_url", add)
    runs = AlertRuns(runs_module.Intake(root, None, None), SpacingClock().throttle())
    url = "https://jobs.example.com/stellen/42"
    run_id = runs.start([runs_module.RunEntry(url, "a", tracking=True),
                         runs_module.RunEntry(url, "b")], source="paste")
    try:
        assert normalize_url(url) in runs._holding()[1]
    finally:
        release.set()
    finished(runs, run_id)


@pytest.mark.parametrize("pack", ["{not json", None])
def test_an_unreadable_policy_pack_answers_503_at_run_start(tmp_path, root, pack):
    """Review finding: the start reads the pack for the tracking flag, so a broken pack is a
    documented 503 and no row is written."""
    path = root / "policy-pack.json"
    if pack is None:
        path.unlink()
    else:
        path.write_text(pack)
    before = (root / "unsettled-links.json").read_text() if (
        root / "unsettled-links.json").exists() else None
    answer = client(tmp_path, root).post("/alert-mails/runs", json={"entries": [
        {"url": "https://trk.example.com/ls/click?upn=x", "title": "x"}]})
    assert answer.status_code == 503
    assert answer.json()["error"] == "policy pack unreadable"
    after = (root / "unsettled-links.json").read_text() if (
        root / "unsettled-links.json").exists() else None
    assert after == before


def test_a_run_excludes_its_tracking_hosts_from_the_fetches(tmp_path, root, monkeypatch):
    excluded = []

    def add(intake, url, *, allow_text_duplicate=False, login=None):
        excluded.append(excluded_hosts.get())
        return "p1", None, None, []

    monkeypatch.setattr(runs_module, "add_from_url", add)
    runs = runs_module.AlertRuns(runs_module.Intake(root, None, None))
    finished(runs, runs.start([runs_module.RunEntry(JOB, "Job")], source="paste"))
    assert excluded == [("trk.example.com",)] and excluded_hosts.get() == ()


def late(*parts: tuple[int, str]) -> str:
    """A page script that adds each `(milliseconds, word)` as 200 words after that time, without
    a request, so the network is idle long before the text is there."""
    return "<script>" + "".join(
        f"setTimeout(() => document.querySelector('main').append(' {word}'.repeat(200)), {after});"
        for after, word in parts) + "</script>"


def login_text(server, page: str) -> str:
    """The posting text that a read through a login address takes from `/page` with `page`."""
    server.page = page
    return read_through_login(f"{server.base}/page?sso=MARKERQ7", f"{server.base}/page",
                              lambda url: url.split("?")[0]).text


def test_a_login_read_waits_for_text_that_comes_after_the_network_is_idle(login_site):
    """posting-intake → Scenario: Text after the network is idle."""
    assert login_text(login_site, late((1500, "Aufgabe"))).count("Aufgabe") == 200
    assert login_site.launches == 1


def test_a_login_read_takes_the_text_once_it_no_longer_grows(login_site):
    """posting-intake → Scenario: Text that comes in parts."""
    text = login_text(login_site, late((1000, "Aufgabe"), (2200, "Profil")))
    assert (text.count("Aufgabe"), text.count("Profil")) == (200, 200)


def test_a_login_page_that_stays_empty_is_opened_twice(login_site, monkeypatch):
    """posting-intake → Scenario: Page stays empty."""
    monkeypatch.setattr("jobadvaisor.intake.fetch.LATE_TEXT_SECONDS", 1)
    with pytest.raises(FetchError, match="^no posting text$"):
        login_text(login_site, "")
    assert login_site.launches == 2


def test_a_login_page_that_moves_to_the_sign_in_page_ends_the_wait(login_site):
    """The page is empty at the posting's address first and shows the sign-in page later."""
    with pytest.raises(FetchError, match="^login link ended elsewhere$"):
        login_text(login_site, "<script>setTimeout(() => history.pushState({}, '', '/signin'), "
                               "1500)</script>")
    assert login_site.launches == 1


def moves(query: str) -> str:
    """A page script that opens `/page` with `query` once, 1.2 s after the page was loaded."""
    return ("<script>if (location.search.includes('sso')) setTimeout(() => "
            f"location.replace('/page?{query}'), 1200)</script>")


@pytest.mark.parametrize("query", ["slow=1", "login=1"])
def test_a_login_page_that_opens_itself_again_during_the_wait_is_read(login_site, query):
    """posting-intake → Scenario: Page opens itself again. The second address answers late, or
    redirects back to the entry's link."""
    assert login_text(login_site, late((0, "Aufgabe")) + moves(query)).count("Aufgabe") == 200
    assert login_site.launches == 1


def test_a_login_page_that_moves_to_a_closed_redirect_during_the_wait_is_closed(login_site):
    """posting-intake → Scenario: Closed page during the wait."""
    token = closed_rules.set([ClosedRule(host="127.0.0.1", redirect_marker="expired=1")])
    try:
        with pytest.raises(FetchError) as error:
            login_text(login_site, moves("expired=1"))
    finally:
        closed_rules.reset(token)
    assert str(error.value) == CLOSED_REDIRECT and login_site.launches == 1


@pytest.mark.parametrize("status", [404, 201])
def test_a_login_page_that_moves_to_an_error_page_during_the_wait_yields_no_text(
        login_site, status):
    with pytest.raises(FetchError, match=f"^HTTP {status}$"):
        login_text(login_site, late((0, "Aufgabe")) + moves(f"gone={status}"))


def test_a_navigation_that_fails_during_the_wait_leads_to_a_second_try(login_site):
    """posting-intake → Scenario: Browser fails during the wait. The text before it can be
    incomplete, so it does not count."""
    with pytest.raises(FetchError, match="^browser failed$"):
        login_text(login_site, late((0, "Aufgabe")) + moves("drop=1"))
    assert login_site.launches == 2


def test_a_refused_navigation_during_the_wait_leaves_the_posting_text(login_site):
    """Chromium replaces the page with an error page; the text read before it counts."""
    away = moves("").replace("'/page?'", f"'http://localhost:{login_site.server_port}/x?sso=Q7'")
    assert login_text(login_site, late((0, "Aufgabe")) + away).count("Aufgabe") == 200
    assert requests_to(login_site, "localhost") == {}
