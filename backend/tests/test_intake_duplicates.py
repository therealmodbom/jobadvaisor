import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from conftest import FakeStructuredModel, write_json
from fastapi.testclient import TestClient
from test_triage_graph import POLICY_PACK, Harness

from jobadvaisor.api.app import create_app
from jobadvaisor.data.demo_persona import FIXTURE_DIRECTORY
from jobadvaisor.data.loader import load
from jobadvaisor.data.models import Availability, Posting
from jobadvaisor.data.writer import (
    create_posting,
    delete_posting,
    read_posting,
    update_posting,
    write_availability,
)
from jobadvaisor.intake import postings as postings_module
from jobadvaisor.intake.duplicates import (
    CONTAINMENT_THRESHOLD,
    Duplicate,
    containment,
    duplicate_of,
    normalize_url,
    shingles,
    text_hash,
)
from jobadvaisor.intake.fetch import fetch_plain
from jobadvaisor.intake.postings import (
    Intake,
    Submission,
    add_from_url,
    add_submission,
    amend_posting,
    posting_urls,
)
from jobadvaisor.tools.guard import ContentGuard
from jobadvaisor.triage.runs import Runs

SENTENCES = [
    "Harbor Freight Analytics GmbH tracks container shipments across European ports",
    "We sell forecasts of arrival times and port congestion to logistics companies",
    "As a backend engineer you design and run the Go services behind our forecasting API",
    "You work with PostgreSQL, Kafka and Kubernetes on a platform that handles a few "
    "thousand events per second",
    "You share on-call duty with four colleagues and get a day off after every on-call week",
    "You review code, write design notes and mentor a working student",
    "We expect three or more years of backend development in a typed language",
    "Experience with Go is welcome but not required, since we help you switch",
    "Our office is in Bremen near the main station, and we work hybrid with two office days",
    "We offer thirty days of vacation, a learning budget and a public transport ticket",
    "Apply with a CV and a few lines about a system you are proud of",
    "Our hiring process has a short call, a take-home task and a conversation with the team",
]
TEXT = ". ".join(SENTENCES) + "."
OTHER = ". ".join(SENTENCES[:2] + [  # same company boilerplate, another role
    "As a data analyst you build the dashboards our customers use to plan berth slots",
    "You model delays from vessel positions and weather data in Python and SQL",
    "You present findings to customers together with our account managers",
    "You keep our metric definitions consistent across reports and the API",
    "We expect a degree in statistics, economics or a related field",
    "Experience with dbt and a BI tool such as Metabase is a plus",
    "Our office is in Bremen near the main station, and we work hybrid with two office days",
] + SENTENCES[9:]) + "."
FIELDS = {"title": "Backend Engineer", "company": "Harbor Freight Analytics GmbH",
          "location_raw": "Bremen"}


def posting(text: str) -> Posting:
    return Posting(schema_version="1", text=text, source_type="text", added_at=datetime.now(UTC),
                   **FIELDS)


class SlowClassifier:
    """A clean verdict after a pause, so concurrent submissions overlap."""

    name, thresholds = "slow", {"injection": 0.5}

    def classify(self, text):
        time.sleep(0.2)
        return {"injection": 0.0}


def test_concurrent_identical_submissions_store_one_posting(tmp_path):
    (tmp_path / "postings").mkdir()
    write_json(tmp_path / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(tmp_path / "policy-pack.json", POLICY_PACK)
    intake = Intake(tmp_path, FakeStructuredModel(), ContentGuard(SlowClassifier(),
                                                                  SlowClassifier.thresholds))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: add_submission(
            intake, Submission(TEXT, "text", supplied=FIELDS)), range(4)))
    assert len({posting_id for posting_id, _, _ in results}) == 1
    assert len(list((tmp_path / "postings").glob("*.json"))) == 1


def test_concurrent_postings_with_one_name_get_distinct_files(tmp_path):
    texts = [f"{TEXT} Variant {n}." for n in range(8)]
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda text: create_posting(tmp_path, "20261011-acme-engineer",
                                                        posting(text)), texts))
    assert len(set(ids)) == 8
    for posting_id, text in zip(ids, texts, strict=True):
        assert load_text(tmp_path, posting_id) == text


def load_text(root, posting_id) -> str:
    return json.loads((root / "postings" / f"{posting_id}.json").read_text())["text"]


@pytest.mark.parametrize("variant", [
    "https://www.example.test/jobs/42/",
    "HTTPS://Example.test/jobs/42?utm_source=mail&utm_medium=x#apply",
    "https://example.test/jobs/42?gclid=abc&trk=feed",
])
def test_url_variants_normalize_to_the_same_key(variant):
    assert normalize_url(variant) == normalize_url("https://example.test/jobs/42")


def test_hash_routes_are_part_of_the_url_key():
    assert normalize_url("https://example.test/#/jobs/1") != normalize_url(
        "https://example.test/#/jobs/2")
    assert normalize_url("https://example.test/#!/jobs/1") != normalize_url(
        "https://example.test/#!/jobs/2")


def test_a_short_posting_contained_in_a_longer_different_one_is_no_duplicate():
    short = ". ".join(SENTENCES[:2] + ["We are hiring a backend engineer"] + SENTENCES[9:]) + "."
    assert duplicate_of({"other": posting(OTHER)}, text=short) is None


def test_a_redirect_target_is_stored_after_the_submitted_url():
    assert posting_urls("https://lnk.example/x", "https://example.test/jobs/42") == [
        "https://lnk.example/x", "https://example.test/jobs/42"]


def test_the_page_url_is_not_stored_twice_under_another_spelling():
    assert posting_urls("https://example.test/jobs/42/",
                        "https://www.example.test/jobs/42?utm_source=a") == [
        "https://example.test/jobs/42/"]


def test_identity_bearing_query_parameters_are_kept():
    assert normalize_url("https://example.test/job?gh_jid=1") != normalize_url(
        "https://example.test/job?gh_jid=2")
    assert normalize_url("https://example.test/job?b=2&a=1") == normalize_url(
        "https://example.test/job?a=1&b=2")


def test_job_board_detail_urls_normalize_to_their_reference_number():
    assert normalize_url("https://www.arbeitsagentur.de/jobsuche/jobdetail/12-3-S?pos=4") == \
        normalize_url("https://arbeitsagentur.de/jobsuche/jobdetail/12-3-S")


STORED_LINKEDIN = "https://www.linkedin.com/jobs/view/4100000101"


@pytest.mark.parametrize("form", [
    "https://www.linkedin.com/jobs/view/4100000101/",
    "https://www.linkedin.com/comm/jobs/view/4100000101/?trackingId=TOKEN-1&otpToken=TOKEN-2",
    "https://de.linkedin.com/jobs/view/leitung-softwareplattform-at-nordlicht-4100000101",
    "https://www.linkedin.com/jobs/search/?currentJobId=4100000101&keywords=TOKEN-3",
])
def test_linkedin_job_forms_normalize_to_the_job_id(form):
    assert normalize_url(form) == normalize_url(STORED_LINKEDIN) == "linkedin:4100000101"


def test_linkedin_company_page_keeps_its_old_key():
    assert normalize_url("https://www.linkedin.com/company/example-group/") == \
        "linkedin.com/company/example-group"


@pytest.fixture
def intake(tmp_path):
    (tmp_path / "postings").mkdir()
    write_json(tmp_path / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(tmp_path / "policy-pack.json", POLICY_PACK)
    return Intake(tmp_path, FakeStructuredModel(*[FIELDS] * 4), ContentGuard(None, {}))


def test_a_text_duplicate_is_stored_on_request(intake):
    first, _, _ = add_submission(intake, Submission(TEXT, "url", ["https://a.example/job/1"]))
    again = Submission(TEXT, "url", ["https://b.example/job/2"])
    assert add_submission(intake, again)[2] == Duplicate(first, "text", 100, False)
    second, _, duplicate = add_submission(intake, again, allow_text_duplicate=True)
    assert duplicate is None and second != first and len(stored(intake.root)) == 2


def test_a_url_duplicate_is_never_stored_on_request(intake):
    first, _, _ = add_submission(intake, Submission(TEXT, "url", ["https://a.example/job/1"]))
    again = Submission(OTHER, "url", ["https://a.example/job/1?utm_source=x"])
    assert add_submission(intake, again, allow_text_duplicate=True)[2] == Duplicate(
        first, "url", None, False)
    assert len(stored(intake.root)) == 1


def test_add_from_url_passes_the_request_on(intake, site):
    page = f"{site}/static.html"
    first, _, _ = add_submission(intake, Submission(fetch_plain(page).text, "text"))
    assert add_from_url(intake, page)[2] == Duplicate(first, "text", 100, False)
    new, _, duplicate, _ = add_from_url(intake, page, allow_text_duplicate=True)
    assert duplicate is None and new != first
    assert add_from_url(intake, page)[2] == Duplicate(new, "url", None, False)  # not fetched


@pytest.mark.parametrize(("submitted", "expected"), [
    (Submission(OTHER, "url", ["https://a.example/job/1?utm_source=x"]), ("url", None)),
    (Submission(TEXT.upper().replace(". ", ".\n\n"), "text"), ("text", 100)),
    # 152 of the variant's 162 shingles are in TEXT: containment 0.938, floored
    (Submission(TEXT.replace(SENTENCES[8], "Our office is in Hamburg, and we work fully remote"),
                "text"), ("similar_text", 93)),
    # containment 1.0, but not the same text, so below 100
    (Submission(f"Posted 3 days ago · 120 applicants\n{TEXT}\nApply now. Report this job.",
                "text"), ("similar_text", 99)),
])
def test_a_duplicate_carries_the_similarity_of_its_text(intake, submitted, expected):
    """posting-intake → Similarity of a text duplicate: none by URL, 100 for the same text,
    else the floored containment, at most 99."""
    first, _, _ = add_submission(intake, Submission(TEXT, "url", ["https://a.example/job/1"]))
    assert add_submission(intake, submitted)[2] == Duplicate(first, *expected, False)
    assert len(stored(intake.root)) == 1


def test_another_linkedin_form_of_the_job_is_not_stored_twice():
    submitted = "https://www.linkedin.com/comm/jobs/view/4100000101/?otpToken=TOKEN-2"
    assert posting_urls(submitted, STORED_LINKEDIN) == [submitted]


def test_text_hash_ignores_case_and_whitespace():
    assert text_hash("Go  services\n\nBremen ") == text_hash("go services bremen")
    assert text_hash("Go services") != text_hash("Rust services")


def test_distinct_demo_postings_stay_below_the_threshold():
    sets = [shingles(posting.text) for posting in load(FIXTURE_DIRECTORY).postings.values()]
    nearest = max(containment(a, b) for i, a in enumerate(sets) for b in sets[i + 1:])
    assert nearest < CONTAINMENT_THRESHOLD


class Api:
    def __init__(self, tmp_path, root):
        harness = Harness(tmp_path, root)
        self.http = TestClient(create_app(
            Runs(harness.graph, harness.context),
            Intake(root, FakeStructuredModel(*[FIELDS] * 5), ContentGuard(None, {}))),
            raise_server_exceptions=False)

    def post(self, **form):
        return self.http.post("/postings", data=form)


@pytest.fixture
def api(tmp_path):
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK)
    return Api(tmp_path, root), root


def stored(root) -> list[str]:
    return sorted(path.stem for path in (root / "postings").glob("*.json"))


def test_same_url_again_returns_the_existing_posting_without_fetching(api, site):
    client, root = api
    first = client.post(url=f"{site}/static.html")
    again = client.post(url=f"{site}/static.html?utm_source=newsletter")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["duplicate_by"] == "url" and again.json()["attempts"] == []
    assert again.json()["posting_id"] == first.json()["posting_id"]
    assert stored(root) == [first.json()["posting_id"]]


def test_same_text_again_returns_the_existing_posting(api):
    client, root = api
    first = client.post(text=TEXT)
    again = client.post(text=TEXT.upper().replace(". ", ".\n\n"))
    assert again.status_code == 200 and again.json()["duplicate_by"] == "text"
    assert again.json()["posting_id"] == first.json()["posting_id"] and len(stored(root)) == 1


@pytest.mark.parametrize("variant", [
    f"Posted 3 days ago · 120 applicants\n{TEXT}\nApply now. Report this job.",
    TEXT.replace(SENTENCES[8], "Our office is in Hamburg, and we work fully remote"),
])
def test_near_identical_text_is_a_duplicate(api, variant):
    client, root = api
    first = client.post(text=TEXT)
    again = client.post(text=variant)
    assert again.status_code == 200 and again.json()["duplicate_by"] == "similar_text"
    assert again.json()["posting_id"] == first.json()["posting_id"] and len(stored(root)) == 1


def test_the_link_of_a_deleted_posting_stores_a_fresh_one_not_a_duplicate(api, site):
    client, root = api
    first = client.post(url=f"{site}/static.html")
    assert first.status_code == 201
    assert client.http.delete(f"/postings/{first.json()['posting_id']}").status_code == 204
    again = client.post(url=f"{site}/static.html?utm_source=newsletter")
    assert again.status_code == 201 and again.json()["duplicate"] is False
    assert again.json()["duplicate_by"] is None
    assert stored(root) == [again.json()["posting_id"]]
    assert not (root / "labels").exists() and not (root / "scores").exists()  # unrated, unscored


def test_the_text_of_a_deleted_posting_stores_a_fresh_one_not_a_duplicate(api):
    client, root = api
    first = client.post(text=TEXT)
    assert client.http.delete(f"/postings/{first.json()['posting_id']}").status_code == 204
    again = client.post(text=TEXT)
    assert again.status_code == 201 and again.json()["duplicate_by"] is None
    assert stored(root) == [again.json()["posting_id"]]


def test_a_different_posting_sharing_boilerplate_is_stored(api):
    client, root = api
    client.post(text=TEXT)
    assert client.post(text=OTHER).status_code == 201
    assert len(stored(root)) == 2


def test_a_short_text_is_compared_by_hash_only(api):
    client, root = api
    client.post(text=TEXT)
    teaser = ". ".join(SENTENCES[:2]) + "."
    assert client.post(text=teaser).status_code == 201


A, B = "https://a.example/job/1", "https://b.example/job/2"
SIMILAR = TEXT.replace(SENTENCES[8], "Our office is in Hamburg, and we work fully remote")


def stored_from(intake, *urls: str) -> str:
    """A posting stored from a link with TEXT, available as of its intake."""
    return add_submission(intake, Submission(TEXT, "url", list(urls)))[0]


def on_disk(intake, posting_id: str) -> Posting:
    return read_posting(intake.root, posting_id)


def file_of(intake, posting_id: str) -> bytes:
    return (intake.root / "postings" / f"{posting_id}.json").read_bytes()


@pytest.mark.parametrize("urls", [[A], []], ids=["from a link", "pasted"])
def test_a_link_for_a_stored_posting_is_added_to_it(intake, urls):
    """posting-intake → Scenario: Second link for a stored posting; neither an available nor
    a never checked (pasted) posting is reopened, and both become available by a check."""
    first = add_submission(intake, Submission(TEXT, "url" if urls else "text", urls))[0]
    posting_id, posting, duplicate = add_submission(intake, Submission(SIMILAR, "url", [B]))
    assert (posting_id, duplicate) == (first, Duplicate(first, "similar_text", 93, False))
    assert (posting.urls, posting.added_urls) == (urls + [B], [B])
    assert (posting.availability.state, posting.availability.set_by) == ("available", "check")
    assert posting == on_disk(intake, first) and len(stored(intake.root)) == 1


@pytest.mark.parametrize("state", ["closed", "unknown", "closed by hand"])
def test_a_closed_posting_is_reopened_by_an_added_link(intake, state):
    """posting-intake → Scenarios: Closed posting still open elsewhere, Hand setting
    replaced; an unknown state is replaced too."""
    first = stored_from(intake, A)
    if state == "closed by hand":
        amend_posting(intake.root, first, {}, False, availability="closed")
    else:
        update_posting(intake.root, first, {"availability": Availability(
            state=state, set_at=datetime.now(UTC), set_by="check").model_dump(mode="json")})
    before = datetime.now(UTC)
    _, posting, duplicate = add_submission(intake, Submission(TEXT, "url", [B]))
    assert duplicate == Duplicate(first, "text", 100, True)
    availability = on_disk(intake, first).availability
    assert (availability.state, availability.set_by) == ("available", "check")
    assert before <= availability.set_at <= datetime.now(UTC)
    assert posting.availability == availability


def test_every_new_address_the_text_came_from_is_added(intake):
    """The submitted link and the address the text came from, each by `normalize_url`."""
    first = stored_from(intake, A)
    redirect = "https://c.example/job/3"
    _, posting, _ = add_submission(intake, Submission(TEXT, "url", [B, redirect]))
    assert (posting.urls, posting.added_urls) == ([A, B, redirect], [B, redirect])
    assert on_disk(intake, first) == posting


def test_an_added_link_sets_an_available_posting_available_again_without_reopening(intake):
    first = stored_from(intake, A)
    earlier = on_disk(intake, first).availability
    _, _, duplicate = add_submission(intake, Submission(TEXT, "url", [B]))
    later = on_disk(intake, first).availability
    assert not duplicate.reopened and later.state == "available" and later.set_at > earlier.set_at


def test_a_page_with_a_closed_notice_adds_its_link_and_keeps_the_availability(intake):
    """posting-intake → Scenario: Added page shows a closed notice."""
    first = stored_from(intake, A)
    earlier = on_disk(intake, first).availability
    _, posting, duplicate = add_submission(intake, Submission(TEXT, "url", [B], closed=True))
    assert duplicate == Duplicate(first, "text", 100, False)
    assert posting.urls == [A, B] and on_disk(intake, first).availability == earlier


def test_a_link_the_posting_has_changes_nothing(intake):
    """posting-intake → Scenario: Link already stored (nothing fetched, nothing written)."""
    first = stored_from(intake, A)
    before = file_of(intake, first)
    assert add_from_url(intake, f"{A}?utm_source=mail")[2:] == (
        Duplicate(first, "url", None, False), [])
    assert file_of(intake, first) == before


@pytest.mark.parametrize("submission", [
    Submission(TEXT, "url", ["https://new.example/unreadable", A]),  # text found at a stored URL
    Submission(TEXT, "text"),
])
def test_a_duplicate_by_url_or_of_pasted_text_changes_nothing(intake, submission):
    """posting-intake → Scenario: Text found through a stored address; pasted text adds no
    link."""
    first = stored_from(intake, A)
    before = file_of(intake, first)
    _, _, duplicate = add_submission(intake, submission)
    assert duplicate.reason == ("url" if submission.urls else "text")
    assert file_of(intake, first) == before


def test_a_link_for_a_posting_deleted_before_the_write_is_stored_new(intake, monkeypatch):
    """posting-intake → Scenario: Posting deleted before the link is added."""
    first = stored_from(intake, A)
    real, calls = postings_module.duplicate_of, []

    def found_then_deleted(*args, **kwargs):
        found = real(*args, **kwargs)
        if not calls:
            delete_posting(intake.root, first)
        calls.append(found)
        return found
    monkeypatch.setattr(postings_module, "duplicate_of", found_then_deleted)
    posting_id, posting, duplicate = add_submission(intake, Submission(TEXT, "url", [B]))
    assert calls[0] == Duplicate(first, "text", 100) and duplicate is None
    assert stored(intake.root) == [posting_id] and posting.urls == [B]
    assert posting.added_urls is None


def test_two_adds_of_different_links_for_one_posting_keep_both(intake, monkeypatch):
    """Both adds read the repository before either writes; the re-read keeps both links."""
    first = stored_from(intake, A)
    both_read = threading.Barrier(2, timeout=5)
    real, reads = Intake.postings, []

    def read_together(self):
        postings = real(self)
        if len(reads) < 2:
            reads.append(1)
            both_read.wait()
        return postings
    monkeypatch.setattr(Intake, "postings", read_together)
    links = ["https://c.example/job/3", "https://d.example/job/4"]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda link: add_submission(
            intake, Submission(TEXT, "url", [link])), links))
    assert [duplicate.reason for _, _, duplicate in results] == ["text", "text"]
    posting = on_disk(intake, first)
    assert posting.urls[0] == A and sorted(posting.urls[1:]) == sorted(posting.added_urls) == links


def test_a_text_stored_by_a_concurrent_add_during_prepare_gets_the_link(intake, monkeypatch):
    """The re-check after `_prepare` adds the link too, so no text duplicate of a link add is
    returned without it."""
    real, other = postings_module._prepare, []

    def prepare_while_another_stores(intake_, submission, now=None):
        prepared = real(intake_, submission, now)
        if submission.urls == [B]:  # `_prepare` runs outside the lock
            other.append(stored_from(intake, A))
        return prepared
    monkeypatch.setattr(postings_module, "_prepare", prepare_while_another_stores)
    posting_id, posting, duplicate = add_submission(intake, Submission(TEXT, "url", [B]))
    assert (posting_id, duplicate) == (other[0], Duplicate(other[0], "text", 100, False))
    assert stored(intake.root) == other
    assert (posting.urls, posting.added_urls) == ([A, B], [B])


def test_a_check_started_before_an_add_keeps_the_availability_the_add_set(intake):
    """posting-intake → Scenario: Link added while a check runs, at the level of the record a
    check started from (`write_availability`)."""
    first = stored_from(intake, A)
    seen_by_check = on_disk(intake, first).availability  # available, as a check read it
    add_submission(intake, Submission(TEXT, "url", [B]))
    added = on_disk(intake, first).availability
    result = Availability(state="closed", set_at=datetime.now(UTC), set_by="check")
    assert write_availability(intake.root, first, result, seen_by_check) is False
    assert on_disk(intake, first).availability == added


def test_a_forced_add_fetches_an_added_link_again_and_moves_it(intake, closed_site):
    """posting-intake → Scenario: Stored anyway (`/open` and `/alt` serve the same text)."""
    stored_at, added = f"{closed_site.url}/open", f"{closed_site.url}/alt"
    first = add_from_url(intake, stored_at)[0]
    assert add_from_url(intake, added)[2] == Duplicate(first, "text", 100, False)
    closed = Availability(state="closed", set_at=datetime.now(UTC), set_by="user")
    update_posting(intake.root, first, {"availability": closed.model_dump(mode="json")})
    before = on_disk(intake, first)
    new, posting, duplicate, attempts = add_from_url(intake, added, allow_text_duplicate=True)
    assert duplicate is None and new != first and attempts  # fetched again
    assert closed_site.hits.count("/alt") == 2 and posting.urls == [added]
    after = on_disk(intake, first)
    assert (after.urls, after.added_urls) == ([stored_at], None)
    assert after.model_dump(exclude={"urls", "added_urls"}) == before.model_dump(
        exclude={"urls", "added_urls"})  # availability, fields and text stay
    assert add_from_url(intake, added)[2] == Duplicate(new, "url", None, False)


def test_a_forced_add_keeps_the_other_added_links(intake):
    first = stored_from(intake, A)
    other = "https://c.example/job/3"
    for link in (B, other):
        add_submission(intake, Submission(TEXT, "url", [link]))
    add_submission(intake, Submission(TEXT, "url", [f"{B}?utm_source=x"]),
                   allow_text_duplicate=True)
    after = on_disk(intake, first)
    assert (after.urls, after.added_urls) == ([A, other], [other])


def test_a_failed_detach_still_answers_the_stored_posting(intake, monkeypatch, caplog):
    """D5: the new posting is stored, so the add answers it; the link stays on both and the
    failure is logged with its type and the posting IDs, without the link."""
    first = stored_from(intake, A)
    add_submission(intake, Submission(TEXT, "url", [B]))

    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(postings_module, "update_posting", broken)
    new, posting, duplicate = add_submission(intake, Submission(TEXT, "url", [B]),
                                             allow_text_duplicate=True)
    assert duplicate is None and new != first and posting.urls == [B]
    assert stored(intake.root) == sorted([first, new])
    assert on_disk(intake, first).added_urls == [B]
    assert f"posting {new} is stored" in caplog.text
    assert f"stopped at {first} (OSError)" in caplog.text and B not in caplog.text


def test_a_forced_add_of_a_link_a_posting_was_stored_with_stays_a_duplicate(intake, closed_site):
    """posting-intake → Scenario: Link duplicate cannot be forced (nothing fetched)."""
    stored_at = f"{closed_site.url}/open"
    first = add_from_url(intake, stored_at)[0]
    add_from_url(intake, f"{closed_site.url}/alt")
    hits = list(closed_site.hits)
    assert add_from_url(intake, stored_at, allow_text_duplicate=True)[2:] == (
        Duplicate(first, "url", None, False), [])
    assert closed_site.hits == hits and stored(intake.root) == [first]


def answer_of(response) -> tuple:
    body = response.json()
    return (response.status_code, body["duplicate_by"], body["similarity"], body["reopened"])


def test_the_single_add_answers_the_similarity_and_whether_it_reopened(api, closed_site):
    """D7: the answer carries the posting as written, `similarity` and `reopened`."""
    client, root = api
    first = client.post(url=f"{closed_site.url}/open")
    assert answer_of(first) == (201, None, None, False)
    posting_id = first.json()["posting_id"]
    client.http.patch(f"/postings/{posting_id}", json={"availability": "closed"})
    added = client.post(url=f"{closed_site.url}/alt")
    assert answer_of(added) == (200, "text", 100, True)
    assert added.json()["posting"]["added_urls"] == [f"{closed_site.url}/alt"]
    assert added.json()["posting"]["availability"]["state"] == "available"
    assert answer_of(client.post(url=f"{closed_site.url}/alt")) == (200, "url", None, False)
    pasted = client.post(text=load(root).postings[posting_id].text)
    assert answer_of(pasted) == (200, "text", 100, False)


def test_force_stores_an_added_link_as_its_own_posting(api, closed_site):
    """posting-intake → Scenario: Stored anyway from a single add."""
    client, root = api
    first = client.post(url=f"{closed_site.url}/open").json()["posting_id"]
    client.post(url=f"{closed_site.url}/alt")
    forced = client.post(url=f"{closed_site.url}/alt", force="true")
    assert forced.status_code == 201 and forced.json()["posting_id"] != first
    assert load(root).postings[first].urls == [f"{closed_site.url}/open"]
    assert answer_of(client.post(url=f"{closed_site.url}/open", force="true"))[:2] == (
        200, "url")


@pytest.mark.parametrize("form", [{"text": TEXT, "force": "true"}, {"force": "true"}])
def test_force_needs_a_url(api, form):
    response = api[0].post(**form)
    assert response.status_code == 422 and response.json()["error"] == "invalid request"


def test_a_duplicate_in_several_links_names_its_reason(api, closed_site):
    client, _ = api
    client.post(url=f"{closed_site.url}/open")
    results = client.http.post("/postings/batch", json={"urls": [
        f"{closed_site.url}/alt", f"{closed_site.url}/open"]}).json()["results"]
    assert [(r["outcome"], r.get("duplicate_by")) for r in results] == [
        ("duplicate", "text"), ("duplicate", "url")]


def test_a_text_for_an_open_link_adds_the_link_and_leaves_a_closed_posting_closed(intake):
    """posting-intake → Scenario: Similar text stored
    (`openspec/changes/archive/2026-12-17-215-open-link-as-text/design.md` D3): a text or
    PDF read no page, so the availability stays and nothing is reopened."""
    first = stored_from(intake, A)
    update_posting(intake.root, first, {"availability": Availability(
        state="closed", set_at=datetime.now(UTC), set_by="check").model_dump(mode="json")})
    before = on_disk(intake, first).availability
    posting_id, posting, duplicate = add_submission(intake, Submission(SIMILAR, "text", [B]))
    assert (posting_id, duplicate) == (first, Duplicate(first, "similar_text", 93, False))
    assert (posting.urls, posting.added_urls) == ([A, B], [B])
    assert on_disk(intake, first).availability == before
    assert on_disk(intake, first).source_type == "url" and len(stored(intake.root)) == 1


@pytest.mark.parametrize("source_type", ["text", "pdf"])
def test_a_new_text_with_an_open_link_is_stored_never_checked_with_it(intake, source_type):
    """posting-intake → Scenario: Text for an open link: the link is one the posting was
    stored with, not an added one."""
    posting_id, posting, duplicate = add_submission(
        intake, Submission(TEXT, source_type, [B]))
    assert duplicate is None and posting.availability is None
    assert (posting.urls, posting.added_urls, posting.source_type) == ([B], None, source_type)
    assert on_disk(intake, posting_id).urls == [B]
