"""Storing a submitted posting: screening, per-field filling, ID allocation, corrections and
release (`design.md` → Intake, Content guard)."""

import io
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, create_model
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from jobadvaisor.data.loader import load, write_gate
from jobadvaisor.data.models import (
    Availability,
    PolicyPack,
    Posting,
    UnsettledOutcome,
    slug,
    stored_with,
)
from jobadvaisor.data.writer import (
    create_posting,
    read_posting,
    read_unsettled_links,
    update_posting,
)
from jobadvaisor.intake.company_facts import look_up
from jobadvaisor.intake.duplicates import Duplicate, duplicate_of, normalize_url
from jobadvaisor.intake.fetch import FetchError
from jobadvaisor.intake.ladder import (
    Attempt,
    LadderResult,
    closed_rules_of,
    fetch_posting,
    is_gone,
    login_wall_hosts,
    read_through_login,
)
from jobadvaisor.intake.loop import run_intake_loop
from jobadvaisor.tools.extraction import UNKNOWN
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.tools.prompts import DATA_RULE, data_block

FIELDS = {
    "title": "The role's title as the posting names it",
    "company": "The hiring employer as the posting names it",
    "location_raw": "The place of work as the posting states it, e.g. a city or \"Remote\"",
}
INSTRUCTIONS = ("You read one job posting and name the fields below exactly as the posting "
                "states them. Answer \"unknown\" for a field the posting does not state. "
                + DATA_RULE.format(tag="posting"))
# ponytail: one process; a second app process would need a file lock
_STORE_LOCK = threading.Lock()
log = logging.getLogger(__name__)


class NoPostingTextError(ValueError):
    """A submission yields no posting text; the message tells the user what to do instead."""


@dataclass(frozen=True)
class Intake:
    """What intake needs: the data repository root, the `intake` chat model and the content
    guard. `loop_model` runs the intake loop (default: `model`); `search` answers the loop's
    web searches, `None` while no search provider is configured."""

    root: Path
    model: BaseChatModel
    guard: ContentGuard
    loop_model: BaseChatModel | None = None
    search: Callable[[str], str] | None = None

    def postings(self) -> dict[str, Posting]:
        """Every stored posting by ID, as the data repository holds it now."""
        return load(self.root).postings


def read_policy_pack(root: Path) -> PolicyPack:
    """`policy-pack.json` under `root` as the file on disk holds it now."""
    return PolicyPack.model_validate_json((root / "policy-pack.json").read_text(), strict=True)


@dataclass(frozen=True)
class LoginRead:
    """The login address of an entry (ADR 0025) and `clean`, which turns the address a read
    ends at into a cleaned link (`alert_mail.clean_link`, which imports this module). The
    address is a login to the user's account, so the repr leaves it out."""

    address: str = field(repr=False)
    clean: Callable[[str], str]


def find_posting(intake: Intake, url: str, hints: dict[str, str] | None = None, *,
                 search_if_gone: bool = True,
                 login: LoginRead | None = None) -> LadderResult:
    """The posting behind `url`: the fetch ladder first, then the intake loop when no step
    yielded posting text, with the fields the user supplied as `hints`. Without
    `search_if_gone`, a `url` answering gone (`is_gone`: 404, 410 or a closed page) ends there,
    with no loop. Login-walled hosts and closed rules come from the data repository's policy
    pack; the closed rules hold for the ladder and the loop's own fetches.

    With `login`, the step `login` comes before the ladder, also on a login-walled host: the
    page read through the login address ends the search, and a failed read adds its attempt
    on `url` with a fixed reason (`read_through_login`). The later steps never get the
    address."""
    pack = read_policy_pack(intake.root)
    walled = login_wall_hosts(pack)
    with closed_rules_of(pack):
        attempts = []
        if login:
            try:
                page = read_through_login(login.address, url, login.clean)
                return LadderResult(page, [Attempt("login", url, "ok")])
            except FetchError as error:
                attempts = [Attempt("login", url, str(error))]
        result = fetch_posting(url, walled)
        result = LadderResult(result.page, attempts + result.attempts)
        if result.page is not None:
            return result
        if not search_if_gone and is_gone([vars(a) for a in result.attempts], url):
            return result
        return run_intake_loop(url, result.attempts, walled, intake.loop_model or intake.model,
                               intake.guard, search=intake.search, hints=hints)


@dataclass(frozen=True)
class Submission:
    """Posting text from one source, with any field values the source itself supplied.
    `urls` holds the submitted URL first, then any alternative source used. A `url`
    submission is stored with an availability set by a check at intake: closed when `closed`
    (the page showed a closed rule's text marker beside the posting text), else available.
    Text and PDF submissions are stored never checked; their `urls` hold at most the open link
    the user added the text for
    (`openspec/changes/archive/2026-12-17-215-open-link-as-text/design.md` D3)."""

    text: str
    source_type: Literal["url", "text", "pdf"]
    urls: list[str] = field(default_factory=list)
    supplied: dict[str, str] = field(default_factory=dict)
    closed: bool = False


def store_posting(intake: Intake, submission: Submission,
                  now: datetime | None = None) -> tuple[str, Posting]:
    """Screen, fill and store `submission` as a new posting; returns its ID and the posting.

    With a classifier configured, the supplied fields and text are screened first; a flagged
    posting reaches no model, so its missing fields stay "unknown". Otherwise every missing
    field is filled by one `intake` structured-output call (none when all are supplied).
    Raises `NoPostingTextError` for empty text.
    """
    posting, base_id = _prepare(intake, submission, now)
    return create_posting(intake.root, base_id, posting), posting


class PostingNotFoundError(Exception):
    """No fetch attempt yielded the posting behind a URL; `attempts` lists them as dicts.
    `closed` is true when the submitted URL itself is gone (`is_gone`: 404, 410, a closed
    redirect or a closed notice) and the intake loop found the posting nowhere else."""

    def __init__(self, attempts: list[dict], closed: bool = False):
        super().__init__("no attempt yielded the posting")
        self.attempts, self.closed = attempts, closed


class HandSettledError(Exception):
    """The submitted link is settled by hand in the list of unsettled links, so `add_from_url`
    did not fetch it. `outcome` is the hand outcome, `closed` or `unreachable`. A link that is
    stored as a posting never raises this: the stored posting is returned first."""

    def __init__(self, outcome: Literal["closed", "unreachable"]):
        super().__init__(f"the link is settled by hand ({outcome})")
        self.outcome = outcome


def hand_settled(root: Path) -> dict[str, UnsettledOutcome]:
    """The hand outcome of every row of the unsettled links list under `root` that has one,
    by the link's key (`normalize_url`); empty without a list. Raises `DataRepositoryError`
    for an unreadable or invalid list file."""
    return {normalize_url(row.url): row.settled
            for row in read_unsettled_links(root).links if row.settled}


def add_from_url(
    intake: Intake, url: str, supplied: dict[str, str] | None = None, *,
    search_if_gone: bool = True, allow_text_duplicate: bool = False,
    login: LoginRead | None = None,
) -> tuple[str, Posting, Duplicate | None, list]:
    """Store the posting behind `url` (an http(s) address) unless a stored one has that URL.

    Returns `(posting_id, posting, duplicate, attempts)`: `duplicate` names why a stored
    posting was returned instead and how alike its text is (`None` for a new one), `attempts`
    are the fetch ladder's steps as dicts (empty when the URL was already stored, so nothing
    was fetched). A duplicate by text gets the link added and may be reopened
    (`add_submission`). A new posting whose company has no record gets its facts looked up
    (`look_up`, best effort). Without `search_if_gone`, a gone `url` is not looked for elsewhere
    (`find_posting`). With `allow_text_duplicate`, a stored posting with the same or a similar
    text is no duplicate, and only a URL a posting was stored with (`stored_with`) is found
    without a fetch: an added link is fetched again, stored as a new posting and leaves the
    posting it was added to (`add_submission`). A page that shows a closed rule's text marker
    beside its posting text is stored closed (`Submission.closed`). Raises
    `PostingNotFoundError` when no attempt yielded the posting (with `closed` when `url` is
    gone), `NoPostingTextError` for empty posting text.

    A link settled by hand (`hand_settled`) is not fetched: after the duplicate check, so a
    stored posting is returned first, and before `find_posting`, also with
    `allow_text_duplicate`, the call raises `HandSettledError` with its outcome. The check covers
    `url` only, not a redirect target or another source the intake loop finds. An unreadable or
    invalid list raises its `DataRepositoryError` and nothing is fetched.

    `login` is the login address held for `url`: after both checks, the page is read through it
    first (`find_posting`). A posting read that way has `url` as its only link.
    """
    supplied = supplied or {}
    if found := duplicate_of(_compared(intake.postings(), allow_text_duplicate), urls=[url]):
        return found.posting_id, read_posting(intake.root, found.posting_id), found, []
    if settled := hand_settled(intake.root).get(normalize_url(url)):
        raise HandSettledError(settled.outcome)
    result = find_posting(intake, url, supplied, search_if_gone=search_if_gone,
                          login=login)
    attempts = [vars(attempt) for attempt in result.attempts]
    if result.page is None:
        raise PostingNotFoundError(attempts, closed=is_gone(attempts, url))
    submission = Submission(result.page.text, "url", posting_urls(url, result.page.url),
                            result.page.supplied | supplied, result.page.closed)
    posting_id, posting, duplicate = add_submission(
        intake, submission, allow_text_duplicate=allow_text_duplicate)
    if duplicate is None:  # after the write: a lookup never sits between a posting and its file
        look_up(intake.root, posting.company, result.page.company_url)
    return posting_id, posting, duplicate, attempts


def posting_urls(submitted: str, page_url: str) -> list[str]:
    """The `urls` of a posting found through `submitted`: that URL first, then the address the
    text came from (a redirect target or an alternative source) when it is another address
    after `normalize_url`, so later submissions of either are found as duplicates."""
    return [submitted] + ([page_url] if normalize_url(page_url) != normalize_url(submitted)
                          else [])


def add_submission(intake: Intake, submission: Submission, *,
                   allow_text_duplicate: bool = False) -> tuple[str, Posting, Duplicate | None]:
    """The stored posting `submission` duplicates with its `Duplicate` (`duplicate_of`), or the
    newly stored one (`store_posting`) with `None`; a returned posting is as the file holds it.

    A duplicate by text of a submission with `urls` gets each of them it does not have (by
    `normalize_url`) in `urls` and `added_urls` and, for a `url` submission unless
    `submission.closed`, the availability available set by a check now, in one write;
    `reopened` is true when that changed a closed or unknown state. A text or PDF submission
    read no page, so the stored posting keeps its availability and `reopened` stays false.
    Each such add and the store re-read the repository and run the duplicate check again
    under `_STORE_LOCK` and `write_gate`, so concurrent submissions store one posting, keep
    each other's links and never add a link to a posting deleted meanwhile (that link is
    stored new). With `allow_text_duplicate` (the user's
    explicit request), only a URL a posting was stored with (`stored_with`) is a duplicate;
    the new posting's URLs then leave every posting they were added to, whose availability
    stays; when that fails, the failure is logged and the new posting is still returned, its
    links left on both (`_detach`)."""
    text = None if allow_text_duplicate else submission.text
    postings = intake.postings()
    found = duplicate_of(_compared(postings, allow_text_duplicate), urls=submission.urls,
                         text=text)
    if found and (found.reason == "url" or not submission.urls):
        return found.posting_id, postings[found.posting_id], found
    if found:
        with _STORE_LOCK, write_gate:
            if added := _recheck(intake, submission, allow_text_duplicate):
                return added
    posting, base_id = _prepare(intake, submission)
    with _STORE_LOCK, write_gate:
        if added := _recheck(intake, submission, allow_text_duplicate):
            return added
        posting_id = create_posting(intake.root, base_id, posting)
        if allow_text_duplicate:
            _detach(intake, posting_id, posting.urls)
        return posting_id, posting, None


def _compared(postings: dict[str, Posting], stored_only: bool) -> dict[str, Posting]:
    """`postings` as the duplicate check compares them: with `stored_only`, each with only the
    URLs it was stored with (`stored_with`)."""
    if not stored_only:
        return postings
    return {posting_id: posting.model_copy(update={"urls": stored_with(posting)})
            for posting_id, posting in postings.items()}


def _recheck(intake: Intake, submission: Submission,
             stored_only: bool) -> tuple[str, Posting, Duplicate] | None:
    """The duplicate check run again on the repository as it is now (caller holds
    `_STORE_LOCK` and `write_gate`): a duplicate by URL or of a submission without URLs as it
    stands, a duplicate by text with the submission's new URLs added (`add_submission`), or
    `None` when there is none."""
    postings = intake.postings()
    found = duplicate_of(_compared(postings, stored_only), urls=submission.urls,
                         text=None if stored_only else submission.text)
    if found is None:
        return None
    posting = postings[found.posting_id]
    have = {normalize_url(url) for url in posting.urls}
    new = [url for url in submission.urls if normalize_url(url) not in have]
    if found.reason == "url" or not new:
        return found.posting_id, posting, found
    updates: dict[str, object] = {"urls": posting.urls + new,
                                  "added_urls": (posting.added_urls or []) + new}
    reopened = False
    if submission.source_type == "url" and not submission.closed:  # a text or PDF read no page
        reopened = posting.availability is not None and posting.availability.state != "available"
        updates["availability"] = Availability(
            state="available", set_at=datetime.now(UTC), set_by="check").model_dump(mode="json")
    written = update_posting(intake.root, found.posting_id, updates)
    return found.posting_id, written, found._replace(reopened=reopened)


def _detach(intake: Intake, new_id: str, urls: list[str]) -> None:
    """Remove `urls` (by `normalize_url`) of the new posting `new_id` from `urls` and
    `added_urls` of every stored posting they were added to, one write per posting; its
    availability stays. Never raises: a failed read or write is logged (its type, `new_id` and
    the posting it stopped at, no link) and leaves the links not yet detached on both postings
    (`design.md` D5)."""
    keys = {normalize_url(url) for url in urls}
    at = "reading the postings"
    try:
        for posting_id, posting in intake.postings().items():
            moved = [url for url in posting.added_urls or [] if normalize_url(url) in keys]
            if moved:
                at = posting_id
                kept = [url for url in posting.added_urls if url not in moved]
                update_posting(intake.root, posting_id, {
                    "urls": [url for url in posting.urls if url not in moved],
                    "added_urls": kept or None})
    except Exception as failure:  # the new posting is stored; the add must answer it
        log.warning("posting %s is stored, but detaching its links stopped at %s (%s)",
                    new_id, at, type(failure).__name__)


def _prepare(intake: Intake, submission: Submission,
             now: datetime | None = None) -> tuple[Posting, str]:
    text = submission.text.strip()
    if not text:
        raise NoPostingTextError("the submission holds no posting text; paste the text instead")
    supplied = {name: value.strip() for name, value in submission.supplied.items()
                if name in FIELDS and value and value.strip()}
    guard = None
    if intake.guard.classifier is not None:
        guard = intake.guard.screen(
            "\n".join(supplied.get(name, "") for name in FIELDS) + "\n\n" + text)
    filled = {} if guard and guard.flagged else fill_fields(text, list(FIELDS.keys() - supplied),
                                                            intake.model)
    added_at = now or datetime.now(UTC)
    fields = {name: supplied.get(name) or filled.get(name) or UNKNOWN for name in FIELDS}
    # Intake from a link read the posting from a page, which is what a check calls available;
    # pasted text and a PDF were fetched from nowhere, so they stay never checked.
    availability = None if submission.source_type != "url" else Availability(
        state="closed" if submission.closed else "available", set_at=added_at, set_by="check")
    posting = Posting(schema_version="2", text=text, source_type=submission.source_type,
                      urls=submission.urls, added_at=added_at, guard=guard,
                      availability=availability, **fields)
    return posting, posting_id_base(added_at, fields["company"], fields["title"])


def fill_fields(text: str, missing: list[str], model: BaseChatModel) -> dict[str, str]:
    """Field name → value for each of `missing` ("title", "company", "location_raw"), read from
    `text` by one structured-output call; "unknown" where the posting does not say. No call
    when nothing is missing."""
    if not missing:
        return {}
    missing = [name for name in FIELDS if name in missing]
    schema: type[BaseModel] = create_model(
        "PostingFields", **{name: (str, Field(description=FIELDS[name])) for name in missing})
    result = model.with_structured_output(schema).invoke([
        SystemMessage(INSTRUCTIONS), HumanMessage(data_block("posting", text))])
    return {name: value.strip() or UNKNOWN
            for name, value in result.model_dump().items()}


def pdf_text(data: bytes) -> str:
    """The text of every page of a PDF, joined by blank lines. Raises `NoPostingTextError` for
    a file that is no readable PDF or holds no text (a scan)."""
    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except (PyPdfError, ValueError, OSError):
        text = ""
    if not text:
        raise NoPostingTextError("the PDF holds no readable text; paste the posting text instead")
    return text


def posting_id_base(added_at: datetime, company: str, title: str) -> str:
    """`<YYYYMMDD>-<company>-<title>` in `a-z0-9-`, at most 61 characters, so a `-NN`
    collision suffix still fits the 64 of `POSTING_ID_PATTERN`. Umlauts become ae, oe, ue, ss."""
    return f"{added_at:%Y%m%d}-{slug(' '.join((company, title)))}"[:61].rstrip("-")


class NotFlaggedError(ValueError):
    """A release was asked for a posting the content guard did not flag."""


def amend_posting(root: Path, posting_id: str, corrections: dict[str, str], release: bool,
                  now: datetime | None = None, *,
                  availability: Literal["available", "closed"] | None = None) -> Posting:
    """Store the user's corrections of title, company or location and, with `release`, release
    a flagged posting by setting `guard.released_at`, in one write; returns the posting.
    `availability` is the user's hand setting: `"available"` or `"closed"` replaces whatever
    is stored (set by the user at `now`); the next check replaces it in turn. Raises
    `NotFlaggedError` for a release of an unflagged posting, `ValueError` for an unknown
    posting."""
    updates: dict[str, object] = dict(corrections)
    if availability:
        updates["availability"] = Availability(
            state=availability, set_at=now or datetime.now(UTC), set_by="user"
        ).model_dump(mode="json")
    if release:
        guard = read_posting(root, posting_id).guard
        if guard is None or not guard.flagged:
            raise NotFlaggedError(f"posting {posting_id} is not flagged by the content guard")
        updates["guard"] = guard.model_copy(update={"released_at": now or datetime.now(UTC)}) \
            .model_dump(mode="json", exclude_none=True)
    return update_posting(root, posting_id, updates)
