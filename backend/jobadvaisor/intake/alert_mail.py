"""The alert-mail finder
(`openspec/changes/archive/2026-11-16-alert-mail-intake/design.md`): the postings a pasted
job alert mail lists, as title and cleaned link, read by fixed link rules or, for other senders,
by the intake model choosing link numbers. No posting page is read here. The one request this
module sends is the header read of a picked link on a listed tracking host
(`openspec/changes/archive/2026-12-14-206-tracking-link-preview/design.md` → Request
boundary, ADR 0024): it reads redirect headers only and never requests the destination. The first
address on an unlisted host, the entry's login address, is a login to the user's account: the
module hands it to the caller of `preview`, which keeps it in memory only (ADR 0025)."""

import json
import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import get_args
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from jobadvaisor.data.loader import DataRepositoryError
from jobadvaisor.data.models import ResolutionError
from jobadvaisor.intake.bundesagentur import reference_number
from jobadvaisor.intake.duplicates import normalize_url
from jobadvaisor.intake.fetch import MAX_REDIRECTS, USER_AGENT, host_matches
from jobadvaisor.intake.ladder import is_login_walled, login_wall_hosts
from jobadvaisor.intake.links import linkedin_job_id, public_link, strip_query
from jobadvaisor.intake.postings import Intake, hand_settled, read_policy_pack
from jobadvaisor.tools.prompts import DATA_RULE, data_block

log = logging.getLogger(__name__)
MAX_MODEL_TEXT = 30_000
MODEL_INSTRUCTIONS = (
    "You read one job alert mail. List every job posting it advertises, each with the number N "
    "of the link (#N) that leads to that posting and the posting's title as the mail states "
    "it. Leave out links to searches, settings, the sender's home page, profiles and social "
    "media. Answer an empty list when the mail advertises no posting. "
    + DATA_RULE.format(tag="mail"))
CAREER_SITE_PATH = re.compile(r"^/job/[^/]+/\d+(?:-[a-z]{2}_[A-Z]{2})?/?$")
BLOCK_TAGS = {"p", "div", "li", "ul", "ol", "br", "tr", "td", "th", "table", "section", "article",
              "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "center"}
SKIPPED_TAGS = {"script", "style", "head", "title", "template", "noscript"}
TEXT_URL = re.compile(r"https?://[^\s<>\"')\]]+")


@dataclass(frozen=True)
class Link:
    """A link in a mail: `url` as the mail has it, `text` its visible text or, when it has
    none, its image's `alt`, and `image_only` when the text comes from that `alt`."""

    url: str
    text: str
    image_only: bool


@dataclass(frozen=True)
class Rule:
    """A fixed link rule: `match` gives a link's posting key or `None`, `canonical` the posting's
    URL for a key, `title` the posting's title from the texts of that key's links (image-only
    links and URL texts already left out), "" when none fits."""

    name: str
    match: Callable[[str], str | None]
    canonical: Callable[[str], str]
    title: Callable[[list[str]], str]


@dataclass(frozen=True)
class Entry:
    """A posting the mail lists: its cleaned link and title. `ambiguous` marks a link that does
    not tell this posting from another one, so it cannot be added by its link. An entry whose
    tracking link led to no posting has `url` `None` and `resolution_error`, one of
    `RESOLUTION_ERRORS`. `login` is the login address of a resolved tracking link (`_resolve`),
    else `None`; it is a secret, so the repr leaves it out."""

    url: str | None
    title: str
    ambiguous: bool = False
    resolution_error: str | None = None
    login: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Found:
    """What the finder read in a mail (design.md → API, preview answer):
    - `entries`: at most `MAX_ENTRIES`, in mail order; `truncated` when the mail held more;
    - `read_by`: the rules that read the mail, or `["model"]`, or empty;
    - `unread_hosts`: `{host, links}` for kept links no rule read, at most `MAX_UNREAD_HOSTS`;
    - `held`: the content guard flagged the mail; `model_skipped`: why no model read it;
    - `hosts`: every kept link's host with its count, for the record."""

    entries: list[Entry]
    read_by: list[str]
    unread_hosts: list[dict]
    truncated: bool = False
    held: bool = False
    model_skipped: str | None = None
    hosts: dict[str, int] = field(default_factory=dict)


MAX_ENTRIES = 100
MAX_MAIL = 2_000_000  # characters per part of a pasted mail; a mailbox mail counts both parts
MAX_UNREAD_HOSTS = 10
# Navigation and account links, by a word of their text or a part of their path (lowercased).
DROP_WORDS = {
    "unsubscribe", "abbestellen", "abmelden", "abmeldung", "abonnement", "optout", "settings",
    "einstellungen", "preferences", "präferenzen", "verwalten", "manage", "alert", "alerts",
    "jobalert", "benachrichtigungen", "notifications", "mitteilungen", "profil", "profile",
    "premium", "widget", "hilfe", "help", "faq", "datenschutz", "privacy", "impressum", "imprint",
    "agb", "terms", "browser", "webversion"}
DROP_PATHS = (
    "unsubscribe", "abbestell", "abmeld", "optout", "opt-out", "/settings", "einstellung",
    "preferences", "/alerts", "job-alert", "/suchauftrag", "/search", "/suche", "/profil", "/in/",
    "/feed", "/mynetwork", "/messaging", "/notifications", "/premium", "/widgets", "/help",
    "/hilfe", "/privacy", "/datenschutz", "/impressum", "/imprint", "/email/view", "/webversion",
    "/legal", "/terms", "/agb")
OPAQUE_SEGMENT = re.compile(r"[A-Za-z0-9_=.%~-]{20,}")
# A URL in a text: with a scheme, or without one when a path or query follows its host. The
# bare host starts at a token start (the lookbehind), so one long word is tried once, not at
# every position: masking takes time linear in the text (#154).
MASKED_URL = re.compile(r"(?i)https?://[^\s<>\"')\]]+"
                        r"|(?<![\w.-])(?:www\.)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}[/?][^\s<>\"')\]]*")
URL_TEXT = re.compile(r"(?i)(https?://\S+|(www\.)?[\w-]+(\.[\w-]+)*\.[a-z]{2,}(/\S*)?)")


def opaque(segment: str) -> bool:
    """Whether a path segment looks like a token: at least 20 characters of `[A-Za-z0-9_=-]`
    with upper case, lower case and a digit, and fewer than three hyphens (word slugs pass)."""
    return bool(OPAQUE_SEGMENT.fullmatch(segment)) and segment.count("-") < 3 and all(
        any(test(c) for c in segment) for test in (str.isupper, str.islower, str.isdigit))


def dropped(link: Link) -> bool:
    """Whether `link` is a navigation, account or legal link, a home page, or has an opaque
    path segment (its path may itself be a token)."""
    path = unquote(urlsplit(link.url).path)
    words = set(re.findall(r"\w+", link.text.lower()))
    return (path in ("", "/") or bool(words & DROP_WORDS)
            or any(part in path.lower() for part in DROP_PATHS)
            or any(opaque(segment) for segment in path.split("/")))


def _linkedin_title(texts: list[str]) -> str:
    return next((text for text in texts if " · " not in text), "")


def _bundesagentur_title(texts: list[str]) -> str:
    return max((re.sub(r"^\d+\.\s*", "", text) for text in texts), key=len, default="")


def _career_site_title(texts: list[str]) -> str:
    return re.sub(r"\s+-\s+[^-]+,\s*[A-Z]{2}$", "", texts[0]) if texts else ""


def _career_site_key(url: str) -> str | None:
    parts = urlsplit(url)
    if not CAREER_SITE_PATH.match(parts.path) or "refid" not in {
            name.lower() for name, _ in parse_qsl(parts.query, keep_blank_values=True)}:
        return None
    return f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}{parts.path}"


RULES = (
    Rule("linkedin", linkedin_job_id, lambda key: f"https://www.linkedin.com/jobs/view/{key}",
         _linkedin_title),
    Rule("bundesagentur", reference_number,
         lambda key: f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{key}",
         _bundesagentur_title),
    Rule("career_site", _career_site_key, lambda key: key, _career_site_title),
)


def rule_for(url: str) -> tuple[Rule, str] | None:
    """The first rule that reads `url`, with the posting key it gives, or `None`."""
    for rule in RULES:
        try:
            key = rule.match(url)
        except ValueError:
            key = None
        if key:
            return rule, key
    return None


def clean_link(url: str) -> str:
    """`url` without personal parameters: a rule's canonical URL when a rule reads it, else
    `strip_query(url)`."""
    found = rule_for(url)
    return found[0].canonical(found[1]) if found else strip_query(url)


def find_postings(html: str | None, text: str, *, model, guard,
                  tracking_hosts: list[str] | tuple[str, ...] = ()) -> Found:
    """The postings the mail (`read_mail`) lists. When any link matches a rule, the rules read
    the mail without a model call, and `unread_hosts` names the hosts of other kept links.
    Otherwise the `model` reads it behind the content `guard` (`_model_path`), and a pick on one
    of `tracking_hosts` (or a subdomain) is resolved to its destination first (`_resolve`)."""
    items = read_mail(html, text)
    links = [item for item in items if isinstance(item, Link)]
    hosts: dict[str, int] = {}
    for link in links:
        host = _host(link.url)
        hosts[host] = hosts.get(host, 0) + 1
    matched = [(link, rule_for(link.url)) for link in links]
    if not any(found for _, found in matched):
        return _model_path(items, model, guard, hosts, list(tracking_hosts))
    groups: dict[tuple[str, str], list[Link]] = {}
    unread: dict[str, set[str]] = {}
    for link, found in matched:
        if found:
            groups.setdefault((found[0].name, found[1]), []).append(link)
        elif not dropped(link):
            unread.setdefault(_host(link.url), set()).add(strip_query(link.url))
    rules = {rule.name: rule for rule in RULES}
    entries = []
    for (name, key), group in groups.items():
        texts = [link.text for link in group
                 if link.text and not link.image_only and not URL_TEXT.fullmatch(link.text)]
        entries.append(Entry(rules[name].canonical(key), rules[name].title(texts)))
    return Found(entries[:MAX_ENTRIES], list(dict.fromkeys(name for name, _ in groups)),
                 [{"host": host, "links": len(urls)} for host, urls in sorted(unread.items())]
                 [:MAX_UNREAD_HOSTS], truncated=len(entries) > MAX_ENTRIES, hosts=hosts)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


class FinderError(Exception):
    """The finder could not read the mail: "screening failed" or "finder failed" (a 502 the
    user can retry)."""


class _Pick(BaseModel):
    link: int = Field(description="The number N of the link (#N) that leads to the posting")
    title: str = Field(description="The posting's title as the mail states it")


class _Picks(BaseModel):
    postings: list[_Pick] = Field(description="Every job posting the mail lists, in mail order")


def model_view(items: list[str | Link]) -> tuple[str, list[Link]]:
    """The text the model reads, at most `MAX_MODEL_TEXT` characters, and its numbered links:
    each link the drop list keeps is written `[text](#N host/path)`, every other link as its
    text. Every URL in a text keeps its host and path only, with opaque segments as `…`. The
    view ends before the first item that no longer fits, so a link the model never sees has no
    number."""
    lines, numbered, size = [], [], 0
    for item in items:
        if isinstance(item, Link) and not dropped(item):
            line = f"[{_mask_urls(item.text)}](#{len(numbered) + 1} {_host_path(item.url)})"
            keep = True
        else:
            line = _mask_urls(item.text if isinstance(item, Link) else item)
            keep = False
        if not line:
            continue
        if size + len(line) + 1 > MAX_MODEL_TEXT:
            break
        lines.append(line)
        size += len(line) + 1
        if keep:
            numbered.append(item)
    return "\n".join(lines), numbered


def _host_path(url: str) -> str:
    parts = urlsplit(url)
    path = "/".join("…" if opaque(segment) else segment for segment in parts.path.split("/"))
    return f"{(parts.hostname or '').lower()}{path}"


def _mask_urls(text: str) -> str:
    def mask(match: re.Match) -> str:
        url = match.group(0)
        return _host_path(url if "://" in url else "//" + url)

    return MASKED_URL.sub(mask, text)


def _model_path(items: list[str | Link], model, guard, hosts: dict[str, int],
                tracking_hosts: list[str]) -> Found:
    """design.md → Model fallback: nothing to read after the drop list, screening off, held by
    the guard, or the `intake` model's picks grouped by cleaned link. A valid pick on a listed
    tracking host is resolved first (`_resolver`), so its group is its cleaned destination; a
    pick that resolves to no posting becomes a locked entry at its own position, unless an
    entry of the same title has a link. The first pick of a group that has a login address, in
    mail order, gives it to the group's entries. Raises `FinderError`."""
    text, numbered = model_view(items)
    if not numbered:
        return Found([], [], [], hosts=hosts)
    if guard.classifier is None:
        return Found([], [], [], model_skipped="screening off", hosts=hosts)
    try:
        flagged = guard.screen(text).flagged
    except Exception:
        raise FinderError("screening failed") from None
    if flagged:
        return Found([], [], [], held=True, hosts=hosts)
    try:
        picks = model.with_structured_output(_Picks).invoke([
            SystemMessage(MODEL_INSTRUCTIONS), HumanMessage(data_block("mail", text))]).postings
    except Exception:
        raise FinderError("finder failed") from None
    valid = []
    for pick in sorted(picks, key=lambda pick: pick.link):
        title = _clean(pick.title)
        if 1 <= pick.link <= len(numbered) and title and not URL_TEXT.fullmatch(title):
            valid.append((pick.link, title, numbered[pick.link - 1].url))
    groups: dict[str, list[tuple[int, str]]] = {}
    logins: dict[str, str] = {}
    failed: list[tuple[int, Entry]] = []
    with _resolver(tracking_hosts) as resolve:
        for n, title, raw in valid:
            url, error, login = resolve(raw)
            if error:
                failed.append((n, Entry(None, title, resolution_error=error)))
            else:
                groups.setdefault(url, []).append((n, title))
                if login:
                    logins.setdefault(url, login)
    placed: list[tuple[int, Entry]] = []
    for url, picked in groups.items():
        titles = list(dict.fromkeys(title for _, title in picked))
        distinct = {title_key(title) for title in titles}
        for title in (titles[:1] if len(distinct) == 1 else titles):
            placed.append((next(n for n, t in picked if t == title),
                           Entry(url, title, ambiguous=len(distinct) > 1,
                                 login=logins.get(url))))
    seen = {title_key(entry.title) for _, entry in placed}
    for n, entry in failed:  # a title that has a link, or failed before, is no second posting
        if title_key(entry.title) not in seen:
            seen.add(title_key(entry.title))
            placed.append((n, entry))
    entries = [entry for _, entry in sorted(placed, key=lambda item: item[0])]
    cut = len(numbered) < sum(isinstance(i, Link) and not dropped(i) for i in items)
    return Found(entries[:MAX_ENTRIES], ["model"], [], hosts=hosts,
                 truncated=len(entries) > MAX_ENTRIES or cut)


def title_key(title: str) -> str:
    """`title` case-folded with its whitespace collapsed: two titles name the same posting when
    their keys are equal."""
    return " ".join(title.casefold().split())


# --- the header read of a tracking link (design.md → Request boundary, Entry contract) ---------

RESOLUTION_ERRORS = get_args(ResolutionError)
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
TRACKING_TIMEOUT = httpx.Timeout(5.0)  # per phase: the read needs headers only
# Path segments (decoded, case-folded) of a sign-in or account page: such a destination is no
# posting. Checked on resolved destinations only, so a mail on an unlisted host is unchanged.
ACCOUNT_SEGMENTS = {"login", "log-in", "signin", "sign-in", "anmelden", "account", "konto"}
# The loggers of httpx and httpcore: their records name request URLs and response headers
# (a `Location` with a login token) at INFO and DEBUG. `_Quiet` drops them during a header read.
HTTP_LOGGERS = ("httpx", "httpcore.connection", "httpcore.http11", "httpcore.http2",
                "httpcore.proxy", "httpcore.socks")
_reading: ContextVar[bool] = ContextVar("tracking_read", default=False)


class _Quiet(logging.Filter):
    """Drops every record of an HTTP logger while this thread reads a tracking link."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not _reading.get()


for _name in HTTP_LOGGERS:  # at import, so no header read ever runs without it
    logging.getLogger(_name).addFilter(_Quiet())


def tracking_transport() -> httpx.BaseTransport:
    """The transport of the header reads: httpx's own, used without a client, so no cookie jar,
    credentials, `.netrc`, proxy from the environment or client request log takes part.
    Replaced in tests."""
    return httpx.HTTPTransport()


def _listed(url: str, hosts: list[str]) -> bool:
    return any(host_matches(url, host) for host in hosts)


def _sendable(url: str, hosts: list[str]) -> bool:
    """Whether a header read may send `url`: a public http(s) address on a listed host, without
    user info, with a valid port, and whose host httpx reads as `urlsplit` does."""
    try:
        parts = urlsplit(url)
        _ = parts.port
        request_host = httpx.URL(url).host
    except (ValueError, httpx.InvalidURL):
        return False
    host = (parts.hostname or "").rstrip(".").lower()
    return (public_link(url) and "@" not in parts.netloc and _listed(url, hosts)
            and host == request_host.rstrip(".").lower())


def _destination(target: str) -> tuple[str | None, str | None]:
    """The cleaned link of the first unlisted address of a chain, which is never requested, or
    the error: `invalid_target` for no public http(s) address, `not_posting` for a home page, a
    navigation, account or sign-in address (`dropped`, `ACCOUNT_SEGMENTS`)."""
    try:
        parts = urlsplit(target)
        _ = parts.port
    except ValueError:
        return None, "invalid_target"
    if not public_link(target):
        return None, "invalid_target"
    segments = {unquote(segment).casefold() for segment in parts.path.split("/")}
    if dropped(Link(target, "", False)) or segments & ACCOUNT_SEGMENTS:
        return None, "not_posting"
    return clean_link(target), None


Resolved = tuple[str | None, str | None, str | None]  # cleaned link, error, login address


def _resolve(url: str, hosts: list[str], transport: httpx.BaseTransport) -> Resolved:
    """`(cleaned destination, None, login address)` or `(None, error, None)` for the tracking
    link `url` on a listed host: a GET with its own parameters, no redirect followed and no body
    read, repeated for a `Location` on a listed host up to `MAX_REDIRECTS` requests. A `Location`
    on another host is the destination (`_destination`) and, unchanged, the login address. A
    destination that a fixed rule reads has no login address, because the rule can rewrite the
    host. Every failure is a code of `RESOLUTION_ERRORS`. The login address is a secret: the
    caller keeps it in memory only. The exception and the other addresses never leave this
    function."""
    current = url
    for _ in range(MAX_REDIRECTS):
        if not _sendable(current, hosts):
            return None, "invalid_target", None
        try:
            response = transport.handle_request(httpx.Request(
                "GET", current, headers={"User-Agent": USER_AGENT},
                extensions={"timeout": TRACKING_TIMEOUT.as_dict()}))
            response.close()
        except httpx.TimeoutException as error:
            return _failed("timeout", error)
        except Exception as error:  # the error text can hold the address: its type only
            return _failed("request_failed", error)
        location = response.headers.get("location", "").strip()
        if response.status_code >= 400:
            return _failed("request_failed")
        if response.status_code not in REDIRECT_STATUSES or not location:
            return _failed("no_redirect")
        try:
            current = urljoin(current, location)
        except ValueError:
            return _failed("invalid_target")
        if not _listed(current, hosts):
            link, error = _destination(current)
            return link, error, None if error or rule_for(current) else current
    return _failed("too_many_redirects")


def _failed(code: str, error: Exception | None = None) -> Resolved:
    log.info("alert mail preview: a tracking link gave no posting (%s%s)", code,
             f", {type(error).__name__}" if error else "")
    return None, code, None


@contextmanager
def _resolver(hosts: list[str]) -> Iterator[Callable[[str], Resolved]]:
    """A function from a picked link to `(cleaned link, None, login address)` or `(None, error,
    None)`: a link on none of `hosts` is `clean_link`ed without a request and has no login
    address; one on a listed host is resolved once per block (`_resolve`) over one transport,
    sequentially, with the HTTP loggers quiet. The caller gets the login address, the first
    redirect address on an unlisted host, and keeps it in memory only."""
    transport: httpx.BaseTransport | None = None
    done: dict[str, Resolved] = {}

    def resolve(url: str) -> Resolved:
        nonlocal transport
        if not _listed(url, hosts):
            return clean_link(url), None, None
        if url not in done:
            transport = transport or tracking_transport()
            token = _reading.set(True)
            try:
                done[url] = _resolve(url, hosts, transport)
            finally:
                _reading.reset(token)
        return done[url]

    try:
        yield resolve
    finally:
        if transport is not None:
            token = _reading.set(True)
            try:
                transport.close()
            finally:
                _reading.reset(token)


def read_mail(html: str | None, text: str) -> list[str | Link]:
    """The mail as an ordered stream of text blocks (`str`) and links: from `html` when it is
    not `None`, else from the plain `text`. Only absolute http(s) links on public hosts stay
    links; any other link's text stays as a text block."""
    items = _from_html(html) if html is not None else _from_text(text)
    out: list[str | Link] = []
    for item in items:
        if isinstance(item, Link) and not public_link(item.url):
            item = item.text
        if item:
            out.append(item)
    return out


def _clean(text: str) -> str:
    return " ".join(text.replace("\xad", "").split())


def _from_text(text: str) -> list[str | Link]:
    """Plain text: each URL is a link. Its text is what precedes it on its line, or else the
    first line of its block: the lines after the previous URL, restarted after a line ending
    in `:` or `,` (an intro or a greeting). Alert mails put the title first and further
    details between it and the URL."""
    items: list[str | Link] = []
    block: list[str] = []
    for raw in text.splitlines():
        line = _clean(raw)
        if not line:
            continue
        found = list(TEXT_URL.finditer(line))
        if not found:
            items.append(line)
            block = [] if line.endswith((":", ",")) else block + [line]
            continue
        before = line[:found[0].start()].strip()
        for match in found:
            items.append(Link(match.group(0), before or (block[0] if block else ""), False))
        block = []
    return items


def _from_html(html: str) -> list[str | Link]:
    parser = _MailParser()
    parser.feed(html)
    parser.close()
    return parser.items()


class _MailParser(HTMLParser):
    """Text blocks and links in mail order. Text inside a link belongs to that link (and to
    every link around it: some senders nest a title link inside a card link)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._items: list = [""]
        self._open: list[dict] = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self._skipping = 0  # a head left open must not swallow the body
        if tag in SKIPPED_TAGS:
            self._skipping += 1
        if tag in BLOCK_TAGS:
            self._break()
        if tag == "a":
            anchor = {"href": dict(attrs).get("href") or "", "text": "", "alt": ""}
            self._open.append(anchor)
            self._items += [anchor, ""]
        if tag == "img" and self._open:
            for anchor in self._open:
                anchor["alt"] = anchor["alt"] or (dict(attrs).get("alt") or "")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self._skipping = max(0, self._skipping - 1)
        if tag == "a" and self._open:
            self._open.pop()
        if tag in BLOCK_TAGS:
            self._break()

    def _break(self):
        if self._open:
            for anchor in self._open:
                anchor["text"] += " "
        else:
            self._items.append("")

    def handle_data(self, data):
        if self._skipping:
            return
        if self._open:
            for anchor in self._open:
                anchor["text"] += data
        else:
            self._items[-1] += data

    def items(self) -> list[str | Link]:
        out = []
        for item in self._items:
            if isinstance(item, dict):
                text = _clean(item["text"])
                out.append(Link(item["href"].strip(), text or _clean(item["alt"]), not text
                                and bool(_clean(item["alt"]))))
            elif _clean(item):
                out.append(_clean(item))
        return out


def _record(record: Path, line: dict) -> None:
    """Append `line` as JSON to `record`; a failed write is ignored (the record is a
    convenience for #109)."""
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        with record.open("a") as file:
            file.write(json.dumps(line) + "\n")
    except OSError:
        pass


def preview(intake: Intake, html: str | None, text: str, record: Path, *,
            hold: Callable[[dict[str, str]], None] | None = None) -> dict:
    """The preview answer for a pasted mail (design.md → API, without `screening`): the
    finder's entries, each with the stored posting that has its link (`duplicate`), the hand
    outcome of its link in the list of unsettled links (`settled`: `{outcome}` with `closed` or
    `unreachable`, else `null`; always `null` with a `duplicate`, so a stored link reads as
    stored), whether its host is login-walled and `resolution_error` (`null`). A locked entry
    (its tracking link led to no posting) has `url` `null`, its `resolution_error` code, no
    marks and no lookups. The policy pack is read once, so a tracking host saved just before
    counts. The stored postings and the list are read once. A list that cannot be read marks
    no entry and is logged by its exception type; the run start then refuses the list. One
    line per preview is appended to `record` (design.md → Record for #109), a `failed` line
    when the finder fails; a failed write is ignored. `hold` receives the login addresses of the
    entries by link key (`normalize_url`), once and last, so a preview that raises hands over
    none; it keeps them in memory only. The answer and the record never hold an address. An
    entry whose address `hold` receives is not `login_walled`, because a run can read it. Raises
    `FinderError`."""
    pack = read_policy_pack(intake.root)  # once per mail, so a saved list counts at once
    try:
        found = find_postings(html, text, model=intake.model, guard=intake.guard,
                              tracking_hosts=pack.tracking_hosts or [])
    except FinderError as error:
        _record(record, {"at": datetime.now(UTC).isoformat(), "failed": str(error)})
        raise
    postings = intake.postings()
    by_key = {normalize_url(url): posting_id
              for posting_id, posting in postings.items() for url in posting.urls}
    try:
        settled = hand_settled(intake.root)
    except DataRepositoryError as error:  # the run start refuses the list too, so mark nothing
        log.warning("alert mail preview: the list of unsettled links was not read (%s)",
                    type(error).__name__)
        settled = {}
    walled = login_wall_hosts(pack)
    logins: dict[str, str] = {}
    for entry in found.entries if hold else []:  # without `hold` the app keeps none
        if entry.login:
            logins.setdefault(normalize_url(entry.url), entry.login)
    entries = []
    for entry in found.entries:
        if entry.resolution_error:  # no link: nothing to look up, nothing to pick
            entries.append({"url": None, "title": entry.title, "ambiguous": False,
                            "duplicate": None, "settled": None, "login_walled": False,
                            "resolution_error": entry.resolution_error})
            continue
        key = normalize_url(entry.url)
        posting_id = by_key.get(key)
        outcome = None if posting_id else settled.get(key)
        entries.append({
            "url": entry.url, "title": entry.title, "ambiguous": entry.ambiguous,
            "duplicate": {"posting_id": posting_id, "title": postings[posting_id].title}
            if posting_id else None,
            "settled": {"outcome": outcome.outcome} if outcome else None,
            "login_walled": is_login_walled(entry.url, walled) and key not in logins,
            "resolution_error": None})
    line = {"at": datetime.now(UTC).isoformat(), "read_by": found.read_by, "hosts": found.hosts,
            "entries": len(found.entries), "held": found.held,
            "model_skipped": found.model_skipped}
    _record(record, line)
    if hold:
        hold(logins)
    return {"entries": entries, "read_by": found.read_by, "unread_hosts": found.unread_hosts,
            "held": found.held, "model_skipped": found.model_skipped,
            "truncated": found.truncated}
