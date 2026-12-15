"""Tracking links in a mailbox check (`206-tracking-link-preview` design → Entry contract):
the real finder resolves each mail's picks, offers compare cleaned destinations across mails,
a locked entry is never an offer, and the finished pick list marks its mails handled."""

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
from jobadvaisor.intake.alert_runs import AlertRuns, RunEntry, keep_locked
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


def checks(root, runs=None, intake=None) -> MailboxChecks:
    fake = imap(mail(1, html=MAIL), mail(2, html=SECOND))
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
