"""The fetch ladder's general fetchers (`design.md` → Intake): a plain HTTP fetch reading
schema.org `JobPosting` JSON-LD, and Playwright Chromium for script-rendered pages."""

import json
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from typing import TYPE_CHECKING
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx

from jobadvaisor.data.models import ClosedRule, CutRule
from jobadvaisor.intake.links import navigation_allowed, public_link

if TYPE_CHECKING:  # company_facts imports this module, so the class is named for typing only
    from jobadvaisor.intake.company_facts import Throttle

# The throttle of the alert run being worked on (`alert_runs.AlertRuns`), set like `guarded_link`:
# every request of the run's intake waits on it for its host. `None` outside a run.
host_throttle: ContextVar["Throttle | None"] = ContextVar("host_throttle", default=None)

# The cleaned link of the alert-mail entry being added (`design.md` → Cleaning): a fetch that
# starts at it checks every redirect hop with `navigation_allowed` before requesting it.
guarded_link: ContextVar[str | None] = ContextVar("guarded_link", default=None)
# The tracking hosts of the policy pack while an alert run adds an entry (ADR 0024), set like
# `guarded_link`: no request of that intake goes to one of them or a subdomain.
excluded_hosts: ContextVar[tuple[str, ...]] = ContextVar("excluded_hosts", default=())
REFUSED_TRACKING = "tracking host"
REFUSED_REDIRECT = "redirect with personal parameters"
REFUSED_HOST = "redirect to a non-public address"
MAX_REDIRECTS = 10

# The rules that tell a closed posting page from an open one. The policy pack's rules add to
# these (`ladder.closed_rules`). The default is not touched by a caller, who sets a copy.
DEFAULT_CLOSED_RULES = [
    ClosedRule(host="linkedin.com", redirect_marker="trk=expired_jd_redirect")]
# The rules in force for the fetches of the current thread, set like `guarded_link`.
closed_rules: ContextVar[list[ClosedRule]] = ContextVar(
    "closed_rules", default=DEFAULT_CLOSED_RULES)
# The policy pack's cut rules for the fetches of the current thread, set with `closed_rules`.
cut_rules: ContextVar[list[CutRule] | tuple[CutRule, ...]] = ContextVar("cut_rules", default=())
CLOSED_REDIRECT = "closed page (redirect)"
CLOSED_TEXT = "closed page (page text)"

MIN_PAGE_TEXT = 600  # characters; less is a teaser, a portal entry, a cookie wall or a challenge
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")
TIMEOUT_SECONDS = 20
# A login read (`_late_content`): the longest wait for text after the network is idle, and how
# long the text must stay the same.
LATE_TEXT_SECONDS = 15
STEADY_TEXT_SECONDS = 2
SKIPPED_TAGS = {"script", "style", "noscript", "template", "svg", "head", "nav", "header",
                "footer", "label", "button", "select", "option", "textarea"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "source", "track", "wbr"}
CONSENT_MARK = re.compile(r"(?i)cookie|consent|gdpr|\bcmp")
BLOCK_TAGS = {"p", "div", "li", "ul", "ol", "br", "tr", "section", "article", "main", "h1", "h2",
              "h3", "h4", "h5", "h6", "dt", "dd", "table", "blockquote", "pre"}
# LinkedIn guest page: CSS class of an element -> what it holds; the first such element counts.
# The posting text is `LINKEDIN_TEXT_PARTS` in page order; the rest are the header's fields.
LINKEDIN_CLASSES = {"compensation": "pay", "description__text": "description",
                    "description__job-criteria-list": "criteria",
                    "top-card-layout__title": "title", "topcard__org-name-link": "company",
                    "topcard__flavor--bullet": "location_raw"}
LINKEDIN_TEXT_PARTS = ("pay", "description", "criteria")


class FetchError(Exception):
    """A fetch step yields no posting; the message is the reason shown in the attempts.
    `earlier` holds the failure texts of the attempts that came before the final one (a plain
    fetch's retry: `("HTTP 429",)`), oldest first; empty for a single attempt."""

    def __init__(self, reason: str, earlier: tuple[str, ...] = ()):
        super().__init__(reason)
        self.earlier = earlier


@dataclass(frozen=True)
class Page:
    """Posting text from one page. `url` is the address after redirects; `supplied` holds the
    title, company and location_raw the page's JSON-LD names (only those it names).
    `company_url` is the employer's LinkedIn company page (`https://www.linkedin.com/company/
    <slug>`) when the page is a LinkedIn guest page that links to one, else `None`. `closed` is
    true when a closed rule's text marker matches the page although it holds posting text."""

    url: str
    text: str
    supplied: dict[str, str] = field(default_factory=dict)
    company_url: str | None = None
    closed: bool = False
    earlier: tuple[str, ...] = ()  # failures of the attempts before the one that gave this page


class Download(tuple):
    """What `download_plain` returns: the `(final_url, html)` pair, so a caller can unpack two
    values, plus `earlier`, the failure texts of the attempts before the successful one (a
    retry's first answer, `("HTTP 429",)`); empty when the first attempt succeeded."""

    earlier: tuple[str, ...]

    def __new__(cls, final_url: str, html: str, earlier: tuple[str, ...] = ()):
        download = super().__new__(cls, (final_url, html))
        download.earlier = earlier
        return download


def fetch_plain(url: str, http: httpx.Client | None = None) -> Page:
    """Fetch `url` over HTTP (`download_plain`) and read its posting (`page_from_html`). The
    failures of the attempts before the successful one are `Page.earlier`, or `FetchError.earlier`
    when the page holds no posting. Raises `FetchError` naming the failure."""
    download = download_plain(url, http)
    earlier = getattr(download, "earlier", ())
    try:
        page = page_from_html(*download)
    except FetchError as error:
        raise FetchError(str(error), (*earlier, *error.earlier)) from None
    return replace(page, earlier=earlier)


def fetch_rendered(url: str) -> Page:
    """Render `url` in Chromium (`download_rendered`) and read its posting (`page_from_html`).
    Raises `FetchError` naming the failure."""
    return page_from_html(*download_rendered(url))


def url_host(url: str) -> str:
    """`url`'s host in lower case without a trailing dot (`host.` names the same host), or `""`
    when it has none or does not parse (a stored link is not validated, so `http://[bad` must
    not raise)."""
    try:
        return (urlsplit(url).hostname or "").lower().removesuffix(".")
    except ValueError:
        return ""


def host_matches(url: str, host: str) -> bool:
    """Whether `url`'s host is `host` or a subdomain of it; never for a link that does not
    parse."""
    actual = url_host(url)
    return bool(actual) and (actual == host or actual.endswith("." + host))


def closed_redirect(address: str, rules: list[ClosedRule] | None = None) -> bool:
    """Whether a redirect hop to `address` matches a redirect marker, among `rules` (default:
    the `closed_rules` in force) of its host: the hop is a closed page's redirect and must not
    be requested."""
    return any(rule.redirect_marker and host_matches(address, rule.host)
               and rule.redirect_marker in address
               for rule in (closed_rules.get() if rules is None else rules))


def closed_by_text(url: str, html: str) -> bool:
    """Whether a text marker of the `closed_rules` in force for `url`'s host occurs, ignoring
    case, in the visible text of `html` (`html_text`: no scripts, styles or navigation)."""
    return _closed_text(url, html_text(html))


def _closed_text(url: str, text: str) -> bool:
    text = text.casefold()
    return any(rule.text_marker and host_matches(url, rule.host)
               and rule.text_marker.casefold() in text for rule in closed_rules.get())


def cut(url: str, text: str) -> str:
    """`text` without the parts that the `cut_rules` in force for `url`'s host name. Each rule, in
    order, removes the first part from its start marker through its end marker (without one: to
    the end of the text), matching without case. A rule with a marker missing removes nothing."""
    for rule in cut_rules.get():
        if not host_matches(url, rule.host):
            continue
        # not `casefold`: it changes a text's length ("ß"), which would shift the cut
        start = re.compile(re.escape(rule.start), re.IGNORECASE).search(text)
        if start is None:
            continue
        stop = len(text)
        if rule.end is not None:
            end = re.compile(re.escape(rule.end), re.IGNORECASE).search(text, start.end())
            if end is None:
                continue
            stop = end.end()
        text = text[:start.start()] + text[stop:]
    return text


def has_cut_rule(url: str) -> bool:
    """Whether a rule of the `cut_rules` in force names `url`'s host (subdomains included)."""
    return any(host_matches(url, rule.host) for rule in cut_rules.get())


def download_plain(url: str, http: httpx.Client | None = None, *,
                   retry: bool = True) -> "Download":
    """The address after redirects and the HTML of `url` over HTTP, retrying once after a
    transport error or a 429/5xx answer unless `retry` is false (one request, whatever the
    answer). A retry that succeeds still names the failure of the first attempt
    (`Download.earlier`). A redirect hop that matches a closed rule's redirect marker is not sent
    (`FetchError(CLOSED_REDIRECT)`), whatever the link. While `guarded_link` is `url`, a hop
    other than `url` itself that fails `navigation_allowed` is not sent either
    (`FetchError(REFUSED_REDIRECT)`), after the closed question; `url` is sent as it is.
    Waits on the `host_throttle` in force before every request it sends: the first, the retry
    and each redirect hop, on the hop's own host (a refused hop takes no slot). Any request to
    one of the `excluded_hosts` in force, the first included, is not sent
    (`FetchError(REFUSED_TRACKING)`), before every other check. Raises `FetchError` naming the
    failure of the last attempt; `FetchError.earlier` lists the failures of the attempts before
    it (a 429 before a 404 reads as `("HTTP 429",)`)."""
    require_http(url)
    http = http or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True,
                                headers={"User-Agent": USER_AGENT})
    check = _check_hop if guarded_link.get() == url else _check_closed_hop
    with request_hooks(http, check_excluded, check, _wait_before_request):
        return _download_plain(url, http, retry)


@contextmanager
def request_hooks(http: httpx.Client, *hooks: Callable[[httpx.Request], None]) -> Iterator[None]:
    """Run `hooks` before every request `http` sends (each redirect hop included), after its own
    request hooks, until the block ends."""
    original = http.event_hooks
    http.event_hooks = {**original, "request": [*original.get("request", []), *hooks]}
    try:
        yield
    finally:
        http.event_hooks = original


def _refusal(url: str, start: str | None, own_host: str | None = None) -> str | None:
    """Why a hop to `url` must not be sent (`REFUSED_HOST`, `REFUSED_REDIRECT`), or `None`. The
    guarded start link `start` itself is exempt from both rules: the caller chose it (the API
    checked it, or a check read it from the posting), whatever parameters it carries. It is
    compared in httpx's normal form, since the request URL has its host lower-cased and a
    default port dropped while the stored link may not. A public hop on `own_host` itself, not on
    a subdomain, may carry any parameters: a read through a login address needs them (ADR 0025)."""
    if start and _same_link(url, start):
        return None
    if not public_link(url):
        return REFUSED_HOST
    if own_host and url_host(url) == own_host:
        return None
    return None if navigation_allowed(url) else REFUSED_REDIRECT


def _same_link(a: str, b: str) -> bool:
    try:
        return httpx.URL(a) == httpx.URL(b)
    except httpx.InvalidURL:
        return a == b


def excluded(url: str, hosts: tuple[str, ...] | None = None) -> bool:
    """Whether `url`'s host is one of `hosts` (default: the `excluded_hosts` in force) or a
    subdomain of one."""
    return any(host_matches(url, host) for host in (excluded_hosts.get() if hosts is None
                                                    else hosts))


def route_action(url: str, navigation: bool, main_frame: bool,
                 hosts: tuple[str, ...]) -> str:
    """What the browser route does with a request: `navigate` for the page's own main-frame
    navigation (checked by the caller), `abort` for any other request to one of `hosts`, a
    subframe included, and `continue` for the rest."""
    if navigation and main_frame:
        return "navigate"
    return "abort" if excluded(url, hosts) else "continue"


def check_excluded(request: httpx.Request) -> None:
    """An httpx request hook: raises `FetchError(REFUSED_TRACKING)` before a request to one of
    the `excluded_hosts` in force is sent."""
    if excluded(str(request.url)):
        raise FetchError(REFUSED_TRACKING)


def _check_closed_hop(request: httpx.Request) -> None:
    if closed_redirect(str(request.url)):
        raise FetchError(CLOSED_REDIRECT)


def _check_hop(request: httpx.Request) -> None:
    _check_closed_hop(request)
    if reason := _refusal(str(request.url), guarded_link.get()):
        raise FetchError(reason)


def _wait_before_request(request: httpx.Request) -> None:
    _wait_for_host(str(request.url))


def _wait_for_host(url: str) -> None:
    """Wait on the `host_throttle` in force, if any, for `url`'s host before a request to it."""
    if throttle := host_throttle.get():
        throttle.wait(url_host(url))


def _download_plain(url: str, http: httpx.Client, retry: bool) -> "Download":
    attempts = 2 if retry else 1
    earlier: list[str] = []  # the failure texts of the attempts so far
    for attempt in range(1, attempts + 1):
        try:
            response = http.get(url)
        except FetchError as error:  # a refused redirect hop, raised by a request hook
            raise FetchError(str(error), (*earlier, *error.earlier)) from None
        except httpx.InvalidURL:
            raise FetchError("invalid URL", tuple(earlier)) from None
        except httpx.HTTPError as error:
            failure = f"connection failed: {type(error).__name__}"
            if attempt == attempts:
                raise FetchError(failure, tuple(earlier)) from None
            earlier.append(failure)
            continue
        if response.status_code == 200:
            return Download(str(response.url), response.text, tuple(earlier))
        failure = f"HTTP {response.status_code}"
        if (response.status_code == 429 or response.status_code >= 500) and attempt < attempts:
            earlier.append(failure)
            continue
        raise FetchError(failure, tuple(earlier))
    raise AssertionError("unreachable")


def download_rendered(url: str, *, own_host: str | None = None,
                      text_at: Callable[[str, str], str | None] | None = None) -> tuple[str, str]:
    """The address after redirects and the HTML of `url` rendered in headless Chromium until
    the network is idle. A main-frame navigation that matches a closed rule's redirect marker
    is aborted before it is sent (`FetchError(CLOSED_REDIRECT)`), whatever the link. While
    `guarded_link` is `url`, one that fails `_refusal` is aborted too (`FetchError(
    REFUSED_REDIRECT)` or `REFUSED_HOST`). Waits on the `host_throttle` once before the
    navigation; the browser's own subresource requests are not counted. A request to one of the
    `excluded_hosts` is never sent: the start link is refused before the browser starts, a
    navigation as `FetchError(REFUSED_TRACKING)`, a subframe, popup or subresource is aborted,
    also as a redirect's target (`_follow_outside`), and a WebSocket to one never connects;
    while hosts are listed, no service worker starts.

    `own_host` marks a read through a login address (ADR 0025): `url` is that address, a login to
    the user's account, and `own_host` the host of the entry's link. The guard is then on
    whatever `guarded_link` names, with `url` as its exempt start, and lets a hop on `own_host`
    carry any parameters (`_refusal`), which also holds for a redirect of a page request
    (`_follow_outside`). No request to another host carries a `Referer`, and no document of another
    host can read the page's address from `document.referrer`: a frame or popup of another host is
    aborted, and a page that leaves for another host is reopened there. No service worker starts,
    and a navigation whose request fails is `FetchError("browser failed")`,
    because Playwright's own message names the address.

    With `text_at`, the page is read once its posting text is there and no longer grows
    (`_late_content`), not as soon as the network is idle. A redirect of the page during that wait
    is opened like one before it, and a refused navigation or an HTTP error then counts as above,
    but a refusal other than a closed page or a failed request leaves the posting text that was
    already there.

    Raises `FetchError` naming the failure; a main-frame answer other than 200 is `HTTP <status>`,
    as in the plain fetch. A `browser failed: <message>` can name `url`."""
    require_http(url)
    if excluded(url):
        raise FetchError(REFUSED_TRACKING)
    _wait_for_host(url)
    from playwright.sync_api import Error, sync_playwright

    refused, hops, statuses = [], [], []
    start, rules = guarded_link.get(), closed_rules.get()  # read here: the route callback
    # does not run in this context, so it would see the defaults
    hosts = excluded_hosts.get()
    if own_host:
        start = url
    guarded = start == url

    def blocked(address: str) -> str | None:
        """Why a navigation to `address` must not be sent: excluded, closed, then guarded."""
        if excluded(address, hosts):
            return REFUSED_TRACKING
        if closed_redirect(address, rules):
            return CLOSED_REDIRECT
        return _refusal(address, start, own_host) if guarded else None

    def own_page(request) -> bool:
        """Whether a navigation request is the tab's own main frame, not a subframe or a
        popup. A popup's first request comes before its frame exists, and asking for that
        frame raises."""
        try:
            frame = request.frame
        except Error:
            return False
        return frame.parent_frame is None and frame.page is tab

    def check(route):
        """Chromium follows a server redirect without routing its target, so a main-frame
        navigation is fetched without redirects here: a refused target is never sent, and a
        clean one ends this navigation and is opened as a new one (`hops`), routed in turn. No
        request of the page, a subresource or a redirect's target included, goes to an
        excluded host.

        While `own_host` is set, the route aborts each request that names the page's address by
        itself (`_names_the_page`), whatever its host. It aborts a frame or popup of another host.
        It ends a navigation of the page itself to another host that has a `Referer` or is not a
        GET, and opens the address again as a GET without a referrer and without a body."""
        request = route.request
        if own_host and _names_the_page(request):  # for the own host too: it can answer 307
            route.abort()
            return
        navigation = request.is_navigation_request()
        action = route_action(request.url, navigation, navigation and own_page(request), hosts)
        elsewhere = own_host and navigation and url_host(request.url) != own_host
        if action == "abort" or (action == "continue" and elsewhere):
            route.abort()
            return
        if action == "continue":
            if hosts or own_host:
                _follow_outside(route, hosts, own_host)
            else:
                route.continue_()
            return
        if reason := blocked(request.url):
            refused.append(reason)
            route.abort()
            return
        if elsewhere and ("referer" in request.headers or request.method != "GET"):
            # the page itself leaves: reopened as a GET without a referrer or a form's body
            hops.append(request.url)
            route.fulfill(status=200, content_type="text/html", body="")
            return
        try:
            response = route.fetch(max_redirects=0,
                                   headers=_headers_to(request.url, request.headers, own_host))
        except Error:
            if not own_host:
                raise
            refused.append("browser failed")  # an error that leaves here is printed with its URL
            with suppress(Error):  # the page can be closed already
                route.abort()
            return
        location = response.headers.get("location")
        if not (300 <= response.status < 400 and location):
            statuses.append(response.status)
            route.fulfill(response=response)
            return
        target = urljoin(request.url, location)
        if reason := blocked(target):
            refused.append(reason)
            route.abort()
            return
        hops.append(target)
        route.fulfill(status=200, content_type="text/html", body="")  # ends this navigation

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                # no route sees a service worker's requests or a WebSocket: with hosts
                # listed or a login read, no service worker starts, and a socket to a listed
                # host gets a handler that never connects it to the server (a sync `close()`
                # here hangs)
                tab = browser.new_page(user_agent=USER_AGENT,
                                       service_workers="block" if hosts or own_host else "allow")
                tab.context.route("**/*", check)  # the context's route covers popups too
                if own_host:  # no route sees a shared worker's requests either
                    tab.context.add_init_script("delete window.SharedWorker")
                if hosts:
                    tab.context.route_web_socket(lambda address: excluded(address, hosts),
                                                 lambda socket: None)
                target, deadline = url, None
                for _ in range(MAX_REDIRECTS + 1):
                    hops.clear()
                    try:
                        response = tab.goto(target, wait_until="networkidle",
                                            timeout=TIMEOUT_SECONDS * 1000)
                    except Error:
                        if refused:
                            raise FetchError(refused[0]) from None
                        raise
                    if hops:
                        target = hops[0]
                        continue
                    if refused:
                        raise FetchError(refused[0])
                    if response is not None and response.status != 200:  # like the plain fetch
                        raise FetchError(f"HTTP {response.status}")
                    if not text_at:
                        html, final_url = tab.content(), tab.url
                        break
                    deadline = deadline or time.monotonic() + LATE_TEXT_SECONDS
                    page = _late_content(tab, text_at, deadline, lambda: bool(hops or refused))
                    for reason in (CLOSED_REDIRECT, "browser failed"):  # whatever was read before
                        if reason in refused:
                            raise FetchError(reason)
                    if page is None and refused:
                        raise FetchError(refused[0])
                    if hops and not refused:
                        target = hops[0]
                        continue
                    if statuses and statuses[-1] not in (200, 204, 205):  # 204, 205: no new page
                        raise FetchError(f"HTTP {statuses[-1]}")
                    final_url, html = page
                    break
                else:
                    raise FetchError("too many redirects")
            finally:
                browser.close()
    except Error as error:
        raise FetchError(f"browser failed: {str(error).splitlines()[0]}") from None
    return final_url, html


def _late_content(tab, text_at: Callable[[str, str], str | None], deadline: float,
                  moved: Callable[[], bool]) -> tuple[str, str] | None:
    """The address and the HTML of `tab` once its text has at least `MIN_PAGE_TEXT` characters and
    has not changed for `STEADY_TEXT_SECONDS`: a page can compute for seconds without a request
    before it shows its text, so an idle network does not mean a finished page. `text_at(address,
    html)` gives that text, or `None` when the page needs no further wait. At the `deadline`
    (`time.monotonic`) the page is returned as it is. A page that is just navigating has no
    content and is asked again. When the route callback redirected or refused a navigation
    (`moved`), the page is lost: the last one with enough text is returned, or `None`."""
    from playwright.sync_api import Error

    seen = last = None
    steady_since = time.monotonic()
    while True:
        try:
            # the HTML first: an address read before it could belong to the page before
            html = tab.content()
            page = tab.url, html
            text = text_at(*page)
        except Error:
            if time.monotonic() >= deadline:
                raise
            page, text = None, ""
        if moved():
            return seen
        now = time.monotonic()
        if text != last:
            last, steady_since = text, now
        if text and len(text) >= MIN_PAGE_TEXT:
            seen = page
            if now - steady_since >= STEADY_TEXT_SECONDS:
                return page
        if page and (text is None or now >= deadline):
            return page
        tab.wait_for_timeout(500)


def _names_the_page(request) -> bool:
    """Whether the browser itself writes the page's full address into `request`: a CSP violation
    report holds it in the body, a link's ping in a header. Playwright names no resource type for
    a CSP report, so its content type tells it. A script's beacon counts as a ping."""
    return (request.resource_type == "ping"
            or request.headers.get("content-type", "").startswith("application/csp-report"))


def _headers_to(url: str, headers: dict[str, str], own_host: str | None) -> dict[str, str]:
    """`headers` for a request to `url`, without `Referer` when a read through a login address
    (`own_host`) sends it to another host: the page's address can carry the login token."""
    if not own_host or url_host(url) == own_host:
        return headers
    return {name: value for name, value in headers.items() if name.lower() != "referer"}


def _follow_outside(route, hosts: tuple[str, ...], own_host: str | None = None) -> None:
    """Answer a browser request that is not the page's own navigation (a subframe, a
    subresource, a script's fetch) by fetching it one redirect hop at a time, since Chromium
    does not route a redirect's target: a hop to one of `hosts` is aborted before it is sent,
    and so is a chain longer than `MAX_REDIRECTS`. A 303, and a 301 or 302 after a POST, turn
    the next hop into a GET without body, and a hop to another origin drops the `Authorization`
    header, as in a browser. A failed fetch aborts the request, as a failed load would. The page
    gets the last answer under the request's own address.

    With `own_host`, each hop to another host drops the `Referer` (`_headers_to`). `_refusal`
    checks each redirect target, not the first address, so a page request carries no personal
    parameter to another host. The function aborts a redirect of a frame or popup to another host,
    whatever its parameters."""
    from playwright.sync_api import Error

    request = route.request
    url, method, headers, body = request.url, request.method, request.headers, None
    try:
        for _ in range(MAX_REDIRECTS + 1):
            headers = _headers_to(url, headers, own_host)
            response = route.fetch(url=url, method=method, headers=headers, post_data=body,
                                   max_redirects=0)
            location = response.headers.get("location")
            if not (300 <= response.status < 400 and location):
                route.fulfill(response=response)
                return
            previous, url = url, urljoin(url, location)
            if excluded(url, hosts) or (own_host and _refusal(url, None, own_host)):
                break
            if own_host and request.is_navigation_request() and url_host(url) != own_host:
                break  # the frame would show it under the own host, with the full referrer
            if _origin(url) != _origin(previous):  # as a browser: no credentials elsewhere
                headers = {name: value for name, value in headers.items()
                           if name.lower() != "authorization"}
            if ((response.status == 303 and method not in ("GET", "HEAD"))
                    or (response.status in (301, 302) and method == "POST")):
                # a browser's redirect rule (Fetch standard): the next hop is a GET without
                # body; an empty `post_data` keeps Playwright from resending the original one
                method, body = "GET", b""
                headers = {name: value for name, value in headers.items()
                           if not name.lower().startswith("content-")}
        route.abort()
    except Error:  # an unreachable host, or the page closed while the request was open
        with suppress(Error):
            route.abort()


def _origin(url: str) -> tuple[str, str]:
    """Scheme and authority of `url`, lower-cased; an explicit default port counts as another
    origin, which only drops a header that a browser would keep."""
    parts = urlsplit(url)
    return parts.scheme.lower(), parts.netloc.lower()


def require_http(url: str) -> None:
    """Raise `FetchError("invalid URL")` unless `url` is an http(s) address: a browser would
    otherwise read `file://` paths, and a model chooses many of the URLs fetched here."""
    if urlsplit(url).scheme.lower() not in ("http", "https"):
        raise FetchError("invalid URL")


def page_links(url: str, html: str) -> list[tuple[str, str]]:
    """Every link in a page with its text, as `(text, absolute http(s) URL)`, first occurrence
    of each URL only, navigation and footer included (careers links often sit there). A plain
    `#anchor` is dropped; a hash route (`#/…`, `#!…`) is kept, since it names another page."""
    parser = _PageParser()
    parser.feed(html)
    links = {}
    for text, href in parser.links:
        absolute, fragment = urldefrag(urljoin(url, href))
        if fragment.startswith(("/", "!")):  # a hash route names another page of an app
            absolute += f"#{fragment}"
        if absolute.startswith(("http://", "https://")) and absolute not in links:
            links[absolute] = " ".join(text.split())
    return [(text, href) for href, text in links.items()]


def page_from_html(url: str, html: str) -> Page:
    """The posting in a page: the fields of its first JSON-LD `JobPosting` as supplied values,
    and as text that posting's description, or the page's visible main text when the
    description is shorter than `MIN_PAGE_TEXT` (a teaser). A LinkedIn page without such a
    description but with its own description element gives the employer's pay range, that
    description and the criteria block, of any length, with the header's title, company and
    location as supplied values; the rest of the page is chrome. A closed rule's text marker
    (`closed_by_text`) is checked first: with posting text the `Page` has `closed` set, without
    it `FetchError(CLOSED_TEXT)` is raised. The check reads the uncut text. Every text is then
    `cut` by the host's cut rules before its length counts, and a LinkedIn description that a
    cut shortened must reach `MIN_PAGE_TEXT`. Raises `FetchError` ("no posting text") when no
    text qualifies."""
    parser = _PageParser()
    parser.feed(html)
    closed = _closed_text(url, parser.text())
    postings = parser.job_postings()
    supplied = _json_ld_fields(postings[0]) if postings else {}
    description = html_text(str(postings[0].get("description") or "")) if postings else ""
    description = cut(url, description)
    company_url = linkedin_company_url(parser.company_href) if is_linkedin(url) else None
    if len(description) < MIN_PAGE_TEXT and is_linkedin(url) and parser.captured("description"):
        header = {name: " ".join(parser.captured(name).split())
                  for name in ("title", "company", "location_raw") if parser.captured(name)}
        body = "\n".join(filter(None, map(parser.captured, LINKEDIN_TEXT_PARTS)))
        kept = cut(url, body)
        if kept != body and len(kept) < MIN_PAGE_TEXT:
            raise FetchError(CLOSED_TEXT if closed else "no posting text")
        return Page(url, kept, header | supplied, company_url, closed)
    for text in (description, cut(url, parser.text())):
        if len(text) >= MIN_PAGE_TEXT:
            return Page(url, text, supplied, company_url, closed)
    raise FetchError(CLOSED_TEXT if closed else "no posting text")


def json_ld_documents(html: str) -> list[object]:
    """Every `application/ld+json` block of a page that parses as JSON, in page order; blocks
    that do not parse are left out."""
    parser = _PageParser()
    parser.feed(html)
    documents = []
    for body in parser._json_ld:
        try:
            documents.append(json.loads(body))
        except json.JSONDecodeError:
            continue
    return documents


def html_text(html: str) -> str:
    """The visible text of an HTML fragment, one line per block, without scripts, styles,
    navigation, header or footer."""
    parser = _PageParser()
    parser.feed(html)
    return parser.text()


def is_linkedin(url: str) -> bool:
    """Whether `url`'s host is linkedin.com or one of its subdomains."""
    host = (urlsplit(url).hostname or "").lower()
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def linkedin_company_url(href: str | None) -> str | None:
    """`href` as the plain company page `https://www.linkedin.com/company/<slug>` (query, fragment
    and country subdomain dropped), or `None` when it is no http(s) link to a LinkedIn company."""
    if not href:
        return None
    parts = urlsplit(href.strip())
    segments = parts.path.split("/")
    if parts.scheme not in ("http", "https") or not is_linkedin(href) \
            or segments[:2] != ["", "company"] or len(segments) < 3 or not segments[2]:
        return None
    return f"https://www.linkedin.com/company/{segments[2]}"


class _PageParser(HTMLParser):
    """Collects visible text by block, links with their text, the bodies of JSON-LD scripts,
    and the text inside the `LINKEDIN_CLASSES` elements (`captured`)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._lines, self._json_ld, self._skipping = [""], [], []
        self._in_json_ld = False
        self.links: list[list[str]] = []
        self.company_href: str | None = None  # href of the first `topcard__org-name-link`
        self._anchor: list[str] | None = None
        self._lines_of: dict[str, list[str]] = {}
        # ponytail: counts same-name tags to find the container's end; fine for the guest
        # page's well-formed markup, a stray unclosed <div> inside one would run it on.
        self._open: list[list] = []  # [capture name, container tag, nesting depth]

    def captured(self, name: str) -> str:
        """The text inside the elements captured as `name`, one line per block."""
        return "\n".join(line for line in (" ".join(raw.split())
                                           for raw in self._lines_of.get(name, [])) if line)

    def _break(self):
        self._lines.append("")
        for name, _, _ in self._open:
            self._lines_of[name].append("")

    def handle_starttag(self, tag, attrs):
        for capture in self._open:
            capture[2] += tag == capture[1]
        name = next((LINKEDIN_CLASSES[c] for c in (dict(attrs).get("class") or "").split()
                     if c in LINKEDIN_CLASSES), None)
        if name and tag not in VOID_TAGS and name not in self._lines_of:
            self._open.append([name, tag, 1])
            self._lines_of[name] = [""]
        if tag == "a" and (href := dict(attrs).get("href")):
            self._anchor = ["", href]
            self.links.append(self._anchor)
            if self.company_href is None and "topcard__org-name-link" in (
                    dict(attrs).get("class") or "").split():
                self.company_href = href
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self._in_json_ld = True
            self._json_ld.append("")
        if tag == "body" and "head" in self._skipping:  # `</head>` may be omitted
            del self._skipping[self._skipping.index("head"):]
        if tag in SKIPPED_TAGS or (tag not in VOID_TAGS and _is_consent_dialog(attrs)):
            self._skipping.append(tag)
        if tag in BLOCK_TAGS:
            self._break()

    def handle_endtag(self, tag):
        if tag == "a":
            self._anchor = None
        if tag == "script":
            self._in_json_ld = False
        if tag in self._skipping:  # also closes skipped tags left open inside it
            del self._skipping[len(self._skipping) - 1 - self._skipping[::-1].index(tag):]
        if tag in BLOCK_TAGS:
            self._break()
        for capture in self._open:
            capture[2] -= tag == capture[1]
        self._open = [capture for capture in self._open if capture[2] > 0]

    def handle_data(self, data):
        if self._anchor is not None:
            self._anchor[0] += data
        if self._in_json_ld:
            self._json_ld[-1] += data
        elif not self._skipping:
            self._lines[-1] += data
            for name, _, _ in self._open:
                self._lines_of[name][-1] += data

    def text(self) -> str:
        return "\n".join(line for line in (" ".join(raw.split()) for raw in self._lines) if line)

    def job_postings(self) -> list[dict]:
        found = []
        for body in self._json_ld:
            try:
                _collect_job_postings(json.loads(body), found)
            except json.JSONDecodeError:
                continue
        return found


def _is_consent_dialog(attrs: list[tuple[str, str | None]]) -> bool:
    """Whether an element's id, class or attribute names mark a cookie or consent dialog,
    whose vendor lists can outweigh the posting itself."""
    marks = " ".join(f"{name} {value or ''}" for name, value in attrs
                     if name in ("id", "class") or name.startswith("data-"))
    return bool(CONSENT_MARK.search(marks))


def _collect_job_postings(node: object, found: list[dict]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_job_postings(item, found)
    elif isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            found.append(node)
        _collect_job_postings(node.get("@graph", []), found)


def _json_ld_fields(posting: dict) -> dict[str, str]:
    organization = posting.get("hiringOrganization")
    if isinstance(organization, dict):
        organization = organization.get("name")
    places = posting.get("jobLocation") or []
    locations = [_place(place) for place in (places if isinstance(places, list) else [places])]
    if "TELECOMMUTE" in str(posting.get("jobLocationType", "")).upper():
        locations.append("Remote")
    fields = {"title": posting.get("title"), "company": organization,
              "location_raw": "; ".join(dict.fromkeys(filter(None, locations)))}
    return {name: " ".join(value.split()) for name, value in fields.items()
            if isinstance(value, str) and value.strip()}


def _place(place: object) -> str:
    address = place.get("address") if isinstance(place, dict) else place
    if isinstance(address, str):
        return address.strip()
    if not isinstance(address, dict):
        return ""
    country = address.get("addressCountry")
    if isinstance(country, dict):
        country = country.get("name")
    parts = (address.get("addressLocality") or address.get("addressRegion"), country)
    return ", ".join(part.strip() for part in parts if isinstance(part, str) and part.strip())
