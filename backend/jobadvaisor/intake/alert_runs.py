"""The background run of the entries chosen from an alert mail
(`openspec/changes/archive/2026-11-16-alert-mail-intake/design.md` → Run): one entry after the
other through the normal intake of a link, one run at a time, run state in memory only (a
restart forgets it). Every run keeps the list of unsettled links in the data repository
(`openspec/changes/archive/2026-11-27-182-unsettled-links-list/design.md` D3): its links wait
from the start, each ended entry settles or keeps its row, and the end turns the links it did
not reach `not_reached`. A link the user settled by hand (`settle`) is never fetched:
`start` marks its entries `settled`, and the run skips them without a fetch, a throttle wait or
a list write. The lock guards the run state only and is never held while `write_gate` is taken;
the intake and every list write run outside it."""

import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from jobadvaisor.data.models import (
    MAX_UNSETTLED_REASON,
    MAX_UNSETTLED_TITLE,
    LockedEntry,
    UnsettledAttempt,
    UnsettledLink,
    UnsettledLinks,
    UnsettledOutcome,
)
from jobadvaisor.data.writer import read_unsettled_links, update_unsettled_links
from jobadvaisor.intake.alert_mail import clean_link, title_key
from jobadvaisor.intake.company_facts import HOST_SPACING_SECONDS, Throttle
from jobadvaisor.intake.duplicates import normalize_url
from jobadvaisor.intake.fetch import (
    REFUSED_TRACKING,
    excluded,
    excluded_hosts,
    guarded_link,
    host_throttle,
)
from jobadvaisor.intake.ladder import gone_disputed
from jobadvaisor.intake.postings import (
    Intake,
    LoginRead,
    PostingNotFoundError,
    add_from_url,
    read_policy_pack,
)

log = logging.getLogger(__name__)
Source = Literal["mailbox", "paste"]


class AlertRunBusyError(Exception):
    """Another alert run is computing; `run_id` names it."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        super().__init__(f"alert run {run_id} is still computing")


class RunNotRunningError(Exception):
    """The run is `done`, `failed` or `cancelled`, so it takes no cancel."""


class LinkInRunError(Exception):
    """The link is `waiting` in the list while a run computes, so it cannot be removed."""


@dataclass(frozen=True)
class RunEntry:
    """A chosen entry: its cleaned link, its title from the mail, `force` when the user asked
    to store a text duplicate anyway, and `tracking` when the submitted or the cleaned link is
    on a listed tracking host (`tracking_entry`)."""

    url: str
    title: str
    force: bool = False
    tracking: bool = False


class PastedLogins:
    """The login addresses of the newest pasted preview (`alert_mail.preview`), by link key
    (`normalize_url`), in memory only. Each address is a login to the user's account, so the
    repr shows their number only."""

    def __init__(self):
        self._lock = threading.Lock()
        self._generation = 0
        self._logins: dict[str, str] = {}

    def __repr__(self) -> str:
        return f"PastedLogins({len(self._logins)} held)"

    def begin(self) -> int:
        """Drop the held addresses, because a new pasted preview starts, and return the
        generation number that preview passes to `replace`."""
        with self._lock:
            self._generation += 1
            self._logins = {}
            return self._generation

    def replace(self, generation: int, logins: dict[str, str]) -> None:
        """Hold `logins` (link key → login address) of the preview that `begin` gave
        `generation`. A preview that a newer one has overtaken stores nothing."""
        with self._lock:
            if generation == self._generation:
                self._logins = logins

    def take(self, entries: list[RunEntry]) -> dict[str, str]:
        """Remove the addresses of the links of `entries` and return them by link key. An entry
        without a held address, and a `tracking` entry, which no run reads, adds nothing."""
        keys = {normalize_url(entry.url) for entry in entries if not entry.tracking}
        with self._lock:
            return {key: self._logins.pop(key) for key in keys & self._logins.keys()}


TRACKING_TITLE = "Tracking-Link"  # the title of a refused submission, which shows no address


def tracking_entry(url: str, title: str, force: bool, hosts: list[str]) -> RunEntry:
    """The run entry of a submitted link `url`: its `clean_link`, with `tracking` set when `url`
    or its cleaned form is on one of `hosts` (a fixed rule can rewrite the host)."""
    cleaned = clean_link(url)
    return RunEntry(cleaned, title, force,
                    tracking=excluded(url, tuple(hosts)) or excluded(cleaned, tuple(hosts)))


def add_entry(intake: Intake, entry: RunEntry, login: str | None = None) -> dict:
    """Put one entry through `add_from_url` with `guarded_link` set to its link and
    `excluded_hosts` to the policy pack's tracking hosts, and return its outcome. An entry on
    such a host is not fetched: `{state: "failed", reason: "tracking host"}`. Otherwise:
    `{state: "stored", posting_id}`, `{state: "duplicate", posting_id,
    duplicate_by, similarity}` (`similarity` in whole percent, `null` for a duplicate by URL;
    a duplicate by text got the link added, `add_submission`), `{state: "closed", attempts}`
    when the link is gone and no other source holds the posting, or `{state: "failed"}` with
    the ladder's `attempts` (and `unclear: true` when the link answered 404 or 410 but another
    answer disputes it, `gone_disputed`) or a `reason` (a `ValueError`'s text, else the
    exception's type name). With `entry.force`, a text duplicate is stored anyway and its link
    moved out of the posting it was added to. `login`, the login address held for the entry
    (ADR 0025), is read before the ladder (`find_posting`); no outcome names it. Never
    raises."""
    try:
        hosts = tuple(read_policy_pack(intake.root).tracking_hosts or [])
    except Exception as error:  # an unreadable pack: refuse rather than risk a tracking request
        return {"state": "failed", "reason": type(error).__name__}
    if excluded(entry.url, hosts):
        return {"state": "failed", "reason": REFUSED_TRACKING}
    token = guarded_link.set(entry.url)
    excluding = excluded_hosts.set(hosts)
    try:
        posting_id, _, duplicate, _ = add_from_url(
            intake, entry.url, allow_text_duplicate=entry.force,
            login=LoginRead(login, clean_link) if login else None)
    except PostingNotFoundError as error:
        outcome = {"state": "closed" if error.closed else "failed", "attempts": error.attempts}
        if gone_disputed(error.attempts, entry.url):
            outcome["unclear"] = True
        return outcome
    except ValidationError as error:  # a ValueError, but its text is multi-line
        return {"state": "failed", "reason": type(error).__name__}
    except ValueError as error:  # includes NoPostingTextError
        return {"state": "failed", "reason": str(error)}
    except Exception as error:  # one entry never stops the run
        return {"state": "failed", "reason": type(error).__name__}
    finally:
        excluded_hosts.reset(excluding)
        guarded_link.reset(token)
    if duplicate is None:
        return {"state": "stored", "posting_id": posting_id}
    return {"state": "duplicate", "posting_id": posting_id, "duplicate_by": duplicate.reason,
            "similarity": duplicate.similarity}


def keep_locked(root: Path, entries: list[tuple[str, str]]) -> None:
    """Add each `(title, reason)` of `entries`, the locked entries of handled mailbox mails, to
    the list's `locked` entries, unless an entry with the same `title_key` is already there (the
    first of a repeated title wins). A title is cut to `MAX_UNSETTLED_TITLE` before it is
    compared, as it is stored. Writes nothing without a new entry. Raises like
    `update_unsettled_links`."""
    now = datetime.now(UTC)

    def change(current: UnsettledLinks) -> UnsettledLinks:
        kept = list(current.locked or [])
        seen = {title_key(entry.title) for entry in kept}
        for title, reason in entries:
            stored = title[:MAX_UNSETTLED_TITLE]  # compared as stored, so a retry adds no twin
            if title_key(stored) not in seen:
                seen.add(title_key(stored))
                kept.append(LockedEntry(title=stored, reason=reason, added_at=now))
        return current.model_copy(update={"locked": kept or None})
    if entries:
        update_unsettled_links(root, change)


def _locked(links: UnsettledLinks) -> list[dict]:
    """The locked entries of `links` as the API serves them, `{title, reason, added_at}`,
    newest first."""
    return [entry.model_dump(mode="json") for entry in
            sorted(links.locked or [], key=lambda entry: entry.added_at, reverse=True)]


def _rows(links: UnsettledLinks) -> dict[str, UnsettledLink]:
    """The rows of `links` by their link's key (`normalize_url`); of a key repeated by a hand
    edit, the first row."""
    rows: dict[str, UnsettledLink] = {}
    for row in links.links:
        rows.setdefault(normalize_url(row.url), row)
    return rows


def _taken(current: UnsettledLinks, entries: list[RunEntry], source: Source,
           now: datetime, skipped: dict[str, UnsettledOutcome],
           refused: set[int] | None = None) -> UnsettledLinks:
    """`current` as a run of `entries` starts: every row still `waiting` (a run lost in a
    restart) turns `not_reached`, then each distinct link of `entries` waits, a new row with
    `tries: 0` and `added_at: now`, an existing one with the entry's title and all else kept.
    A row settled by hand stays untouched (no `waiting`, no new title); its key and outcome
    go into `skipped`, which the caller reads after the write. A `tracking` entry without a
    row gets none: its index goes into `refused`, which the caller reads after the write (an
    entry with a row is a retry and waits like any other)."""
    rows = {key: row.model_copy(update={"state": "not_reached"}) if row.state == "waiting"
            else row for key, row in _rows(current).items()}
    seen = set()
    for index, entry in enumerate(entries):
        key = normalize_url(entry.url)
        if entry.tracking and key not in rows:
            if refused is not None:
                refused.add(index)
            continue
        if key in seen:
            continue
        seen.add(key)
        if key in rows and rows[key].settled:
            skipped[key] = rows[key].settled
            continue
        title = entry.title[:MAX_UNSETTLED_TITLE]
        rows[key] = rows[key].model_copy(update={"state": "waiting", "title": title}) \
            if key in rows else UnsettledLink(url=entry.url, title=title, source=source,
                                              state="waiting", tries=0, added_at=now)
    return current.model_copy(update={"links": list(rows.values())})


TAILED = ("connection failed", "browser failed", "fetch failed")  # outcomes stored as prefix


def _bare(outcome: str) -> str:
    """`outcome` without the variable tail of the `TAILED` outcomes, whose text can name the
    address a step fetched (the browser's message names the redirect it navigated)."""
    return next((prefix for prefix in TAILED if outcome.startswith(prefix)), outcome)


def _settled(current: UnsettledLinks, *, entry: RunEntry, outcome: dict, source: Source,
             now: datetime) -> UnsettledLinks:
    """`current` once `entry` ended with `outcome` (`add_entry`) at `now`: `stored`,
    `duplicate` and `closed` drop the link's row; `failed` makes it `unclear` (with
    `unclear: true`) or `unread`, counts one try, and keeps the attempts as `{step, outcome}`
    (`_bare`) and the reason cut to `MAX_UNSETTLED_REASON`. A row missing for a failed link (a
    hand edit removed it) is created with `source`."""
    rows = _rows(current)
    key = normalize_url(entry.url)
    if outcome["state"] != "failed":
        rows.pop(key, None)
    else:
        row = rows.get(key) or UnsettledLink(
            url=entry.url, title=entry.title[:MAX_UNSETTLED_TITLE], source=source,
            state="waiting", tries=0, added_at=now)
        rows[key] = row.model_copy(update={
            "state": "unclear" if outcome.get("unclear") else "unread",
            "tries": row.tries + 1, "last_tried_at": now,
            "attempts": [UnsettledAttempt(step=attempt["step"], outcome=_bare(attempt["outcome"]))
                         for attempt in outcome.get("attempts", [])],
            "reason": (outcome.get("reason") or "")[:MAX_UNSETTLED_REASON] or None})
    return current.model_copy(update={"links": list(rows.values())})


def _ended(current: UnsettledLinks, *, keys: set[str],
           unwritten: dict[str, tuple[RunEntry, dict, datetime]],
           source: Source) -> UnsettledLinks:
    """`current` once a run over the links `keys` has ended: the outcomes whose own write
    failed (`unwritten`: link key → entry, outcome, end time) are applied now (`_settled`), and
    every row of `keys` still `waiting` turns `not_reached`. Rows of other links stay as they
    are."""
    for entry, outcome, at in unwritten.values():
        current = _settled(current, entry=entry, outcome=outcome, source=source, now=at)
    rows = _rows(current)
    for key in keys & rows.keys():
        if rows[key].state == "waiting":
            rows[key] = rows[key].model_copy(update={"state": "not_reached"})
    return current.model_copy(update={"links": list(rows.values())})


class AlertRuns:
    """Starts and reads alert runs into `intake`, one at a time, run state in memory only, and
    keeps the list of unsettled links of `intake.root` (`start`). Every
    request of a run's intake waits on `throttle` (default: one request per host per
    `HOST_SPACING_SECONDS`) through `fetch.host_throttle`; tests pass one on a fake clock."""

    def __init__(self, intake: Intake, throttle: Throttle | None = None):
        self._intake, self._root = intake, intake.root
        self._throttle = throttle or Throttle(HOST_SPACING_SECONDS)
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._lock = threading.Lock()
        self._state: dict[str, dict] = {}
        self._computing: str | None = None
        self._held: frozenset[str] = frozenset()  # link keys of the computing run
        # link key → login address of the computing run's entries not reached yet: never in
        # `_state`, which `read` answers
        self._logins: dict[str, str] = {}

    def start(self, entries: list[RunEntry], *, source: Source,
              logins: Callable[[list[RunEntry]], dict[str, str]] | None = None) -> str:
        """Add `entries` in the background and return the run's ID at once. Raises
        `AlertRunBusyError` while another run computes. Once the slot is claimed, and outside
        this object's lock, the list of unsettled links is written in one change (`_taken`):
        leftover `waiting` rows turn `not_reached`, and each link of `entries` waits, a new one
        listed with `source`. When that write raises (`DataRepositoryError` for an unreadable,
        invalid or unwritable file), the slot is freed, nothing starts and the error propagates.
        From the claim on, the run holds the keys of its links (`_holding`). The same write
        reports the links settled by hand (`_taken` leaves their rows untouched): after it, under
        the lock and before the worker is submitted, the run gives each entry with such a link
        `state: "settled"` and `settled: {outcome}` and no longer holds the link, so the user can
        undo it while the run computes. The lock is
        released first because a backup can hold `write_gate` for seconds and `read` must not
        wait for it. Each fetched entry then settles or keeps its row (`_settled`; a failed
        write is logged and retried at the end), and the end of the run (after the last entry,
        a cancel or a crash, before the slot is freed) applies those retries and turns this
        run's rows still `waiting` `not_reached` (`_ended`); a failure there is logged by its
        type and never keeps the slot.

        `logins` hands over the login addresses held for `entries`, by link key. The run asks for
        them once, after the start write, so a refused start leaves them with their preview. The
        run drops each address when it reads its entry (`add_entry`) and the rest when it ends."""
        run_id = uuid.uuid4().hex
        with self._lock:
            if self._computing:
                raise AlertRunBusyError(self._computing)
            self._computing = run_id
            self._held = frozenset(normalize_url(entry.url) for entry in entries)
            self._state[run_id] = {
                "run_id": run_id, "status": "running", "error": None,
                "cancel_requested": False, "total": len(entries),
                "entries": [{"url": "", "title": TRACKING_TITLE, "state": "waiting"} if e.tracking
                            else {"url": e.url, "title": e.title, "state": "waiting"}
                            for e in entries]}
        try:
            now = datetime.now(UTC)
            skipped: dict[str, UnsettledOutcome] = {}
            refused: set[int] = set()

            def change(current: UnsettledLinks) -> UnsettledLinks:
                refused.clear()  # the change may run again on a retried write
                return _taken(current, entries, source, now, skipped, refused)

            update_unsettled_links(self._root, change)
            held_logins = logins(entries) if logins else {}
            with self._lock:  # a settled row is not `waiting`, so the run does not hold its link
                self._held = frozenset(  # a refused entry's link stays held for another entry
                    normalize_url(entry.url) for index, entry in enumerate(entries)
                    if index not in refused) - frozenset(skipped)
                self._logins = held_logins
                for index, shown in enumerate(self._state[run_id]["entries"]):
                    entry = entries[index]
                    if index in refused:  # its address never shows: no link, a fixed title
                        shown |= {"state": "failed", "reason": REFUSED_TRACKING}
                        continue
                    shown |= {"url": entry.url, "title": entry.title}  # a retry shows its row
                    if outcome := skipped.get(normalize_url(entry.url)):
                        shown |= {"state": "settled", "settled": {"outcome": outcome.outcome}}
            self._executor.submit(self._run, run_id, entries, source)
        except Exception:
            with self._lock:
                self._computing, self._held, self._logins = None, frozenset(), {}
                del self._state[run_id]
            raise
        return run_id

    def current(self) -> str | None:
        """The ID of the computing run, or `None`."""
        with self._lock:
            return self._computing

    def _holding(self) -> tuple[str | None, frozenset[str]]:
        """The computing run's ID and the keys (`normalize_url`) of its links, read together;
        `(None, frozenset())` while none computes."""
        with self._lock:
            return self._computing, self._held

    def unsettled(self) -> dict:
        """The list of unsettled links as the API serves it: `{links, run_id}`, `run_id` the
        computing run or `None`, `links` newest activity first (`settled.at` for a row settled
        by hand, else `last_tried_at`, else `added_at`), each `{url, title, source, state,
        tries, added_at, last_tried_at, attempts, reason, settled, in_run}` with `settled`
        `{outcome, at}` or `None`. A `waiting` row reads `in_run: true` while the computing run
        holds its link, and `not_reached` otherwise (a process that died mid-run, or a row a
        lost run left before the start write of the computing one). Raises
        `DataRepositoryError` for an unreadable or invalid file."""
        links = read_unsettled_links(self._root)  # first: a run ending meanwhile reads as ended
        run_id, held = self._holding()
        answer = []
        for key, row in sorted(_rows(links).items(), reverse=True, key=lambda item: (
                item[1].settled.at if item[1].settled else
                item[1].last_tried_at or item[1].added_at)):
            shown = row.model_dump(mode="json") | {"in_run": False}
            if row.state == "waiting":
                shown |= {"in_run": True} if key in held else {"state": "not_reached"}
            answer.append(shown)
        return {"links": answer, "run_id": run_id, "locked": _locked(links)}

    def _refuse_held(self, url: str, row: UnsettledLink | None) -> None:
        """Raise `LinkInRunError` when `row`, the row of `url`, is `waiting` and the computing
        run holds its link (`_holding`): the one condition of `remove`, `settle` and
        `waiting`."""
        run_id, held = self._holding()
        if row is not None and row.state == "waiting" and normalize_url(url) in held:
            raise LinkInRunError(f"{url} is still in alert run {run_id}")

    def waiting(self, url: str) -> bool:
        """Whether the computing run still has to fetch `url` (compared by `normalize_url`):
        its row is `waiting` and the run holds the link, as `remove` and `settle` refuse it.
        Read-only. False for an ended link, a link of no run and a link without a row. Raises
        `DataRepositoryError` for an unreadable or invalid file."""
        row = _rows(read_unsettled_links(self._root)).get(normalize_url(url))
        try:
            self._refuse_held(url, row)
        except LinkInRunError:
            return True
        return False

    def remove_locked(self, title: str) -> list[dict]:
        """Drop the locked entry of `title` (compared by `title_key`) in one change and answer
        the rest as `unsettled` serves them. Raises `KeyError` without one and
        `DataRepositoryError` for an unreadable, invalid or unwritable file."""
        key = title_key(title)

        def change(current: UnsettledLinks) -> UnsettledLinks:
            rest = [entry for entry in current.locked or [] if title_key(entry.title) != key]
            if len(rest) == len(current.locked or []):
                raise KeyError(title)
            return current.model_copy(update={"locked": rest or None})
        return _locked(update_unsettled_links(self._root, change))

    def remove(self, url: str) -> None:
        """Drop the row of `url` (compared by `normalize_url`) from the list in one change.
        Raises `KeyError` without a row and `LinkInRunError` for a `waiting` row whose link the
        computing run holds (`_holding`, as `unsettled` reads `in_run`), decided inside that
        change (under `write_gate`, before this object's lock), so a run starting meanwhile
        cannot interleave; `DataRepositoryError` for an unreadable, invalid or unwritable file.
        Changes no posting and no mail mark."""
        key = normalize_url(url)

        def change(current: UnsettledLinks) -> UnsettledLinks:
            rows = _rows(current)
            if key not in rows:
                raise KeyError(url)
            self._refuse_held(url, rows[key])
            del rows[key]
            return current.model_copy(update={"links": list(rows.values())})
        update_unsettled_links(self._root, change)

    def settle(self, url: str, outcome: Literal["closed", "unreachable"] | None) -> None:
        """Set the hand outcome of the row of `url` (compared by `normalize_url`) to `outcome`,
        or clear it with `None` (undo), in one change under `write_gate`. A later outcome
        replaces an earlier one; `state`, `tries` and `attempts` stay, and a `waiting` row that
        no run holds turns `not_reached`, so a settled row is never `waiting`. Order of the
        checks: `KeyError` without a row; `None` on an open row returns (an undo on a second
        device succeeds, also if a retry run holds the link meanwhile); `LinkInRunError` for a
        `waiting` row whose link the computing run holds (`_holding`, as for `remove`); then the
        edit. `DataRepositoryError` for an unreadable, invalid or unwritable file. Changes no
        posting and no mail mark."""
        key = normalize_url(url)

        def change(current: UnsettledLinks) -> UnsettledLinks:
            rows = _rows(current)
            if key not in rows:
                raise KeyError(url)
            found = rows[key]
            if outcome is None and found.settled is None:
                return current
            self._refuse_held(url, found)
            changes: dict = {"settled": outcome and UnsettledOutcome(
                outcome=outcome, at=datetime.now(UTC))}
            if outcome and found.state == "waiting":
                changes["state"] = "not_reached"
            rows[key] = found.model_copy(update=changes)
            return current.model_copy(update={"links": list(rows.values())})
        update_unsettled_links(self._root, change)

    def cancel(self, run_id: str) -> str | None:
        """Ask the running run to stop; returns its ID at once. The worker looks for the request
        before each entry, so the entry it works on is finished, then the run ends `cancelled`:
        the entries it did not reach stay `waiting` in the run state (`read`), and their links
        turn `not_reached` in the list of unsettled links (`_ended`). Answers `None` for an
        unknown ID and raises `RunNotRunningError` for a run that has ended."""
        with self._lock:
            state = self._state.get(run_id)
            if state is None:
                return None
            if state["status"] != "running":
                raise RunNotRunningError(f"alert run {run_id} is {state['status']}")
            state["cancel_requested"] = True
            return run_id

    def read(self, run_id: str) -> dict | None:
        """A copy of the run's state, or `None` for an unknown ID: `run_id`, `status`
        (`running`, `done`, `failed`, `cancelled`), `error` (the exception's type name when the
        run crashed), `cancel_requested`, `total`, `done` (entries ended, closed and settled
        ones included), and `entries` in order, each `{url, title, state}` with `state` one of
        `waiting`, `running`, `stored`, `duplicate`, `closed`, `failed`, `settled`, plus the
        outcome's fields (`add_entry`); a `settled` entry (its link was settled by hand when the
        run started, so it was not fetched) carries `settled: {outcome}`. An entry whose link
        (`normalize_url`) an earlier entry already put through intake is not fetched: it carries
        that entry's outcome fields and `same_as`, the earlier entry's index. After a cancel, the
        entries not reached are `waiting`."""
        with self._lock:
            state = self._state.get(run_id)
            if state is None:
                return None
            entries = [dict(entry) for entry in state["entries"]]
            done = sum(entry["state"] in ("stored", "duplicate", "closed", "failed", "settled")
                       for entry in entries)
            return state | {"entries": entries, "done": done}

    def _run(self, run_id: str, entries: list[RunEntry], source: Source) -> None:
        """The worker of a run: each entry in order through `add_entry`, its row settled or
        kept (`_settled`), then the end (`_ended`). An entry that `start` marked `settled` is
        recorded in `seen` and skipped, with no fetch, no throttle wait and no list write; a
        later entry with its link copies it (`same_as`). Never raises."""
        status, error = "done", None
        seen: dict[str, int] = {}  # link key → index of the entry that was fetched for it
        # link key → (entry, outcome, end time) of an entry whose row could not be written
        unwritten: dict[str, tuple[RunEntry, dict, datetime]] = {}
        try:
            for index, entry in enumerate(entries):
                with self._lock:
                    if self._state[run_id]["cancel_requested"]:
                        status = "cancelled"
                        break
                with self._lock:
                    if self._state[run_id]["entries"][index]["state"] == "failed":
                        continue  # a tracking address refused at the start: no fetch, no row
                key = normalize_url(entry.url)
                if key in seen:
                    with self._lock:
                        shown = self._state[run_id]["entries"]
                        shown[index] |= {name: value for name, value in shown[seen[key]].items()
                                         if name not in ("url", "title")} | {"same_as": seen[key]}
                    continue
                seen[key] = index
                with self._lock:
                    if self._state[run_id]["entries"][index]["state"] == "settled":
                        continue  # settled by hand when the run started: no fetch, wait or write
                    self._state[run_id]["entries"][index]["state"] = "running"
                    login = self._logins.pop(key, None)
                token = host_throttle.set(self._throttle)
                try:
                    outcome = add_entry(self._intake, entry, login)
                finally:
                    host_throttle.reset(token)
                now = datetime.now(UTC)
                try:  # before the entry shows as ended, so a reader of `done` sees its row
                    update_unsettled_links(self._root, partial(
                        _settled, entry=entry, outcome=outcome, source=source, now=now))
                except Exception as failure:  # the run goes on; the end retries the write
                    log.warning("alert run %s: an ended entry was not written to the list of "
                                "unsettled links (%s)", run_id, type(failure).__name__)
                    unwritten[key] = (entry, outcome, now)
                with self._lock:
                    self._state[run_id]["entries"][index] |= outcome
        except Exception as crash:  # the thread must not die silently
            status, error = "failed", type(crash).__name__
        finally:
            # Before the slot is freed, so no later run's rows are waiting yet.
            try:
                update_unsettled_links(self._root, partial(
                    _ended, keys={normalize_url(entry.url) for entry in entries},
                    unwritten=unwritten, source=source))
            except Exception as failure:  # the slot must be freed whatever the write did
                log.warning("alert run %s: the end of the run was not written to the list of "
                            "unsettled links (%s)", run_id, type(failure).__name__)
            with self._lock:
                self._state[run_id] |= {"status": status, "error": error}
                self._computing, self._held, self._logins = None, frozenset(), {}
