"""Tracking links in a mailbox check (`206-tracking-link-preview` design → Entry contract):
the real finder resolves each mail's picks, offers compare cleaned destinations across mails,
a locked entry is never an offer, and the finished pick list marks its mails handled."""

import json

import httpx
import pytest
from conftest import FakeStructuredModel, SpacingClock, write_json
from test_alert_mail_model import number_of
from test_alert_runs import fake_add, finished
from test_guard import THRESHOLDS, StubClassifier
from test_mailbox_checks import (
    KEY,
    StubRuns,
    configure,
    connector,
    handled,
    imap,
    mail,
    settle,
)
from test_tracking_links import (
    ALL_THREE,
    DATEN,
    MAIL,
    PRIVATE,
    TARGET_DATEN,
    TARGET_TECHNIK,
    TECHNIK,
    Tracker,
    trk,
)
from test_triage_graph import POLICY_PACK

import jobadvaisor.intake.alert_runs as runs_module
from jobadvaisor.data.loader import DataRepositoryError
from jobadvaisor.data.models import MAX_UNSETTLED_TITLE
from jobadvaisor.data.writer import read_unsettled_links
from jobadvaisor.intake import alert_mail
from jobadvaisor.intake.alert_mail import clean_link
from jobadvaisor.intake.alert_runs import (
    AlertRunBusyError,
    AlertRuns,
    RunEntry,
    keep_locked,
)
from jobadvaisor.intake.duplicates import normalize_url
from jobadvaisor.intake.mailbox_checks import EntryNotOfferedError, MailboxChecks
from jobadvaisor.intake.postings import Intake, PostingNotFoundError
from jobadvaisor.tools.guard import ContentGuard

SECOND = MAIL.replace("TOKEN-", "TOKEN-B")  # the same postings behind other tracking links
PLATTFORM_URL = "https://app.example.com/jobs/plattform-engineer-4711"


@pytest.fixture
def tracker(monkeypatch):
    made = Tracker({trk(2): (302, TARGET_TECHNIK + PRIVATE), trk(90): (302, TARGET_DATEN + PRIVATE),
                    trk(2).replace("TOKEN-", "TOKEN-B"): (302, TARGET_TECHNIK + "?sso=OTHER"),
                    trk(90).replace("TOKEN-", "TOKEN-B"): (500, None)})
    monkeypatch.setattr(alert_mail, "tracking_transport", lambda: httpx.MockTransport(made))
    return made


@pytest.fixture
def root(tmp_path):
    configure(tmp_path)
    write_json(tmp_path / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(tmp_path / "policy-pack.json", POLICY_PACK | {"tracking_hosts": ["trk.example.com"]})
    return tmp_path


def intake_of(root) -> Intake:
    """An intake whose model picks the three postings of each of the two mails."""
    answer = {"postings": [{"link": number_of(MAIL, needle), "title": title}
                           for needle, title in ALL_THREE]}
    return Intake(root, FakeStructuredModel(answer, answer),
                  ContentGuard(StubClassifier(), THRESHOLDS))


def checks(root, runs=None, intake=None, first=MAIL, second=SECOND) -> MailboxChecks:
    fake = imap(mail(1, html=first), mail(2, html=second))
    return MailboxChecks(intake or intake_of(root), runs or StubRuns(),
                         record=root / "record.jsonl", password_file=root / "pw", key=KEY,
                         connect=connector(fake))


def done(made: MailboxChecks) -> dict:
    return settle(made, made.start())


def test_offers_compare_cleaned_destinations_and_skip_locked_entries(tracker, root):
    state = done(checks(root))
    first, second = (m["preview"]["entries"] for m in state["mails"])
    assert [(e["url"], e.get("offered_in")) for e in first] == [
        (TARGET_TECHNIK, None), (TARGET_DATEN, None), (PLATTFORM_URL, None)]
    assert second[0]["url"] == TARGET_TECHNIK and second[0]["offered_in"]["key"] == "0"
    assert second[1] == {"url": None, "title": DATEN, "ambiguous": False, "duplicate": None,
                         "settled": None, "login_walled": False,
                         "resolution_error": "request_failed"}
    assert second[2]["offered_in"]["key"] == "0"
    assert state["failed"] == []


def test_a_finished_pick_list_with_a_locked_entry_marks_its_mails_handled(tracker, root):
    """posting-intake → Scenario: Locked entries."""
    runs = StubRuns()
    made = checks(root, runs)
    check_id = done(made)["check_id"]
    made.finish(check_id, [RunEntry(TARGET_TECHNIK, TECHNIK), RunEntry(TARGET_DATEN, DATEN)])
    assert runs.started == [[RunEntry(TARGET_TECHNIK, TECHNIK), RunEntry(TARGET_DATEN, DATEN)]]
    assert handled(root) == {1, 2}


def test_a_locked_title_resolved_in_another_mail_is_not_kept(tracker, root):
    """posting-intake → Scenario: Locked entry offered elsewhere. Mail 2's Daten is locked, but
    mail 1 offers it."""
    made = checks(root)
    made.finish(done(made)["check_id"], [RunEntry(TARGET_TECHNIK, TECHNIK)])
    assert read_unsettled_links(root).locked is None


# --- the login addresses of a pick list (`207-tracking-link-read` design → D2) --------------------

TECHNIK_KEY, DATEN_KEY = normalize_url(TARGET_TECHNIK), normalize_url(TARGET_DATEN)
FROM_BOTH = {TECHNIK_KEY: TARGET_TECHNIK + "?sso=OTHER", DATEN_KEY: TARGET_DATEN + PRIVATE}


def logins_of(made: MailboxChecks, check_id: str) -> dict[str, str]:
    """The login addresses the check holds, by link key. No address may show in the check's
    state, its repr or the record of the previews."""
    check = made._checks[check_id]
    for text in (json.dumps(made.read(check_id)), json.dumps(check.state), repr(check),
                 (made._root / "record.jsonl").read_text()):
        assert "sso=" not in text
    return {key: address for key, (_, address) in check.logins.items()}


def test_the_check_holds_the_address_of_the_mail_received_last(tracker, root):
    """posting-intake → Scenario: Same posting in two mails. Daten's link in the later mail
    fails, so the earlier mail's address stays."""
    made = checks(root)
    assert logins_of(made, done(made)["check_id"]) == FROM_BOTH


def test_an_older_oversized_mail_read_later_keeps_the_address_of_the_newer_mail(tracker, root):
    big = MAIL + f"<p>{'x' * alert_mail.MAX_MAIL}</p>"
    made = checks(root, first=big)
    check_id = done(made)["check_id"]
    assert logins_of(made, check_id) == {TECHNIK_KEY: TARGET_TECHNIK + "?sso=OTHER"}
    read = made.read_oversized(check_id, "0")
    assert "sso=" not in json.dumps(read)
    assert logins_of(made, check_id) == FROM_BOTH


DIRECT = f'<p><a href="{TARGET_TECHNIK}">Direkt zur Stelle</a></p>'  # no tracking link


def walled_checks(root, first: str, second: str, *models: str) -> MailboxChecks:
    """A check over two mails on login-walled hosts. `models` names the mails in the order the
    model reads them; it picks Technik from `DIRECT` and all three postings from `MAIL`."""
    write_json(root / "policy-pack.json", POLICY_PACK | {
        "tracking_hosts": ["trk.example.com"],
        "login_wall_hosts": ["jobs.example.com", "app.example.com"]})
    answers = {DIRECT: {"postings": [{"link": 1, "title": TECHNIK}]},
               MAIL: {"postings": [{"link": number_of(MAIL, needle), "title": title}
                                   for needle, title in ALL_THREE]}}
    intake = Intake(root, FakeStructuredModel(*(answers[name] for name in models)),
                    ContentGuard(StubClassifier(), THRESHOLDS))
    return checks(root, intake=intake, first=first, second=second)


def assert_flags_follow_the_held_addresses(made: MailboxChecks, check_id: str) -> None:
    """Technik's entry is unmarked in both mails; Plattform has no held address and keeps its
    mark."""
    flags = [(e["url"], e["login_walled"]) for m in made.read(check_id)["mails"]
             for e in m["preview"]["entries"]]
    assert flags.count((TARGET_TECHNIK, False)) == 2 and (TARGET_TECHNIK, True) not in flags
    assert flags.count((PLATTFORM_URL, True)) == 1
    assert logins_of(made, check_id) == {TECHNIK_KEY: TARGET_TECHNIK + PRIVATE,
                                         DATEN_KEY: TARGET_DATEN + PRIVATE}


def test_a_later_mails_address_clears_the_login_wall_mark_of_the_offered_entry(tracker, root):
    """posting-intake → Scenario: Login wall with a login address, across mails."""
    made = walled_checks(root, DIRECT, MAIL, DIRECT, MAIL)
    assert_flags_follow_the_held_addresses(made, done(made)["check_id"])


def test_an_earlier_mails_address_clears_the_login_wall_mark_of_a_later_entry(tracker, root):
    made = walled_checks(root, MAIL, DIRECT, MAIL, DIRECT)
    assert_flags_follow_the_held_addresses(made, done(made)["check_id"])


def test_a_held_address_clears_the_login_wall_mark_of_a_mail_read_on_request(tracker, root):
    big = DIRECT + f"<p>{'x' * alert_mail.MAX_MAIL}</p>"
    made = walled_checks(root, big, MAIL, MAIL, DIRECT)
    check_id = done(made)["check_id"]
    assert made.read_oversized(check_id, "0")["preview"]["entries"][0]["login_walled"] is False
    assert_flags_follow_the_held_addresses(made, check_id)


def test_a_finished_pick_list_drops_the_address_of_an_unpicked_entry(tracker, root):
    """posting-intake → Scenario: Pick list finished with unpicked entries."""
    made = checks(root)
    check_id = done(made)["check_id"]
    assert DATEN_KEY in logins_of(made, check_id)
    made.finish(check_id, [RunEntry(TARGET_TECHNIK, TECHNIK)])
    assert logins_of(made, check_id) == {}


def test_an_account_change_drops_the_addresses(tracker, root):
    made = checks(root)
    check_id = done(made)["check_id"]
    assert logins_of(made, check_id) == FROM_BOTH
    with made.account_change():
        pass
    assert logins_of(made, check_id) == {}


def test_a_check_that_fails_after_it_read_its_mails_holds_no_address(tracker, root, monkeypatch):
    made, held = checks(root), []

    def broken(*args):  # the check's last write, after every mail was read
        check, = made._checks.values()
        held.extend(check.logins)
        raise OSError("disk full")

    monkeypatch.setattr("jobadvaisor.intake.mailbox_checks.update_mailbox", broken)
    state = done(made)
    assert (state["status"], state["error"]) == ("failed", "OSError")
    assert set(held) == {TECHNIK_KEY, DATEN_KEY}
    assert logins_of(made, state["check_id"]) == {}


@pytest.fixture
def daten_fails(monkeypatch):
    """Daten's tracking link fails in both mails: once by status, once by timeout."""
    made = Tracker({trk(2): (302, TARGET_TECHNIK + PRIVATE),
                    trk(2).replace("TOKEN-", "TOKEN-B"): (302, TARGET_TECHNIK + "?sso=OTHER"),
                    trk(90): (500, None),
                    trk(90).replace("TOKEN-", "TOKEN-B"): httpx.ReadTimeout("slow")})
    monkeypatch.setattr(alert_mail, "tracking_transport", lambda: httpx.MockTransport(made))


def test_a_finished_pick_list_keeps_a_locked_entry_once_by_title(daten_fails, root):
    """posting-intake → Scenario: Locked entries. Both mails hold Daten locked: one row, with
    the first mail's reason, and no part of a tracking link in the file."""
    runs = StubRuns()
    made = checks(root, runs)
    made.finish(done(made)["check_id"], [])
    assert runs.started == [] and handled(root) == {1, 2}
    [row] = read_unsettled_links(root).locked
    assert (row.title, row.reason) == (DATEN, "request_failed")
    assert "TOKEN" not in (root / "unsettled-links.json").read_text()
    again = checks(root)  # a later check that locks Daten again adds no second row
    again.finish(done(again)["check_id"], [])
    assert [row.title for row in read_unsettled_links(root).locked] == [DATEN]


def test_a_title_over_the_stored_length_is_kept_once_across_finishes(root):
    """A title is compared as it is stored (cut to `MAX_UNSETTLED_TITLE`), so a repeated
    finish adds no second row."""
    long = "Senior Engineer " * 30
    keep_locked(root, [(long, "timeout")])
    keep_locked(root, [(long, "timeout"), (long[:MAX_UNSETTLED_TITLE] + " anders", "timeout")])
    assert [row.title for row in read_unsettled_links(root).locked] == [
        long[:MAX_UNSETTLED_TITLE]]


def test_an_unwritable_list_refuses_the_finish_and_loses_no_locked_entry(daten_fails, root):
    """posting-intake → Scenario: Locked entry list cannot be written."""
    (root / "unsettled-links.json").write_text("{")
    runs = StubRuns()
    made = checks(root, runs)
    check_id = done(made)["check_id"]
    with pytest.raises(DataRepositoryError):
        made.finish(check_id, [RunEntry(TARGET_TECHNIK, TECHNIK)])
    assert runs.started == [] and handled(root) == set()


def test_a_tracking_address_is_not_offered(tracker, root):
    made = checks(root)
    check_id = done(made)["check_id"]
    with pytest.raises(EntryNotOfferedError):
        made.finish(check_id, [RunEntry(clean_link(trk(2)), TECHNIK)])
    assert handled(root) == set()


def test_the_run_and_the_list_of_unsettled_links_use_the_cleaned_destination(
        tracker, root, monkeypatch):
    monkeypatch.setattr(runs_module, "add_from_url", fake_add(
        {TARGET_DATEN: PostingNotFoundError([])}))
    intake = intake_of(root)
    runs = AlertRuns(intake, SpacingClock().throttle())
    made = checks(root, runs, intake)
    run_id = made.finish(done(made)["check_id"], [RunEntry(TARGET_DATEN, DATEN)])
    assert finished(runs, run_id)["entries"][0]["url"] == TARGET_DATEN
    assert [row.url for row in read_unsettled_links(root).links] == [TARGET_DATEN]


def test_a_finished_pick_list_hands_the_chosen_addresses_to_its_run(tracker, root, monkeypatch):
    """The finish holds the check's lock while the run starts, so a function that took the lock
    would never return. Plattform has no address, and the unchosen Daten is not handed over."""
    got = []

    def add(intake, url, *, allow_text_duplicate=False, login=None):
        got.append((url, login and login.address))
        raise PostingNotFoundError([])
    monkeypatch.setattr(runs_module, "add_from_url", add)
    intake = intake_of(root)
    runs = AlertRuns(intake, SpacingClock().throttle())
    made = checks(root, runs, intake)
    check_id = done(made)["check_id"]
    run_id = made.finish(check_id, [RunEntry(f"{TARGET_TECHNIK}/", TECHNIK),
                                    RunEntry(PLATTFORM_URL, "Plattform")])
    assert "sso=" not in json.dumps(finished(runs, run_id))
    assert got == [(f"{TARGET_TECHNIK}/", TARGET_TECHNIK + "?sso=OTHER"), (PLATTFORM_URL, None)]
    assert logins_of(made, check_id) == {}


def test_a_finish_hands_over_no_address_of_a_tracking_entry_and_keeps_them_when_refused(
        tracker, root):
    runs, handed = StubRuns(), []
    made = checks(root, runs)
    check_id = done(made)["check_id"]
    chosen = [RunEntry(TARGET_TECHNIK, TECHNIK, tracking=True), RunEntry(TARGET_DATEN, DATEN)]

    def refuse(entries, *, source, logins=None):
        handed.append(logins(entries))
        raise AlertRunBusyError("run-0")
    runs.start = refuse
    with pytest.raises(AlertRunBusyError):
        made.finish(check_id, chosen)
    assert handed == [{DATEN_KEY: TARGET_DATEN + PRIVATE}]
    assert logins_of(made, check_id) == FROM_BOTH
