"""The fetch ladder (`design.md` → Intake): the Bundesagentur adapter, the plain fetch and the
rendered fetch, in that order. Hosts behind a login wall are not fetched, except through a
login address that an alert run holds for the link (`read_through_login`, ADR 0025)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from jobadvaisor.data.models import ClosedRule, PolicyPack
from jobadvaisor.intake import fetch
from jobadvaisor.intake.bundesagentur import fetch_bundesagentur, reference_number
from jobadvaisor.intake.duplicates import normalize_url
from jobadvaisor.intake.fetch import (
    CLOSED_REDIRECT,
    CLOSED_TEXT,
    DEFAULT_CLOSED_RULES,
    FetchError,
    Page,
    fetch_plain,
    fetch_rendered,
    host_matches,
    page_from_html,
    url_host,
)

DEFAULT_LOGIN_WALL_HOSTS = ["xing.com"]  # linkedin.com serves a guest view, cut in `fetch`
# `DEFAULT_CLOSED_RULES` (LinkedIn's redirect marker) lives in `fetch`, which reads it as the
# default of its `closed_rules` context variable; `closed_rules` below adds the policy pack's.


@dataclass(frozen=True)
class Attempt:
    """One ladder step tried on one URL: `outcome` is "ok", "skipped" or the failure reason."""

    step: str
    url: str
    outcome: str


GONE_OUTCOMES = {"HTTP 404", "HTTP 410", CLOSED_REDIRECT, CLOSED_TEXT}
CLOSED_OUTCOMES = (CLOSED_REDIRECT, CLOSED_TEXT)  # a closed page: no further step is tried
LOGIN_ELSEWHERE = "login link ended elsewhere"
LOGIN_RETRIED = ("no posting text", "browser failed")  # a second try can end otherwise


def disputed(outcome: str) -> bool:
    """Whether an attempt's `outcome` leaves the question of the page open: an HTTP status
    other than 200, 404 and 410 (the server answered, but not about the page), or a connection
    or browser failure. "no posting text", a refused redirect and a closed marker do not."""
    status = outcome.removeprefix("HTTP ")
    if status != outcome and status.isdigit():
        return int(status) not in (200, 404, 410)
    return outcome.startswith(("connection failed", "browser failed"))


def _on(attempts: list[dict], url: str) -> list[str]:
    """The outcomes of the attempts on `url`, without those of the step `login` unless they are
    a closed page: an expired login address can answer 404 for a posting that is still open."""
    return [a["outcome"] for a in attempts if a["url"] == url
            and (a.get("step") != "login" or a["outcome"] in CLOSED_OUTCOMES)]


def is_gone(attempts: list[dict], url: str) -> bool:
    """Whether `attempts` (the dicts of a `PostingNotFoundError`) show the page at `url` itself
    gone: redirecting to a closed rule's marker or showing a closed notice, or answering 404 or
    410 with no other attempt on `url` disputed (`disputed`). An attempt on another address (a
    redirect target, an alternative source) does not count."""
    outcomes = _on(attempts, url)
    return any(o in CLOSED_OUTCOMES for o in outcomes) or (
        any(o in GONE_OUTCOMES for o in outcomes) and not any(map(disputed, outcomes)))


def gone_disputed(attempts: list[dict], url: str) -> bool:
    """Whether `url` answered 404 or 410 but `disputed` keeps it from counting as gone: the
    link could not be judged. False when a closed marker settles it."""
    return any(o in GONE_OUTCOMES for o in _on(attempts, url)) and not is_gone(attempts, url)


@dataclass(frozen=True)
class LadderResult:
    """The page of the first step that yielded posting text, or `None`, and every attempt."""

    page: Page | None
    attempts: list[Attempt]


def login_wall_hosts(policy_pack: PolicyPack) -> list[str]:
    """The policy pack's `login_wall_hosts`, or `DEFAULT_LOGIN_WALL_HOSTS` when it has none."""
    configured = policy_pack.login_wall_hosts
    return list(DEFAULT_LOGIN_WALL_HOSTS if configured is None else configured)


def closed_rules(policy_pack: PolicyPack) -> list[ClosedRule]:
    """`DEFAULT_CLOSED_RULES` followed by the policy pack's `closed_rules`. Unlike
    `login_wall_hosts`, the policy pack's rules add to the defaults and never replace them
    (ADR 0014). The result is what a caller sets as the `fetch.closed_rules` context variable."""
    return [*DEFAULT_CLOSED_RULES, *(policy_pack.closed_rules or [])]


@contextmanager
def closed_rules_of(policy_pack: PolicyPack) -> Iterator[None]:
    """Run the `with` body with the `fetch.closed_rules` context variable set to
    `closed_rules(policy_pack)` and `fetch.cut_rules` set to the pack's `cut_rules` for the
    current thread, and restore both afterwards. Wrap the fetches of a thread (intake, the agent's
    tools, the availability check) in it: a context variable set in one thread is not seen by
    another."""
    closed = fetch.closed_rules.set(closed_rules(policy_pack))
    cuts = fetch.cut_rules.set(policy_pack.cut_rules or ())
    try:
        yield
    finally:
        fetch.cut_rules.reset(cuts)
        fetch.closed_rules.reset(closed)


def is_login_walled(url: str, hosts: list[str]) -> bool:
    """Whether `url`'s host is one of `hosts` or a subdomain of one."""
    return any(host_matches(url, listed) for listed in hosts)


def read_through_login(address: str, link: str, clean: Callable[[str], str]) -> Page:
    """The posting behind `link`, read in a browser of its own through `address`, its login
    address (ADR 0025). The page counts only when its final address, cleaned with `clean`, is
    `link` (`normalize_url`), and it is read as the page of `link`, so the `Page` never holds the
    address. The read waits for text that comes late (`fetch.download_rendered`, `text_at`), and a
    try that ends as one of `LOGIN_RETRIED` is made once more, in a new browser. Raises
    `FetchError` for the last try, with a fixed text and without the original error, because a
    browser's message can name the address: `LOGIN_ELSEWHERE`, `browser failed`, `fetch failed:
    <type name>` for an unexpected error, or the fetch's own reason."""
    page, reason = _login_try(address, link, clean)
    if reason in LOGIN_RETRIED:
        page, reason = _login_try(address, link, clean)
    if page is None:
        raise FetchError(reason)
    return page


def _login_try(address: str, link: str, clean: Callable[[str], str]) -> tuple[Page | None, str]:
    """One try of `read_through_login`: the page and "", or `None` and the fixed reason."""
    def text_at(at: str, html: str) -> str | None:
        """The posting text of `html`, "" without one, or `None` when `at` is not the link or
        the page is closed: neither gets better by waiting."""
        if normalize_url(clean(at)) != normalize_url(link):
            return None
        try:
            return page_from_html(link, html).text
        except FetchError as error:
            return None if str(error) == CLOSED_TEXT else ""

    try:
        final, html = fetch.download_rendered(address, own_host=url_host(link), text_at=text_at)
        if normalize_url(clean(final)) != normalize_url(link):
            return None, LOGIN_ELSEWHERE
        return page_from_html(link, html), ""
    except FetchError as error:
        reason = "browser failed" if str(error).startswith("browser failed") else str(error)
    except Exception as error:
        reason = f"fetch failed: {type(error).__name__}"
    return None, reason


def fetch_posting(url: str, walled_hosts: list[str], *,
                  adapter: Callable[[str], Page] | None = None,
                  plain: Callable[[str], Page] | None = None,
                  rendered: Callable[[str], Page] | None = None) -> LadderResult:
    """Run the ladder's fetch steps on `url` and stop at the first that yields posting text:
    the Bundesagentur adapter for its job-detail URLs, the plain fetch, then the rendered
    fetch. A login-walled host skips the last two. A closed page (`CLOSED_OUTCOMES`) ends the
    ladder at once, since the rendered fetch would only follow the same redirect. `adapter`,
    `plain` and `rendered` replace the real fetchers in tests."""
    steps = [("bundesagentur", adapter or fetch_bundesagentur)] if reference_number(url) else []
    walled = is_login_walled(url, walled_hosts)
    if not walled:
        steps += [("plain", plain or fetch_plain), ("rendered", rendered or fetch_rendered)]
    attempts = []
    for step, fetcher in steps:
        try:
            page = fetcher(url)
        except FetchError as error:
            attempts += [Attempt(step, url, text) for text in (*error.earlier, str(error))]
            if str(error) in CLOSED_OUTCOMES:
                break
            continue
        attempts += [Attempt(step, url, text) for text in (*page.earlier, "ok")]
        return LadderResult(page, attempts)
    if walled:
        attempts.append(Attempt("login_wall", url, "skipped"))
    return LadderResult(None, attempts)
