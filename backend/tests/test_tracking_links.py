"""Tracking links in an alert-mail preview (`206-tracking-link-preview` design → Finder,
Request boundary, Entry contract): the finder resolves the model's picks on listed tracking
hosts by reading redirect headers, never requests the destination, and groups by the cleaned
destination. The fake tracking service below is a recording `httpx.MockTransport`; no test
here touches the network."""

import httpx
import pytest
from conftest import FakeStructuredModel, write_json
from test_alert_mail import Untouchable, fixture
from test_alert_mail_model import number_of
from test_alert_mail_preview import settle
from test_api_alert_mails import client
from test_guard import THRESHOLDS, StubClassifier
from test_triage_graph import POLICY_PACK, add_posting

from jobadvaisor.intake import alert_mail
from jobadvaisor.intake.alert_mail import find_postings, preview
from jobadvaisor.intake.fetch import MAX_REDIRECTS
from jobadvaisor.intake.postings import Intake
from jobadvaisor.tools.guard import ContentGuard

HOSTS = ["trk.example.com"]
MAIL = fixture("unknown-redirect.html")
TECHNIK, DATEN, PLATTFORM = ("Leitung Technik:in (m/w/d)", "Leitung Daten:in (m/w/d)",
                             "Plattform Engineer:in (m/w/d)")


def trk(n: int) -> str:
    """The fixture's tracking link number `n`, as the mail has it."""
    return f"https://trk.example.com/ls/click?upn=TOKEN-{n}"


TARGET_TECHNIK = "https://jobs.example.com/stellen/leitung-technik-101"
TARGET_DATEN = "https://jobs.example.com/stellen/leitung-daten-202"
PRIVATE = "?sso=SECRET-SSO&utm_source=mail"  # personal parameters of a destination


class Tracker:
    """A fake tracking service: `routes` maps a request URL to `(status, location)` or to an
    exception it raises; any other URL answers 404. Records every request."""

    def __init__(self, routes: dict):
        self.routes, self.requests = routes, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.routes.get(str(request.url), (404, None))
        if isinstance(answer, Exception):
            raise answer
        status, location = answer
        return httpx.Response(status, headers={"Location": location} if location else {})

    @property
    def urls(self) -> list[str]:
        return [str(request.url) for request in self.requests]


@pytest.fixture
def tracker(monkeypatch):
    """The default tracking service: both job links of the fixture redirect to their own
    posting address with personal parameters."""
    made = Tracker({trk(2): (302, TARGET_TECHNIK + PRIVATE),
                    trk(90): (302, TARGET_DATEN + PRIVATE)})
    monkeypatch.setattr(alert_mail, "tracking_transport", lambda: httpx.MockTransport(made))
    return made


def picks(*needles: tuple[str, str]) -> FakeStructuredModel:
    """The model's answer: for each `(needle, title)` the number of the first kept link whose
    text holds `needle`."""
    return FakeStructuredModel({"postings": [
        {"link": number_of(MAIL, needle), "title": title} for needle, title in needles]})


ALL_THREE = (("Leitung Technik", TECHNIK), ("Leitung Daten", DATEN), ("Plattform", PLATTFORM))


def find(model=None, hosts=HOSTS, html=MAIL):
    guard = ContentGuard(StubClassifier(), THRESHOLDS)
    return find_postings(html, "", model=model or picks(*ALL_THREE), guard=guard,
                         tracking_hosts=hosts)


def shown(found) -> list[tuple]:
    return [(e.url, e.title, e.ambiguous, e.resolution_error) for e in found.entries]


# --- identity (task 2.1) ------------------------------------------------------------------------


def test_two_postings_behind_a_listed_host_get_their_own_cleaned_link(tracker):
    """posting-intake → Scenario: Two postings behind a listed host."""
    assert shown(find()) == [
        (TARGET_TECHNIK, TECHNIK, False, None), (TARGET_DATEN, DATEN, False, None),
        ("https://app.example.com/jobs/plattform-engineer-4711", PLATTFORM, False, None)]


def test_only_the_selected_tracking_links_are_requested_in_mail_order(tracker):
    """posting-intake → Scenario: Tracking chain (selected links only, no destination)."""
    find()
    assert tracker.urls == [trk(2), trk(90)]
    assert all(request.method == "GET" for request in tracker.requests)


def test_an_unlisted_host_keeps_todays_result_without_a_request(tracker):
    """posting-intake → Scenario: Two postings behind one redirect address."""
    assert [(e.url, e.ambiguous) for e in find(hosts=[]).entries] == [
        ("https://trk.example.com/ls/click", True), ("https://trk.example.com/ls/click", True),
        ("https://app.example.com/jobs/plattform-engineer-4711", False)]
    assert tracker.requests == []


def test_a_request_carries_no_cookie_credential_or_referrer_and_a_five_second_timeout(tracker):
    find()
    for request in tracker.requests:
        assert not {"cookie", "authorization", "referer"} & {name.lower() for name in
                                                            request.headers}
        assert request.extensions["timeout"] == {
            "connect": 5.0, "read": 5.0, "write": 5.0, "pool": 5.0}


def test_a_chain_through_another_listed_host_is_followed_by_headers_only(tracker):
    """posting-intake → Scenario: Tracking chain."""
    tracker.routes[trk(2)] = (302, "https://click.example.org/r?k=SECRET-K")
    tracker.routes["https://click.example.org/r?k=SECRET-K"] = (301, TARGET_TECHNIK + PRIVATE)
    find(hosts=["trk.example.com", "click.example.org"])
    assert tracker.urls == [trk(2), "https://click.example.org/r?k=SECRET-K", trk(90)]


def test_a_relative_location_is_joined_against_the_current_request(tracker):
    tracker.routes[trk(2)] = (307, "/ls/next?step=SECRET-STEP")
    tracker.routes["https://trk.example.com/ls/next?step=SECRET-STEP"] = (308, TARGET_TECHNIK)
    assert find().entries[0].url == TARGET_TECHNIK
    assert tracker.urls[:2] == [trk(2), "https://trk.example.com/ls/next?step=SECRET-STEP"]


def test_a_host_matches_itself_and_its_subdomains_only(tracker):
    """data-repository → Scenario: Host boundary."""
    tracker.routes[trk(2)] = (302, "https://a.trk.example.com/hop")
    tracker.routes["https://a.trk.example.com/hop"] = (302, "https://othertrk.example.com/job/7")
    first = find().entries[0]
    assert tracker.urls[:2] == [trk(2), "https://a.trk.example.com/hop"]
    assert "https://othertrk.example.com/job/7" not in tracker.urls
    assert first.url == "https://othertrk.example.com/job/7"


def test_the_last_allowed_hop_may_yield_the_destination(tracker):
    hops = [trk(2)] + [f"https://trk.example.com/hop/{n}" for n in range(1, MAX_REDIRECTS)]
    for here, there in zip(hops, hops[1:] + [TARGET_TECHNIK], strict=True):
        tracker.routes[here] = (302, there)
    assert find().entries[0].url == TARGET_TECHNIK
    assert tracker.urls[:MAX_REDIRECTS] == hops


def test_identical_picks_are_resolved_once(tracker):
    model = FakeStructuredModel({"postings": [
        {"link": number_of(MAIL, "Leitung Technik"), "title": TECHNIK},
        {"link": number_of(MAIL, "Leitung Technik"), "title": TECHNIK}]})
    assert shown(find(model)) == [(TARGET_TECHNIK, TECHNIK, False, None)]
    assert tracker.urls == [trk(2)]


def test_matching_titles_at_one_destination_collapse(tracker):
    tracker.routes[trk(3)] = (302, TARGET_TECHNIK + "?utm_campaign=x")
    model = FakeStructuredModel({"postings": [
        {"link": number_of(MAIL, "Leitung Technik"), "title": TECHNIK},
        {"link": number_of(MAIL, "Digitalagentur"), "title": "leitung  technik:in (m/w/d)"}]})
    assert shown(find(model)) == [(TARGET_TECHNIK, TECHNIK, False, None)]


def test_different_titles_at_one_destination_stay_ambiguous(tracker):
    """posting-intake → Scenario: Shared destination."""
    tracker.routes[trk(90)] = (302, TARGET_TECHNIK + PRIVATE)
    assert shown(find())[:2] == [(TARGET_TECHNIK, TECHNIK, True, None),
                                 (TARGET_TECHNIK, DATEN, True, None)]


def test_an_invalid_pick_causes_no_request(tracker):
    model = FakeStructuredModel({"postings": [{"link": 999, "title": TECHNIK},
                                              {"link": 0, "title": DATEN}]})
    assert find(model).entries == [] and tracker.requests == []


def test_a_fixed_rule_mail_sends_no_tracking_request(tracker):
    html = fixture("linkedin-digest.html") + MAIL
    found = find_postings(html, "", model=Untouchable(), guard=Untouchable(),
                          tracking_hosts=HOSTS)
    assert found.read_by == ["linkedin"] and tracker.requests == []


def test_the_entry_cap_applies_after_grouping(tracker, monkeypatch):
    monkeypatch.setattr(alert_mail, "MAX_ENTRIES", 2)
    found = find()
    assert [e.title for e in found.entries] == [TECHNIK, DATEN] and found.truncated


# --- locked entries (task 2.2) ------------------------------------------------------------------


@pytest.mark.parametrize(("answer", "code"), [
    (httpx.ReadTimeout("slow"), "timeout"),
    (httpx.ConnectTimeout("slow"), "timeout"),
    (httpx.ConnectError("refused"), "request_failed"),
    ((500, None), "request_failed"),
    ((404, None), "request_failed"),
    ((200, None), "no_redirect"),
    ((302, None), "no_redirect"),
    ((304, TARGET_TECHNIK), "no_redirect"),
    ((302, "http://127.0.0.1/job/1"), "invalid_target"),
    ((302, "ftp://jobs.example.com/job/1"), "invalid_target"),
    ((302, "https://jobs.example.com:99999/job/1"), "invalid_target"),
    ((302, "https://user@trk.example.com/hop"), "invalid_target"),
    ((302, "https://jobs.example.com/"), "not_posting"),
    ((302, "https://jobs.example.com/unsubscribe?x=1"), "not_posting"),
    ((302, "https://jobs.example.com/Sign-In?next=%2Fjob%2F1"), "not_posting"),
    ((302, "https://jobs.example.com/de/LogIn"), "not_posting"),
    ((302, "https://jobs.example.com/de/konto/uebersicht"), "not_posting"),
    ((302, "https://jobs.example.com/%61ccount/jobs"), "not_posting"),
    ((302, "https://jobs.example.com/anmelden"), "not_posting"),
])
def test_a_tracking_link_without_a_posting_is_locked_with_its_reason(tracker, answer, code):
    """posting-intake → Requirement: Unusable destination."""
    tracker.routes[trk(2)] = answer
    entries = shown(find())
    assert entries[0] == (None, TECHNIK, False, code)
    assert entries[1] == (TARGET_DATEN, DATEN, False, None)  # a later good entry survives


def test_too_many_listed_hops_lock_the_entry(tracker):
    hops = [trk(2)] + [f"https://trk.example.com/hop/{n}" for n in range(1, MAX_REDIRECTS + 1)]
    for here, there in zip(hops, hops[1:], strict=False):
        tracker.routes[here] = (302, there)
    assert shown(find())[0] == (None, TECHNIK, False, "too_many_redirects")
    assert len([url for url in tracker.urls if "/hop/" in url or "TOKEN-2" in url]) == MAX_REDIRECTS


def test_a_failing_and_a_resolved_link_of_one_title_give_one_entry(tracker):
    tracker.routes[trk(3)] = (500, None)
    model = FakeStructuredModel({"postings": [
        {"link": number_of(MAIL, "Leitung Technik"), "title": TECHNIK},
        {"link": number_of(MAIL, "Digitalagentur"), "title": TECHNIK}]})
    assert shown(find(model)) == [(TARGET_TECHNIK, TECHNIK, False, None)]


# --- the preview answer ---------------------------------------------------------------------------


@pytest.fixture
def intake(tmp_path):
    write_json(tmp_path / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(tmp_path / "policy-pack.json", POLICY_PACK | {"tracking_hosts": HOSTS})
    return Intake(tmp_path, picks(*ALL_THREE), ContentGuard(StubClassifier(), THRESHOLDS))


def test_a_locked_entry_has_no_link_and_its_reason(tracker, intake, tmp_path):
    tracker.routes[trk(2)] = (302, "https://jobs.example.com/signin")
    entries = preview(intake, MAIL, "", tmp_path / "alert-mails.jsonl")["entries"]
    assert entries[0] == {"url": None, "title": TECHNIK, "ambiguous": False, "duplicate": None,
                          "settled": None, "login_walled": False,
                          "resolution_error": "not_posting"}
    assert entries[1]["url"] == TARGET_DATEN and entries[1]["resolution_error"] is None


def test_a_destination_on_a_login_walled_host_is_marked(tracker, intake, tmp_path):
    """posting-intake → Scenario: Login wall."""
    tracker.routes[trk(2)] = (302, "https://www.xing.com/jobs/leitung-technik-101" + PRIVATE)
    entries = preview(intake, MAIL, "", tmp_path / "alert-mails.jsonl")["entries"]
    assert entries[0]["url"] == "https://www.xing.com/jobs/leitung-technik-101"
    assert entries[0]["login_walled"] is True


def test_a_stored_and_a_settled_destination_are_marked(tracker, intake, tmp_path):
    """posting-intake → Requirement: Destination identity."""
    add_posting(tmp_path, "p1", "Engineer 1")
    path = tmp_path / "postings" / "p1.json"
    path.write_text(path.read_text().replace(
        '"source_type"', f'"urls": ["{TARGET_TECHNIK}"], "source_type"', 1))
    settle(tmp_path, (TARGET_DATEN, "closed"))
    entries = preview(intake, MAIL, "", tmp_path / "alert-mails.jsonl")["entries"]
    assert entries[0]["duplicate"] == {"posting_id": "p1", "title": "Engineer 1"}
    assert entries[1]["settled"] == {"outcome": "closed"}


def test_a_saved_host_counts_for_the_next_preview_and_a_removed_one_no_longer(
        tracker, tmp_path, monkeypatch):
    """web-ui → Scenario: Last host removed; the policy is read per preview, no restart."""
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    add_posting(root, "p1", "Engineer 1")
    answer = {"postings": [{"link": number_of(MAIL, needle), "title": title}
                           for needle, title in ALL_THREE]}
    api = client(tmp_path, root, model=FakeStructuredModel(answer, answer),
                 classifier=StubClassifier())
    assert api.put("/policy-pack/tracking-hosts", json={"hosts": HOSTS}).status_code == 200
    entries = api.post("/alert-mails/preview", json={"html": MAIL}).json()["entries"]
    assert [e["url"] for e in entries[:2]] == [TARGET_TECHNIK, TARGET_DATEN]
    assert len(tracker.requests) == 2
    api.put("/policy-pack/tracking-hosts", json={"hosts": []})
    entries = api.post("/alert-mails/preview", json={"html": MAIL}).json()["entries"]
    assert [e["ambiguous"] for e in entries] == [True, True, False]
    assert len(tracker.requests) == 2
