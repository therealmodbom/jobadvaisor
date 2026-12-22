"""The mailbox check (`openspec/changes/58-mailbox-alert-mails/design.md` D4): the background run
over the fake IMAP client with a stub finder, and what it reports and marks."""

import imaplib
import logging
import ssl
import threading
import time
from datetime import UTC, date, datetime, timedelta
from email import message_from_bytes, policy

import pytest
from conftest import SpacingClock, write_json
from cryptography.fernet import Fernet
from fake_imap import FakeFolder, FakeImap, FakeMail, build_mail
from test_alert_mail import NoGuard, Untouchable, fixture
from test_triage_graph import POLICY_PACK

from jobadvaisor import mailbox_secret
from jobadvaisor.data.loader import DataRepositoryError
from jobadvaisor.data.models import Folders, MailRecord, MailRef, UnsettledLink, UnsettledLinks
from jobadvaisor.data.writer import (
    read_mailbox,
    read_unsettled_links,
    update_mailbox,
    update_mailbox_account,
    update_unsettled_links,
)
from jobadvaisor.intake import alert_mail, mailbox
from jobadvaisor.intake.alert_mail import FinderError
from jobadvaisor.intake.alert_runs import AlertRunBusyError, AlertRuns, RunEntry
from jobadvaisor.intake.mailbox import imap_errors
from jobadvaisor.intake.mailbox_checks import (
    CheckBusyError,
    CheckNotDoneError,
    CheckNotRunningError,
    EntryNotOfferedError,
    MailboxChecks,
    NotOversizedError,
    ReadInProgressError,
)
from jobadvaisor.intake.postings import Intake
from jobadvaisor.tools.guard import ContentGuard

KEY = Fernet.generate_key().decode()
PASSWORD = "correct horse battery staple"
SINCE = date(2026, 10, 24)
DAY = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
ACCOUNT = ("imap.example.org", 993, "name@example.org")
EMPTY = {"entries": [], "read_by": [], "unread_hosts": [], "held": False, "model_skipped": None,
         "truncated": False}


def found(*urls: str) -> dict:
    """A preview answer with one entry per URL."""
    entries = [{"url": url, "title": f"Job {url[-1]}", "ambiguous": False, "duplicate": None,
                "login_walled": False} for url in urls]
    return EMPTY | {"entries": entries, "read_by": ["stub"]}


HELD = EMPTY | {"held": True}
NOT_SCREENED = EMPTY | {"model_skipped": "screening off"}


class StubFinder:
    """A finder in place of `alert_mail.preview`: the answer (or exception) for a mail is looked
    up by its plain text; every call is recorded as `(html, text)`. With `hold` set, a call
    signals `entered` and waits for `release` (the test's own events, never a sleep)."""

    def __init__(self, answers: dict[str, object] | None = None, hold: bool = False):
        self.answers, self.calls, self.hold = answers or {}, [], hold
        self.entered, self.release = threading.Event(), threading.Event()

    def __call__(self, intake, html, text, record, *, hold=None):
        self.calls.append((html, text))
        if self.hold:
            self.entered.set()
            assert self.release.wait(10), "the test never released the finder"
        answer = self.answers.get(text.strip(), EMPTY)
        if isinstance(answer, Exception):
            raise answer
        return answer


class StubRuns:
    """An alert-run starter that records its entries and sources and answers a fixed run ID
    (or raises `error`); `computing` is what `current()` answers."""

    def __init__(self):
        self.started, self.sources, self.error, self.computing = [], [], None, None

    def start(self, entries, *, source, logins=None):
        if self.error:
            raise self.error
        self.started.append(list(entries))
        self.sources.append(source)
        return "run-1"

    def current(self):
        return self.computing


def mail(uid: int, text: str | None = None, received: datetime | None = None, **parts) -> FakeMail:
    """A fake mail `uid` whose plain text is `mail <uid>` (or `text`), received an hour per UID
    after `DAY`; `parts` replace the text (`html=...`)."""
    body = {"text": text or f"mail {uid}"} | parts
    return FakeMail(uid, build_mail(f"<m{uid}@example.org>", subject=f"Subject {uid}", **body),
                    received or DAY + timedelta(hours=uid))


def imap(*mails: FakeMail, **options) -> FakeImap:
    return FakeImap({"Posteingang": FakeFolder(validity=7, mails=list(mails))},
                    password=PASSWORD, **options)


def connector(fake: FakeImap):
    """The `connect` factory over `fake`: the login runs through the real error mapping."""
    def connect(account, password):
        with imap_errors():
            fake.login(account.user, password)
        return fake
    return connect


def configure(root, since: date | None = SINCE, password: str | None = PASSWORD):
    update_mailbox_account(root, *ACCOUNT)
    if since is not None:
        update_mailbox(root, lambda current: current.model_copy(update={"since": since}))
    if password is not None:
        mailbox_secret.store(root / "pw", password, KEY)


@pytest.fixture
def root(tmp_path):
    configure(tmp_path)
    return tmp_path


def make(root, fake, finder=None, *, screening=True, key=KEY, runs=None, **options):
    guard = NoGuard() if screening else ContentGuard(None, {})
    intake = Intake(root, Untouchable(), guard)
    return MailboxChecks(intake, runs or StubRuns(), record=root / "record.jsonl",
                         password_file=root / "pw", key=key, connect=connector(fake),
                         finder=finder or StubFinder(), **options)


def settle(checks: MailboxChecks, check_id: str) -> dict:
    """The check's state once its worker has ended."""
    deadline = time.monotonic() + 10
    while (state := checks.read(check_id))["status"] == "running":
        assert time.monotonic() < deadline, "the check never ended"
        time.sleep(0.002)
    return state


def run(checks: MailboxChecks, since: date | None = None) -> dict:
    return settle(checks, checks.start(since))


def ref(uid: int, folder: str = "Posteingang") -> MailRef:
    return MailRef(folder, 7, uid, None)


def marked(record) -> set[int]:
    folder = record.uids.get("Posteingang")
    return set(folder.uids) if folder else set()


def handled(root) -> set[int]:
    return marked(read_mailbox(root).handled)


def waiting(root) -> set[int]:
    return marked(read_mailbox(root).waiting)


# --- start and read -----------------------------------------------------------------------


def test_a_check_reads_every_mail_oldest_first_through_the_finder(root):
    finder = StubFinder()
    state = run(make(root, imap(mail(3), mail(1), mail(2)), finder))
    assert state["status"] == "done" and (state["total"], state["read"]) == (3, 3)
    assert [text for _, text in finder.calls] == ["mail 1\n", "mail 2\n", "mail 3\n"]


def test_total_and_read_are_reported_while_the_check_runs(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1), mail(2)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    state = checks.read(check_id)
    assert (state["status"], state["total"], state["read"]) == ("running", 2, 0)
    finder.release.set()
    assert settle(checks, check_id)["read"] == 2


def test_a_second_check_is_refused_while_one_runs_and_names_it(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    with pytest.raises(CheckBusyError) as busy:
        checks.start()
    assert busy.value.check_id == check_id
    finder.release.set()
    settle(checks, check_id)


def test_an_unknown_check_reads_as_none(root):
    assert make(root, imap()).read("nope") is None


def test_the_html_part_goes_to_the_finder_and_a_blank_one_falls_back_to_the_text(root):
    finder = StubFinder()
    run(make(root, imap(mail(1, html="<p>hello</p>", text="plain 1"),
                        mail(2, html="  \n ", text="plain 2")), finder))
    assert [(html and html.strip(), text.strip()) for html, text in finder.calls] == [
        ("<p>hello</p>", "plain 1"), (None, "plain 2")]


def test_a_mail_with_entries_is_offered_with_its_headers_and_marked_nothing(root):
    finder = StubFinder({"mail 1": found("https://jobs.example.org/a")})
    state = run(make(root, imap(mail(1), mail(2)), finder))
    offered, = state["mails"]
    assert (offered["folder"], offered["sender"], offered["subject"]) == (
        "Posteingang", "jobs@example.org", "Subject 1")
    assert offered["oversized"] is False and offered["read_failed"] is None
    assert offered["preview"]["entries"][0]["url"] == "https://jobs.example.org/a"
    assert handled(root) == {2}  # the empty mail at once; the offered one waits for the finish


def test_a_mail_without_postings_is_marked_handled_at_once_and_not_reported(root):
    state = run(make(root, imap(mail(1))))
    assert handled(root) == {1} and state["mails"] == [] and state["held"] == []


def test_a_held_mail_is_named_with_its_headers_and_marked_handled(root):
    state = run(make(root, imap(mail(1)), StubFinder({"mail 1": HELD})))
    held, = state["held"]
    assert (held["folder"], held["sender"], held["subject"]) == (
        "Posteingang", "jobs@example.org", "Subject 1")
    assert handled(root) == {1} and state["mails"] == []


def test_a_finder_error_fails_the_mail_unmarked_and_the_check_goes_on(root):
    finder = StubFinder({"mail 1": FinderError("finder failed")})
    state = run(make(root, imap(mail(1), mail(2)), finder))
    failed, = state["failed"]
    assert (failed["subject"], failed["reason"]) == ("Subject 1", "finder failed")
    assert (state["status"], state["read"]) == ("done", 2) and handled(root) == {2}


def test_an_unexpected_error_on_one_mail_fails_that_mail_unmarked_and_the_check_goes_on(
        root, caplog):
    finder = StubFinder({"mail 1": KeyError("secret mail text"), "mail 3": found(A)})
    with caplog.at_level(logging.WARNING):
        state = run(make(root, imap(mail(1), mail(2), mail(3)), finder))
    failed, = state["failed"]
    assert failed["reason"] == "finder failed" and failed["folder"] == "Posteingang"
    assert (state["status"], state["read"]) == ("done", 3)
    assert [mail["key"] for mail in state["mails"]] == ["2"]
    assert handled(root) == {2}  # mail 3 is only offered; mail 1 stays unmarked
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings and "secret mail text" not in caplog.text and "mail 1" not in caplog.text


def test_a_mail_no_model_read_is_not_screened_and_waits(root):
    state = run(make(root, imap(mail(1)), StubFinder({"mail 1": NOT_SCREENED}), screening=False))
    not_screened, = state["not_screened"]
    assert not_screened["subject"] == "Subject 1"
    assert waiting(root) == {1} and handled(root) == set()


def test_waiting_mails_are_skipped_while_screening_is_off_and_read_when_it_is_on(root):
    fake = imap(mail(1))
    run(make(root, fake, StubFinder({"mail 1": NOT_SCREENED}), screening=False))
    skipped = StubFinder()
    assert run(make(root, fake, skipped, screening=False))["total"] == 0 and skipped.calls == []
    reading = StubFinder()
    state = run(make(root, fake, reading, screening=True))
    assert state["total"] == 1 and len(reading.calls) == 1
    assert handled(root) == {1} and waiting(root) == set()  # read now: handled, no longer waiting


def test_handled_mails_are_not_read_again(root):
    fake = imap(mail(1), mail(2))
    run(make(root, fake))
    again = StubFinder()
    assert run(make(root, fake, again))["total"] == 0 and again.calls == []


def test_a_mail_that_is_offered_but_not_finished_is_offered_again(root):
    fake = imap(mail(1))
    finder = StubFinder({"mail 1": found("https://jobs.example.org/a")})
    run(make(root, fake, finder))
    assert [m["subject"] for m in run(make(root, fake, finder))["mails"]] == ["Subject 1"]


def test_mails_older_than_the_start_date_are_not_read(root):
    old = mail(1, received=datetime(2026, 10, 20, 9, 0, tzinfo=UTC))
    finder = StubFinder()
    assert run(make(root, imap(old, mail(2)), finder))["total"] == 1


def test_the_first_check_stores_the_start_date_after_the_login(tmp_path):
    configure(tmp_path, since=None)
    fake = imap(mail(1))
    state = run(make(tmp_path, fake), since=SINCE)
    assert state["status"] == "done" and read_mailbox(tmp_path).since == SINCE


def test_a_stored_start_date_wins_over_the_one_given(root):
    run(make(root, imap(mail(1))), since=date(2026, 1, 1))
    assert read_mailbox(root).since == SINCE


def test_the_first_check_without_a_start_date_is_refused(tmp_path):
    configure(tmp_path, since=None)
    with pytest.raises(ValueError, match="start date"):
        make(tmp_path, imap(mail(1))).start()


def test_a_check_without_a_mailbox_is_refused(tmp_path):
    with pytest.raises(LookupError, match="configured"):
        make(tmp_path, imap(mail(1))).start()


def test_the_time_of_the_last_check_is_set_when_it_is_done(root):
    assert read_mailbox(root).last_check_at is None
    run(make(root, imap(mail(1))))
    assert read_mailbox(root).last_check_at is not None


def test_remaining_and_missing_folders_are_reported(root):
    update_mailbox(root, lambda current: current.model_copy(update={
        "max_mails": 2, "folders": Folders(names=["Posteingang", "Jobs"])}))
    state = run(make(root, imap(mail(1), mail(2), mail(3))))
    assert (state["total"], state["remaining"], state["missing_folders"]) == (2, 1, ["Jobs"])


def test_the_mailbox_is_only_read(root):
    fake = imap(mail(1), mail(2))
    run(make(root, fake))
    assert fake.violations == [] and fake.calls[-1] == ("logout",)


# --- oversized mails ----------------------------------------------------------------------


def test_an_oversized_mail_is_offered_unread_and_not_marked(root):
    big = mail(1, html="<p>" + "x" * 2_000_001 + "</p>")
    finder = StubFinder()
    state = run(make(root, imap(big), finder))
    offered, = state["mails"]
    assert offered["oversized"] is True and offered["preview"] is None
    assert finder.calls == [] and handled(root) == set() and waiting(root) == set()


def test_both_parts_count_together_toward_the_limit(root):
    half = "x" * 1_000_001
    state = run(make(root, imap(mail(1, html=f"<p>{half}</p>", text=half)), StubFinder()))
    assert state["mails"][0]["oversized"] is True


def test_a_large_attachment_does_not_count(root):
    message = message_from_bytes(mail(1, html="<p>" + "y" * 80_000 + "</p>").raw,
                                 policy=policy.default)
    message.add_attachment(b"z" * 3_000_000, maintype="application", subtype="pdf",
                           filename="cv.pdf")
    big_attachment = FakeMail(1, message.as_bytes(), DAY)
    finder = StubFinder()
    state = run(make(root, imap(big_attachment), finder))
    assert len(finder.calls) == 1 and state["mails"] == [] and handled(root) == {1}


# --- finish -------------------------------------------------------------------------------

A, B, C = (f"https://jobs.example.org/{name}" for name in "abc")


def offering(root, *, screening=True, runs=None):
    """A done check over mails 1 (offers A and B), 2 (offers C), 3 (no posting), 4 (fails) and
    5 (held): returns `(checks, check_id, runs, fake)`."""
    finder = StubFinder({"mail 1": found(A, B), "mail 2": found(C), "mail 4": FinderError("x"),
                         "mail 5": HELD})
    fake = imap(*(mail(uid) for uid in range(1, 6)))
    runs = runs or StubRuns()
    checks = make(root, fake, finder, screening=screening, runs=runs)
    return checks, checks.start(), runs, fake


def test_finishing_with_no_entries_marks_the_offered_mails_and_starts_no_run(root):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    assert handled(root) == {3, 5} and checks.current() == check_id
    assert checks.finish(check_id, []) is None
    assert runs.started == [] and handled(root) == {1, 2, 3, 5}
    assert checks.read(check_id)["status"] == "finished" and checks.current() is None


def real_runs(root, monkeypatch, outcomes: dict | None = None, hold: bool = False):
    """A real `AlertRuns` over `root` whose `add_entry` answers `outcomes[url]` (stored when not
    named): returns `(runs, entered, release)`. With `hold`, every entry waits for `release`;
    `entered` is set once the first one is inside."""
    entered, release = threading.Event(), threading.Event()
    if not hold:
        release.set()

    def add(intake, entry, login=None):
        entered.set()
        assert release.wait(10), "the test never released the entry"
        return dict((outcomes or {}).get(entry.url, {"state": "stored", "posting_id": "p"}))
    monkeypatch.setattr("jobadvaisor.intake.alert_runs.add_entry", add)
    runs = AlertRuns(Intake(root, Untouchable(), NoGuard()), SpacingClock().throttle())
    return runs, entered, release


def ended(runs: AlertRuns) -> None:
    deadline = time.monotonic() + 10
    while runs.current():
        assert time.monotonic() < deadline, "the run never ended"
        time.sleep(0.005)


def listed(root) -> dict[str, str]:
    """The list of unsettled links under `root` as URL → state."""
    return {row.url: row.state for row in read_unsettled_links(root).links}


def test_finishing_starts_one_run_with_the_chosen_entries_and_marks_every_mail_at_once(root):
    """posting-intake → Scenario: Entries added (mail 2's C is in the run, mail 1's B is not)."""
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    chosen = [RunEntry(A, "Job a"), RunEntry(C, "Job c", force=True)]
    assert checks.finish(check_id, chosen) == "run-1"
    assert runs.started == [chosen] and runs.sources == ["mailbox"]
    assert handled(root) == {1, 2, 3, 5}
    assert checks.read(check_id)["status"] == "finished"


def test_four_entries_of_two_mails_mark_both_mails_once_the_run_started(root):
    """posting-intake → Scenario: Entries added."""
    D = "https://jobs.example.org/d"
    checks = make(root, imap(mail(1), mail(2)), StubFinder({"mail 1": found(A, B),
                                                            "mail 2": found(C, D)}))
    check_id = checks.start()
    settle(checks, check_id)
    chosen = [RunEntry(url, "t") for url in (A, B, C, D)]
    assert checks.finish(check_id, chosen) == "run-1"
    assert checks._alert_runs.started == [chosen] and handled(root) == {1, 2}


def test_every_mail_counts_as_handled_before_any_entry_has_ended(root, monkeypatch):
    """posting-intake → Scenario: Every entry stored."""
    runs, entered, release = real_runs(root, monkeypatch, {B: {"state": "closed",
                                                               "attempts": []}}, hold=True)
    checks, check_id, _, _ = offering(root, runs=runs)
    settle(checks, check_id)
    run_id = checks.finish(check_id, [RunEntry(A, "a"), RunEntry(B, "b")])
    assert entered.wait(10)
    assert handled(root) == {1, 2, 3, 5} and runs.read(run_id)["done"] == 0
    release.set()
    ended(runs)
    assert listed(root) == {}


def test_a_mail_whose_entry_failed_is_handled_and_its_link_is_listed(root, monkeypatch):
    """posting-intake → Scenario: One entry failed."""
    runs, _, _ = real_runs(root, monkeypatch, {B: {"state": "failed", "attempts": []}})
    checks, check_id, _, fake = offering(root, runs=runs)
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a"), RunEntry(B, "b")])
    ended(runs)
    assert handled(root) == {1, 2, 3, 5} and listed(root) == {B: "unread"}
    assert read_unsettled_links(root).links[0].source == "mailbox"
    again = run(make(root, fake, StubFinder({"mail 1": found(A, B), "mail 4": found(C)})))
    assert [m["key"] for m in again["mails"]] == ["0"] and again["total"] == 1  # mail 4 only


def test_a_link_left_out_of_the_run_is_not_listed(root, monkeypatch):
    """posting-intake → Scenario: Failing entry left out."""
    runs, _, _ = real_runs(root, monkeypatch)
    checks, check_id, _, _ = offering(root, runs=runs)
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a")])  # B of mail 1 and C of mail 2 are deselected
    ended(runs)
    assert handled(root) == {1, 2, 3, 5} and listed(root) == {}


def test_the_run_starts_before_any_mail_is_marked(root):
    seen = []

    class Spy(StubRuns):
        def start(self, entries, *, source, logins=None):
            seen.append(handled(root))
            return super().start(entries, source=source, logins=logins)

    checks, check_id, runs, _ = offering(root, runs=Spy())
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a")])
    assert seen == [{3, 5}] and handled(root) == {1, 2, 3, 5}


def test_a_restart_during_the_run_leaves_the_mails_handled_and_the_links_not_reached(
        root, monkeypatch):
    """posting-intake → Scenario: Restart during the run (a fresh `AlertRuns` reads the list)."""
    runs, entered, release = real_runs(root, monkeypatch, hold=True)
    checks, check_id, _, fake = offering(root, runs=runs)
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a"), RunEntry(C, "c")])
    assert entered.wait(10)
    restarted = AlertRuns(Intake(root, Untouchable(), NoGuard()))
    assert {link["url"]: link["state"] for link in restarted.unsettled()["links"]} == {
        A: "not_reached", C: "not_reached"}
    assert handled(root) == {1, 2, 3, 5}
    assert run(make(root, fake, StubFinder()))["total"] == 1  # mail 4 only
    release.set()
    ended(runs)


def test_a_mail_whose_link_is_offered_in_an_earlier_mail_is_handled_with_it(root):
    finder = StubFinder({"mail 1": found(A), "mail 2": found(f"{A}?utm_source=mail")})
    checks = make(root, imap(mail(1), mail(2)), finder)
    check_id = checks.start()
    state = settle(checks, check_id)
    assert state["mails"][1]["preview"]["entries"][0]["offered_in"]["key"] == "0"
    checks.finish(check_id, [RunEntry(A, "a")])  # only the first mail offers it
    assert handled(root) == {1, 2}


def test_a_mail_no_model_read_that_offered_entries_waits_instead_of_being_handled(root):
    answer = found(A) | {"model_skipped": "screening off"}
    checks = make(root, imap(mail(1)), StubFinder({"mail 1": answer}), screening=False)
    check_id = checks.start()
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a")])
    assert waiting(root) == {1} and handled(root) == set()


def test_more_than_a_hundred_entries_go_into_one_run(root):
    urls = [f"https://jobs.example.org/job{n}" for n in range(140)]
    checks = make(root, imap(mail(1)), StubFinder({"mail 1": found(*urls)}))
    check_id = checks.start()
    settle(checks, check_id)
    runs = checks._alert_runs
    assert checks.finish(check_id, [RunEntry(url, "t") for url in urls]) == "run-1"
    assert len(runs.started) == 1 and len(runs.started[0]) == 140


def test_a_failed_mail_and_a_screening_off_mail_are_never_marked_handled(root):
    finder = StubFinder({"mail 1": found(A), "mail 2": NOT_SCREENED,
                         "mail 3": FinderError("finder failed")})
    checks = make(root, imap(mail(1), mail(2), mail(3)), finder, screening=False)
    check_id = checks.start()
    settle(checks, check_id)
    checks.finish(check_id, [])
    assert handled(root) == {1} and waiting(root) == {2}


def test_a_failing_mark_after_the_run_started_closes_the_pick_list(root, monkeypatch):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)

    def broken(*args, **kwargs):
        raise OSError("data repository is read-only")

    monkeypatch.setattr("jobadvaisor.intake.mailbox_checks.mark_mails", broken)
    with pytest.raises(OSError):
        checks.finish(check_id, [RunEntry(A, "a")])
    assert checks.read(check_id)["status"] == "finished" and checks.current() is None
    with pytest.raises(CheckNotDoneError):  # a second finish starts no duplicate run
        checks.finish(check_id, [RunEntry(A, "a")])
    assert len(runs.started) == 1


def test_a_failing_mark_without_a_run_leaves_the_pick_list_open(root, monkeypatch):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    monkeypatch.setattr("jobadvaisor.intake.mailbox_checks.mark_mails",
                        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("read-only")))
    with pytest.raises(OSError):
        checks.finish(check_id, [])
    assert checks.read(check_id)["status"] == "done" and runs.started == []


def test_a_link_the_check_did_not_offer_is_refused_and_nothing_changes(root):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    with pytest.raises(EntryNotOfferedError):
        checks.finish(check_id, [RunEntry(A, "a"), RunEntry("https://other.example.org/x", "x")])
    assert runs.started == [] and handled(root) == {3, 5}
    assert checks.read(check_id)["status"] == "done"


def test_a_busy_alert_run_leaves_everything_unmarked_and_the_pick_list_open(root):
    runs = StubRuns()
    runs.error = AlertRunBusyError("run-0")
    checks, check_id, _, _ = offering(root, runs=runs)
    settle(checks, check_id)
    with pytest.raises(AlertRunBusyError):
        checks.finish(check_id, [RunEntry(A, "a")])
    assert handled(root) == {3, 5} and checks.read(check_id)["status"] == "done"
    runs.error = None
    assert checks.finish(check_id, [RunEntry(A, "a")]) == "run-1"


def test_while_another_run_computes_nothing_is_marked_and_no_row_is_written(root, monkeypatch):
    """posting-intake → Scenario: Another run computes."""
    D = "https://jobs.example.org/d"
    runs, entered, release = real_runs(root, monkeypatch, hold=True)
    checks, check_id, _, _ = offering(root, runs=runs)
    settle(checks, check_id)
    other = runs.start([RunEntry(D, "d")], source="paste")  # a pasted mail's run
    assert entered.wait(10)
    with pytest.raises(AlertRunBusyError) as refused:
        checks.finish(check_id, [RunEntry(A, "a")])
    assert refused.value.run_id == other
    assert handled(root) == {3, 5} and listed(root) == {D: "waiting"}
    assert checks.read(check_id)["status"] == "done"
    release.set()
    ended(runs)


def test_an_unreadable_list_starts_no_run_and_marks_nothing(root, monkeypatch):
    """posting-intake → Scenario: List cannot be written."""
    runs, _, _ = real_runs(root, monkeypatch)
    checks, check_id, _, _ = offering(root, runs=runs)
    settle(checks, check_id)
    (root / "unsettled-links.json").write_text("{not json")
    with pytest.raises(DataRepositoryError, match="unsettled-links.json"):
        checks.finish(check_id, [RunEntry(A, "a")])
    assert handled(root) == {3, 5} and runs.current() is None
    assert checks.read(check_id)["status"] == "done"


def test_a_check_is_refused_while_an_alert_run_computes_and_names_the_run(root):
    runs = StubRuns()
    runs.computing = "run-9"
    checks = make(root, imap(mail(1)), runs=runs)
    with pytest.raises(AlertRunBusyError) as refused:
        checks.start()
    assert refused.value.run_id == "run-9" and checks._checks == {} and checks.current() is None
    runs.computing = None
    assert run(checks)["status"] == "done"


def test_a_check_after_the_run_does_not_read_the_mails_of_its_pick_list_again(root, monkeypatch):
    runs, entered, release = real_runs(root, monkeypatch, hold=True)
    finder = StubFinder({"mail 1": found(A)})
    checks = make(root, imap(mail(1)), finder, runs=runs)
    check_id = checks.start()
    settle(checks, check_id)
    run_id = checks.finish(check_id, [RunEntry(A, "a")])
    with pytest.raises(AlertRunBusyError) as refused:
        checks.start()
    assert refused.value.run_id == run_id
    release.set()
    ended(runs)
    assert run(checks)["total"] == 0 and len(finder.calls) == 1  # mail 1 is not read again


def test_the_mails_of_a_cancelled_run_count_as_handled_and_its_unreached_links_are_listed(
        root, monkeypatch):
    """posting-intake → Scenario: Mails of a cancelled mailbox run."""
    runs, entered, release = real_runs(root, monkeypatch, hold=True)
    fake = imap(mail(1), mail(2))
    finder = StubFinder({"mail 1": found(A), "mail 2": found(C)})
    checks = make(root, fake, finder, runs=runs)
    check_id = checks.start()
    settle(checks, check_id)
    run_id = checks.finish(check_id, [RunEntry(A, "a"), RunEntry(C, "c")])
    assert entered.wait(10)
    runs.cancel(run_id)
    release.set()
    ended(runs)
    assert runs.read(run_id)["status"] == "cancelled"
    assert handled(root) == {1, 2} and listed(root) == {C: "not_reached"}
    assert run(make(root, fake, finder))["total"] == 0


def test_the_busy_read_happens_under_the_checks_lock(root):
    seen = []

    class Spy(StubRuns):
        def current(self):
            seen.append(checks._lock.locked())
            return None

    checks = make(root, imap(mail(1)), runs=Spy())
    run(checks)
    assert seen == [True]


def test_a_finish_and_a_start_racing_never_leave_a_running_check_beside_a_marking_run(root):
    class Running(StubRuns):
        def start(self, entries, *, source, logins=None):
            # the run computes from now on
            self.computing = super().start(entries, source=source, logins=logins)
            return self.computing

    def race(checks, check_id) -> dict:
        """Run `finish` of the pick list and a new `start` on two threads; the answer of each
        (`None` for a refusal)."""
        outcomes = {}

        def finish():
            try:
                outcomes["finish"] = checks.finish(check_id, [RunEntry(A, "a")])
            except CheckNotDoneError:
                outcomes["finish"] = None

        def start():
            try:
                outcomes["start"] = checks.start()
            except AlertRunBusyError:
                outcomes["start"] = None

        threads = [threading.Thread(target=finish), threading.Thread(target=start)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        return outcomes

    runs = Running()
    checks = make(root, imap(mail(1)), StubFinder({"mail 1": found(A)}), runs=runs)
    for _ in range(25):
        runs.computing = None
        # a finish marks mail 1 handled at once; unmark it so the next check offers it again
        update_mailbox(root, lambda current: current.model_copy(update={"handled": MailRecord()}))
        outcomes = race(checks, settle(checks, checks.start())["check_id"])
        assert (outcomes["start"] is None) != (outcomes["finish"] is None)  # exactly one went on
        if outcomes["start"]:
            settle(checks, outcomes["start"])


def test_a_second_finish_is_refused(root):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    checks.finish(check_id, [RunEntry(A, "a")])
    with pytest.raises(CheckNotDoneError):
        checks.finish(check_id, [RunEntry(A, "a")])
    assert len(runs.started) == 1


def test_a_double_click_starts_exactly_one_run(root):
    checks, check_id, runs, _ = offering(root)
    settle(checks, check_id)
    results = []

    def click():
        try:
            results.append(checks.finish(check_id, [RunEntry(A, "a")]))
        except CheckNotDoneError as refused:
            results.append(refused)

    threads = [threading.Thread(target=click) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(runs.started) == 1 and results.count("run-1") == 1


def test_a_check_that_is_running_failed_or_unknown_cannot_be_finished(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    with pytest.raises(CheckNotDoneError):
        checks.finish(check_id, [])
    finder.release.set()
    settle(checks, check_id)
    keyless = make(root, imap(mail(1)), key=None)
    with pytest.raises(CheckNotDoneError):
        keyless.finish(run(keyless)["check_id"], [])
    with pytest.raises(KeyError):
        checks.finish("nope", [])


def test_an_unread_oversized_mail_is_marked_handled_by_the_finish(root):
    big = mail(1, html="<p>" + "x" * 2_000_001 + "</p>")
    checks = make(root, imap(big, mail(2)), StubFinder({"mail 2": found(A)}))
    check_id = checks.start()
    state = settle(checks, check_id)
    assert [m["oversized"] for m in state["mails"]] == [True, False] and handled(root) == set()
    checks.finish(check_id, [])
    assert handled(root) == {1, 2}


def test_the_next_check_does_not_offer_the_mails_of_a_finished_pick_list(root):
    checks, check_id, _, fake = offering(root)
    settle(checks, check_id)
    checks.finish(check_id, [])
    assert run(make(root, fake, StubFinder({"mail 4": found(A)})))["total"] == 1  # only mail 4


# --- oversized mails read on request ------------------------------------------------------

HUGE = "x" * 2_000_001


def oversized(root, answer=None, *, screening=True, hold=False):
    """A done check over the oversized mail 1 and the plain mail 2 (which offers nothing):
    returns `(checks, check_id, finder)`; `answer` is what reading mail 1 returns."""
    finder = StubFinder({"mail 1": answer if answer is not None else found(A)})
    checks = make(root, imap(mail(1, html=f"<p>{HUGE}</p>"), mail(2)), finder, screening=screening)
    check_id = checks.start()
    settle(checks, check_id)
    finder.hold = hold  # only the read on request holds, not the check's own call for mail 2
    return checks, check_id, finder


def read_in_thread(checks, check_id, key="0") -> tuple[threading.Thread, list]:
    outcome = []

    def read():
        try:
            outcome.append(checks.read_oversized(check_id, key))
        except Exception as error:
            outcome.append(error)

    thread = threading.Thread(target=read)
    thread.start()
    return thread, outcome


def test_an_oversized_mail_read_on_request_joins_the_offer_and_can_be_finished(root):
    checks, check_id, finder = oversized(root)
    mail_ = checks.read_oversized(check_id, "0")
    assert mail_["preview"]["entries"][0]["url"] == A and mail_["oversized"] is True
    assert mail_["reading"] is False and mail_["read_failed"] is None
    assert len(finder.calls) == 2 and finder.calls[-1][0].count("x") == 2_000_001  # mail 2, mail 1
    assert checks.finish(check_id, [RunEntry(A, "a")]) == "run-1"
    assert handled(root) == {1, 2}  # the read mail is handled like any other


def test_the_kept_parts_never_appear_in_a_read_and_are_dropped_after_the_read(root):
    checks, check_id, _ = oversized(root)
    assert "xxxxxxxxxx" not in repr(checks.read(check_id))
    assert list(checks._checks[check_id].kept) == ["0"]
    checks.read_oversized(check_id, "0")
    assert checks._checks[check_id].kept == {}


def test_the_kept_parts_are_dropped_when_the_check_is_finished(root):
    checks, check_id, _ = oversized(root)
    checks.finish(check_id, [])
    assert checks._checks[check_id].kept == {}


def test_the_kept_parts_are_dropped_when_a_new_check_replaces_the_pick_list(root):
    checks, check_id, _ = oversized(root)
    assert checks._checks[check_id].kept != {}
    settle(checks, checks.start())
    assert checks._checks[check_id].kept == {}
    assert checks.read(check_id)["status"] == "finished"


def test_a_failed_read_names_the_failure_and_can_be_retried(root):
    checks, check_id, finder = oversized(root, FinderError("finder failed"))
    with pytest.raises(FinderError):
        checks.read_oversized(check_id, "0")
    failed = checks.read(check_id)["mails"][0]
    assert (failed["read_failed"], failed["reading"], failed["preview"]) == (
        "finder failed", False, None)
    finder.answers["mail 1"] = found(A)
    assert checks.read_oversized(check_id, "0")["read_failed"] is None


def test_a_mail_whose_read_failed_stays_unmarked_when_the_pick_list_is_finished(root):
    checks, check_id, _ = oversized(root, FinderError("finder failed"))
    with pytest.raises(FinderError):
        checks.read_oversized(check_id, "0")
    checks.finish(check_id, [])
    assert handled(root) == {2} and waiting(root) == set()


@pytest.mark.parametrize("answer", [EMPTY, HELD])
def test_a_read_that_finds_nothing_or_a_held_mail_counts_as_handled_when_finished(root, answer):
    checks, check_id, _ = oversized(root, answer)
    checks.read_oversized(check_id, "0")
    checks.finish(check_id, [])
    assert 1 in handled(root)


def test_a_read_with_screening_off_waits_when_finished(root):
    checks, check_id, _ = oversized(root, NOT_SCREENED, screening=False)
    checks.read_oversized(check_id, "0")
    checks.finish(check_id, [])
    assert waiting(root) == {1} and 1 not in handled(root)


def test_a_read_is_refused_for_what_is_not_an_unread_oversized_mail_of_a_done_check(root):
    checks, check_id, _ = oversized(root)
    with pytest.raises(KeyError):
        checks.read_oversized(check_id, "9")
    with pytest.raises(KeyError):
        checks.read_oversized("nope", "0")
    checks.read_oversized(check_id, "0")
    with pytest.raises(NotOversizedError):  # read already
        checks.read_oversized(check_id, "0")
    plain = make(root, imap(mail(1)), StubFinder({"mail 1": found(A)}))
    plain_id = run(plain)["check_id"]
    with pytest.raises(NotOversizedError):  # not oversized
        plain.read_oversized(plain_id, "0")
    checks.finish(check_id, [])
    with pytest.raises(CheckNotDoneError):  # finished
        checks.read_oversized(check_id, "0")
    keyless = make(root, imap(mail(1)), key=None)
    with pytest.raises(CheckNotDoneError):  # failed
        keyless.read_oversized(run(keyless)["check_id"], "0")


def test_a_running_check_cannot_have_a_mail_read(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    with pytest.raises(CheckNotDoneError):
        checks.read_oversized(check_id, "0")
    finder.release.set()
    settle(checks, check_id)


def test_while_a_mail_is_read_nothing_can_mark_replace_or_drop_it(root):
    checks, check_id, finder = oversized(root, FinderError("finder failed"), hold=True)
    thread, outcome = read_in_thread(checks, check_id)
    assert finder.entered.wait(10)
    assert checks.read(check_id)["mails"][0]["reading"] is True
    with pytest.raises(ReadInProgressError):
        checks.finish(check_id, [])
    with pytest.raises(ReadInProgressError):
        checks.read_oversized(check_id, "0")
    with pytest.raises(ReadInProgressError):
        checks.start()
    with pytest.raises(ReadInProgressError), checks.account_change():
        pass
    assert handled(root) == {2} and checks.current() == check_id
    finder.release.set()
    thread.join(10)
    assert isinstance(outcome[0], FinderError)
    assert checks.read(check_id)["mails"][0]["reading"] is False  # cleared after a failed read
    assert checks.finish(check_id, []) is None


def test_the_read_in_progress_refusals_end_with_a_successful_read(root):
    checks, check_id, finder = oversized(root, hold=True)
    thread, outcome = read_in_thread(checks, check_id)
    assert finder.entered.wait(10)
    with pytest.raises(ReadInProgressError):
        checks.finish(check_id, [])
    finder.release.set()
    thread.join(10)
    assert outcome[0]["preview"]["entries"][0]["url"] == A
    assert checks.finish(check_id, [RunEntry(A, "a")]) == "run-1"


# --- the account change gate --------------------------------------------------------------


def test_an_account_change_is_refused_while_a_check_runs_and_names_it(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    with pytest.raises(CheckBusyError) as busy, checks.account_change():
        pass
    assert busy.value.check_id == check_id
    finder.release.set()
    settle(checks, check_id)


def test_an_account_change_drops_the_pending_pick_list(root):
    checks, check_id, _ = oversized(root)
    with checks.account_change():
        pass
    assert checks.current() is None and checks.read(check_id)["status"] == "finished"
    assert checks._checks[check_id].kept == {}
    with pytest.raises(CheckNotDoneError):
        checks.finish(check_id, [])


def test_a_failed_account_change_keeps_the_pending_pick_list(root):
    checks, check_id, _ = oversized(root)
    with pytest.raises(RuntimeError), checks.account_change():
        raise RuntimeError("the write failed")
    assert checks.current() == check_id and checks.read(check_id)["status"] == "done"


# --- cancel -------------------------------------------------------------------------------


def test_a_cancel_stops_after_the_current_mail_and_keeps_the_marks_of_the_mails_read(root):
    finder = StubFinder({"mail 1": found(A)}, hold=True)
    fake = imap(*(mail(uid) for uid in range(1, 5)))
    checks = make(root, fake, finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    assert checks.cancel(check_id) == check_id
    assert checks.read(check_id)["cancel_requested"] is True  # while mail 1 finishes
    finder.release.set()
    state = settle(checks, check_id)
    assert (state["status"], state["cancelled"], state["read"], state["total"]) == (
        "done", True, 1, 4)
    assert len(finder.calls) == 1 and [m["subject"] for m in state["mails"]] == ["Subject 1"]
    assert handled(root) == set() and read_mailbox(root).last_check_at is not None


def test_a_cancel_before_the_first_mail_reads_none(root):
    release, entered = threading.Event(), threading.Event()
    fake = imap(mail(1), mail(2))
    inner = connector(fake)

    def slow(account, password):
        entered.set()
        assert release.wait(10)
        return inner(account, password)

    finder = StubFinder()
    checks = make(root, fake, finder)
    checks._connect = slow
    check_id = checks.start()
    assert entered.wait(10)
    checks.cancel(check_id)
    release.set()
    state = settle(checks, check_id)
    assert (state["cancelled"], state["read"], state["total"]) == (True, 0, 2)
    assert finder.calls == [] and handled(root) == set()


def test_the_mails_a_cancelled_check_did_not_read_are_read_by_the_next_check(root):
    finder = StubFinder(hold=True)
    fake = imap(mail(1), mail(2), mail(3))
    checks = make(root, fake, finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    checks.cancel(check_id)
    finder.release.set()
    settle(checks, check_id)
    assert handled(root) == {1}
    assert run(make(root, fake, StubFinder()))["total"] == 2


def test_a_cancelled_checks_pick_list_finishes_like_any_other(root):
    finder = StubFinder({"mail 1": found(A)}, hold=True)
    checks = make(root, imap(mail(1), mail(2)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    checks.cancel(check_id)
    finder.release.set()
    settle(checks, check_id)
    assert checks.current() == check_id
    assert checks.finish(check_id, [RunEntry(A, "a")]) == "run-1" and handled(root) == {1}


def test_a_cancel_after_the_last_mail_leaves_a_plain_done_check(root):
    finder = StubFinder(hold=True)
    checks = make(root, imap(mail(1)), finder)
    check_id = checks.start()
    assert finder.entered.wait(10)
    checks.cancel(check_id)
    finder.release.set()
    state = settle(checks, check_id)
    assert state["cancelled"] is False and state["read"] == 1


def test_a_cancel_is_refused_for_a_check_that_is_not_running_and_unknown_for_a_stranger(root):
    checks = make(root, imap(mail(1)), StubFinder({"mail 1": found(A)}))
    done = run(checks)["check_id"]
    with pytest.raises(CheckNotRunningError):
        checks.cancel(done)
    checks.finish(done, [])
    with pytest.raises(CheckNotRunningError):
        checks.cancel(done)  # finished
    keyless = make(root, imap(mail(1)), key=None)
    with pytest.raises(CheckNotRunningError):
        keyless.cancel(run(keyless)["check_id"])  # failed
    assert checks.cancel("nope") is None


# --- the password never leaves ------------------------------------------------------------


class Chatty(FakeImap):
    """The class the real `connect` builds in place of `IMAPClient`, with imaplib's debug output
    on: its login logs the whole LOGIN line, password included, at DEBUG like the real one."""

    def __init__(self, *args, **kwargs):
        super().__init__({"Posteingang": FakeFolder(validity=7, mails=[mail(1), mail(2)])},
                         password=PASSWORD)

    def login(self, user, password):
        logging.getLogger("imapclient.imaplib").debug("> LOGIN %s %s", user, password)
        super().login(user, password)


def everything_written(root) -> bytes:
    return b"".join(path.read_bytes() for path in root.rglob("*") if path.is_file())


@pytest.mark.parametrize("stored", [PASSWORD, "wrong-password-marker"])
def test_a_whole_check_at_debug_level_never_logs_or_answers_the_password(
        root, caplog, monkeypatch, stored):
    monkeypatch.setattr(mailbox, "IMAPClient", Chatty)
    mailbox_secret.store(root / "pw", stored, KEY)
    checks = MailboxChecks(Intake(root, Untouchable(), NoGuard()), StubRuns(),
                           record=root / "record.jsonl", password_file=root / "pw", key=KEY,
                           finder=StubFinder({"mail 1": found(A)}))
    caplog.set_level(logging.DEBUG)
    state = run(checks)
    assert state["status"] == ("done" if stored == PASSWORD else "failed")
    logged = caplog.text + "".join(repr(record.args) for record in caplog.records)
    for place in (logged, repr(state), repr(checks.read(state["check_id"])),
                  everything_written(root).decode(errors="replace")):
        assert stored not in place
    if stored == PASSWORD:
        checks.finish(state["check_id"], [])
        assert PASSWORD not in everything_written(root).decode(errors="replace")


# --- failure paths ------------------------------------------------------------------------

SERVER_TEXT = "Hello name@example.org, your secret is unknown to us"


def failing_connect(error: BaseException):
    """A `connect` whose attempt raises `error` through the real error mapping."""
    def connect(account, password):
        with imap_errors():
            raise error
    return connect


class Dropping(FakeImap):
    """A fake whose connection drops on every mail body fetch after the first `allowed`."""

    def __init__(self, *args, allowed: int, **kwargs):
        super().__init__(*args, **kwargs)
        self.allowed = allowed

    def fetch(self, uids, items):
        if items == ["BODY.PEEK[]"]:
            if self.allowed <= 0:
                raise BrokenPipeError(SERVER_TEXT)
            self.allowed -= 1
        return super().fetch(uids, items)


def logged_in(fake: FakeImap) -> bool:
    return any(call[0] == "login" for call in fake.calls)


@pytest.mark.parametrize("key", [None, "", "not-a-fernet-key"])
def test_without_a_valid_key_the_check_fails_with_no_key_and_attempts_no_login(root, key):
    fake = imap(mail(1))
    state = run(make(root, fake, key=key))
    assert (state["status"], state["reason"]) == ("failed", "no key") and fake.calls == []


def test_without_a_password_the_check_fails_with_no_password_and_attempts_no_login(tmp_path):
    configure(tmp_path, password=None)
    fake = imap(mail(1))
    state = run(make(tmp_path, fake))
    assert (state["status"], state["reason"]) == ("failed", "no password") and fake.calls == []


def test_a_password_the_key_cannot_decrypt_is_unreadable_and_attempts_no_login(root):
    fake = imap(mail(1))
    state = run(make(root, fake, key=Fernet.generate_key().decode()))
    assert (state["status"], state["reason"]) == ("failed", "password unreadable")
    assert fake.calls == []


@pytest.mark.parametrize("error, reason", [
    (TimeoutError(SERVER_TEXT), "unreachable"),
    (ssl.SSLCertVerificationError(1, SERVER_TEXT), "certificate"),
    (ssl.SSLError(1, SERVER_TEXT), "protocol"),
    (BrokenPipeError(SERVER_TEXT), "protocol"),
    (ConnectionResetError(SERVER_TEXT), "unreachable")])
def test_a_connection_failure_names_its_reason_without_the_servers_text(root, error, reason):
    checks = make(root, imap(mail(1)))
    checks._connect = failing_connect(error)
    state = run(checks)
    assert (state["status"], state["reason"]) == ("failed", reason)
    assert SERVER_TEXT not in repr(state) and handled(root) == set()


def test_a_refused_login_fails_the_check_and_stores_no_start_date(tmp_path):
    configure(tmp_path, since=None, password="wrong password")
    state = run(make(tmp_path, imap(mail(1))), since=SINCE)
    assert (state["status"], state["reason"]) == ("failed", "login")
    assert read_mailbox(tmp_path).since is None and handled(tmp_path) == set()


def test_a_folder_that_cannot_be_selected_fails_the_check_and_marks_nothing(root):
    fake = imap(mail(1), errors={"select_folder": imaplib.IMAP4.error(SERVER_TEXT)})
    state = run(make(root, fake))
    assert (state["status"], state["reason"]) == ("failed", "folder")
    assert handled(root) == set() and read_mailbox(root).last_check_at is None


def test_a_failure_while_listing_the_folders_fails_the_check(root):
    fake = imap(mail(1), errors={"list_folders": BrokenPipeError(SERVER_TEXT)})
    state = run(make(root, fake))
    assert (state["status"], state["reason"]) == ("failed", "protocol")
    assert SERVER_TEXT not in repr(state)


def test_a_check_whose_last_step_fails_still_frees_the_slot(root):
    class DeletingOnce(StubFinder):
        deleted = False

        def __call__(self, *args, **options):
            if not self.deleted:  # the settings vanish before the check ends
                self.deleted = True
                (root / "mailbox.json").unlink()
            return super().__call__(*args, **options)

    checks = make(root, imap(mail(1)), DeletingOnce({"mail 1": found(A)}))
    state = run(checks)
    assert state["status"] == "failed" and state["error"] is not None
    configure(root)
    assert run(checks)["status"] == "done"  # not refused as busy


def test_a_failed_check_does_not_set_the_time_of_the_last_check(root):
    run(make(root, imap(mail(1)), key=None))
    assert read_mailbox(root).last_check_at is None


def test_a_connection_lost_while_reading_keeps_what_was_read(root):
    fake = Dropping({"Posteingang": FakeFolder(validity=7, mails=[mail(1), mail(2), mail(3)])},
                    password=PASSWORD, allowed=2)
    finder = StubFinder({"mail 1": found("https://jobs.example.org/a")})
    state = run(make(root, fake, finder))
    assert (state["status"], state["interrupted"], state["read"], state["total"]) == (
        "done", "protocol", 2, 3)
    assert [m["subject"] for m in state["mails"]] == ["Subject 1"] and handled(root) == {2}
    assert SERVER_TEXT not in repr(state)
    again = StubFinder()
    assert run(make(root, imap(mail(1), mail(2), mail(3)), again))["total"] == 2  # 1 offered, 3 new


def test_a_connection_lost_before_the_first_mail_is_a_failed_check(root):
    fake = Dropping({"Posteingang": FakeFolder(validity=7, mails=[mail(1)])},
                    password=PASSWORD, allowed=0)
    state = run(make(root, fake))
    assert (state["status"], state["reason"], state["interrupted"]) == ("failed", "protocol", None)
    assert handled(root) == set()


# --- the real finder ----------------------------------------------------------------------


def test_a_known_sender_is_read_by_its_rule_and_no_model_is_called(demo_copy):
    configure(demo_copy)
    raw = build_mail("<linkedin@example.org>", html=fixture("linkedin-digest.html"))
    fake = imap(FakeMail(1, raw, DAY))
    intake = Intake(demo_copy, Untouchable(), NoGuard())
    checks = MailboxChecks(intake, StubRuns(), record=demo_copy / "record.jsonl",
                           password_file=demo_copy / "pw", key=KEY, connect=connector(fake))
    offered, = run(checks)["mails"]
    assert offered["preview"]["read_by"] == ["linkedin"]
    assert len(offered["preview"]["entries"]) == 6


def test_the_folder_list_and_a_check_read_the_account_and_its_password_under_the_lock(
        root, monkeypatch):
    # The pair must not mix: a save between the two reads would send one account's password
    # to the other's server. Saving the account holds the same lock (`credentials`).
    checks = make(root, imap(mail(1)))
    held = []
    read = mailbox_secret.read
    monkeypatch.setattr(mailbox_secret, "read",
                        lambda *args: held.append(checks._lock.locked()) or read(*args))
    checks.folders()
    run(checks)
    assert held == [True, True]


def test_the_folder_list_waits_while_the_credentials_are_being_saved(root):
    checks = make(root, imap())
    listed = threading.Event()
    with checks.credentials():
        threading.Thread(target=lambda: (checks.folders(), listed.set()), daemon=True).start()
        assert not listed.wait(0.2)
    assert listed.wait(5)


# --- one link offered once per check -------------------------------------------------------

JOB = "https://www.linkedin.com/jobs/view/3912345678"
JOB_SLUG = "https://de.linkedin.com/jobs/view/platform-engineer-at-acme-3912345678?trk=alert"
JOB_COMM = "https://www.linkedin.com/comm/jobs/view/3912345678?refId=abc&trackingId=def"


def entry_of(mail_: dict, index: int = 0) -> dict:
    return mail_["preview"]["entries"][index]


def test_the_same_posting_in_three_mails_is_offered_in_the_first_only(root):
    finder = StubFinder({"mail 1": found(JOB), "mail 2": found(JOB_SLUG),
                         "mail 3": found(JOB_COMM, A)})
    state = run(make(root, imap(mail(1), mail(2), mail(3)), finder))
    first, second, third = state["mails"]
    assert "offered_in" not in entry_of(first)
    expected = {"key": "0", "sender": "jobs@example.org", "subject": "Subject 1"}
    assert entry_of(second)["offered_in"] == expected
    assert entry_of(third)["offered_in"] == expected and "offered_in" not in entry_of(third, 1)


# --- a hand-settled link in a pick list (design 169 D4) -----------------------------------

SETTLED_A = "https://www.linkedin.com/jobs/view/4100000123"
SETTLED_B = "https://www.linkedin.com/jobs/view/4100000456"


def settled_in(root, *links: tuple[str, str]) -> None:
    """Write the unsettled links list with one row settled by hand per `(url, outcome)`."""
    rows = [UnsettledLink.model_validate({
        "url": url, "title": "Old title", "source": "mailbox", "state": "unread", "tries": 1,
        "added_at": DAY, "settled": {"outcome": outcome, "at": DAY}}) for url, outcome in links]
    update_unsettled_links(root, lambda current: UnsettledLinks(schema_version="1", links=rows))


def with_real_finder(root, fake, **options) -> MailboxChecks:
    """A check over `fake` that reads its mails with the real `alert_mail.preview`."""
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    return make(root, fake, alert_mail.preview, **options)


def digest_of(*links: str) -> str:
    return "\n".join(f"Role {n}\n{link}" for n, link in enumerate(links))


def test_a_mailbox_check_marks_a_settled_link_with_its_outcome(root):
    """posting-intake → Scenario: Mailbox check with a settled link."""
    settled_in(root, (SETTLED_A, "unreachable"))
    state = run(with_real_finder(root, imap(mail(1, digest_of(SETTLED_A, SETTLED_B)))))
    first, second = state["mails"][0]["preview"]["entries"]
    assert (first["url"], first["settled"]) == (SETTLED_A, {"outcome": "unreachable"})
    assert (second["url"], second["settled"]) == (SETTLED_B, None)


def test_a_settled_link_in_two_mails_is_marked_in_each_and_offered_in_neither(root):
    """posting-intake → Scenario: Settled link in two mails; the link that is not settled
    still names the first mail."""
    settled_in(root, (SETTLED_A, "closed"))
    both = digest_of(SETTLED_A, SETTLED_B)
    state = run(with_real_finder(root, imap(mail(1, both), mail(2, both + "\n"))))
    first, second = (m["preview"]["entries"] for m in state["mails"])
    assert [e["settled"] for e in first] == [{"outcome": "closed"}, None]
    assert [e["settled"] for e in second] == [{"outcome": "closed"}, None]
    assert "offered_in" not in first[0] and "offered_in" not in second[0]
    assert second[1]["offered_in"]["key"] == "0"


def test_a_settled_oversized_mail_read_on_request_is_marked(root):
    settled_in(root, (SETTLED_A, "closed"))
    checks = with_real_finder(root, imap(mail(1, digest_of(SETTLED_A, SETTLED_B) + "\n" + HUGE),
                                    mail(2)))
    check_id = checks.start()
    settle(checks, check_id)
    read = checks.read_oversized(check_id, "0")
    assert [e["settled"] for e in read["preview"]["entries"]] == [{"outcome": "closed"}, None]


def test_a_link_offered_twice_inside_one_mail_is_not_marked(root):
    finder = StubFinder({"mail 1": found(JOB, JOB_SLUG)})
    state = run(make(root, imap(mail(1)), finder))
    assert all("offered_in" not in entry for entry in state["mails"][0]["preview"]["entries"])


def test_an_ambiguous_entry_never_becomes_the_offer_for_its_link(root):
    ambiguous = found(JOB, JOB)  # one link, two titles in this mail
    ambiguous["entries"] = [entry | {"ambiguous": True} for entry in ambiguous["entries"]]
    finder = StubFinder({"mail 1": ambiguous, "mail 2": found(JOB_SLUG)})
    checks = make(root, imap(mail(1), mail(2)), finder)
    check_id = checks.start()
    first, second = settle(checks, check_id)["mails"]
    assert all("offered_in" not in entry for entry in first["preview"]["entries"])
    assert "offered_in" not in entry_of(second)
    chosen = [RunEntry(JOB_SLUG, "Platform Engineer")]
    assert checks.finish(check_id, chosen) == "run-1"
    assert checks._alert_runs.started == [chosen]
    assert handled(root) == {1, 2}  # both mails that list the link


def test_an_oversized_mail_read_on_request_names_the_mail_that_offers_its_link(root):
    finder = StubFinder({"mail 1": found(JOB), "mail 2": found(JOB_SLUG)})
    checks = make(root, imap(mail(1, html=f"<p>{HUGE}</p>"), mail(2)), finder)
    check_id = checks.start()
    settle(checks, check_id)
    mail_ = checks.read_oversized(check_id, "0")
    assert entry_of(mail_)["offered_in"] == {
        "key": "1", "sender": "jobs@example.org", "subject": "Subject 2"}
    assert entry_of(checks.read(check_id)["mails"][0])["offered_in"]["key"] == "1"


def test_a_finish_accepts_another_tracking_form_of_an_offered_link_and_refuses_the_rest(root):
    finder = StubFinder({"mail 1": found(JOB), "mail 2": found(JOB_SLUG)})
    checks = make(root, imap(mail(1), mail(2)), finder)
    check_id = checks.start()
    settle(checks, check_id)
    with pytest.raises(EntryNotOfferedError):
        checks.finish(check_id, [RunEntry("https://www.linkedin.com/jobs/view/1", "x")])
    chosen = [RunEntry(JOB_COMM, "Platform Engineer")]
    assert checks.finish(check_id, chosen) == "run-1"
    assert checks._alert_runs.started == [chosen]
