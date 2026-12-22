import json
from datetime import UTC, datetime

import pytest
from conftest import write_json
from pydantic import ValidationError

from jobadvaisor.data.loader import DataRepositoryError, load
from jobadvaisor.data.models import (
    ExtractionLabels,
    Label,
    PolicyPack,
    Pool,
    Posting,
    Profile,
    Score,
    stored_with,
)
from jobadvaisor.data.writer import create_posting, read_posting, update_posting

AT = "2026-01-05T09:00:00Z"

POSTING = {
    "schema_version": "1",
    "title": "Backend Engineer",
    "company": "Example Corp",
    "location_raw": "Remote",
    "text": "We build things.",
    "source_type": "url",
    "urls": ["https://jobs.example.com/1"],
    "added_at": AT,
}
GUARD = {"flagged": False, "categories": [], "checked_by": "mistral-moderation", "checked_at": AT}
POLICY_PACK = {
    "schema_version": "1",
    "exclusion_rules": [
        {"id": "no-night", "field": "text", "operator": "contains_any", "value": ["night shift"]},
        {"id": "no-intern", "field": "title", "operator": "matches_regex", "value": "(?i)intern"},
    ],
    "reason_chips": [{"id": "too-junior", "label": "too junior"}],
    "feature_set": [
        {"id": "seniority", "description": "Seniority", "type": "categorical",
         "options": ["junior", "senior"]},
        {"id": "tech_stack", "description": "Technologies", "type": "list",
         "options": ["python", "go"]},
        {"id": "remote", "description": "Remote possible", "type": "boolean"},
    ],
}


def with_(base: dict, **changes) -> dict:
    """Return a copy of `base` with `changes` applied; a value of `...` removes the key."""
    data = {**base, **changes}
    return {key: value for key, value in data.items() if value is not ...}


def test_minimal_valid_entities_load():
    Profile.model_validate({"schema_version": "1", "summary": "Backend developer"})
    PolicyPack.model_validate(POLICY_PACK)
    Posting.model_validate(POSTING)
    Label.model_validate({"schema_version": "1", "kind": "rating", "verdict": "positive",
                          "rated_at": AT})


@pytest.mark.parametrize("field", ["schema_version", "title", "company", "location_raw", "text",
                                   "source_type", "added_at"])
def test_posting_requires_field(field):
    with pytest.raises(ValidationError, match=field):
        Posting.model_validate(with_(POSTING, **{field: ...}))


@pytest.mark.parametrize(("field", "value"), [
    ("source_type", "email"),
    ("legacy_decision", "maybe"),
    ("schema_version", "3"),
    ("status", "archived"),
])
def test_posting_rejects_value_outside_enum(field, value):
    with pytest.raises(ValidationError, match=field):
        Posting.model_validate(with_(POSTING, **{field: value}))


def test_posting_rejects_unknown_field():
    with pytest.raises(ValidationError, match="id"):
        Posting.model_validate(with_(POSTING, id="abc"))


def test_url_posting_requires_a_url():
    with pytest.raises(ValidationError, match="urls"):
        Posting.model_validate(with_(POSTING, urls=[]))


def test_guard_is_optional_and_validated_when_present():
    assert Posting.model_validate(POSTING).guard is None
    assert Posting.model_validate(with_(POSTING, guard=GUARD)).guard.flagged is False
    with pytest.raises(ValidationError, match="checked_at"):
        Posting.model_validate(with_(POSTING, guard=with_(GUARD, checked_at=...)))


def test_timestamps_need_a_timezone():
    with pytest.raises(ValidationError, match="added_at"):
        Posting.model_validate(with_(POSTING, added_at="2026-01-05T09:00:00"))


@pytest.mark.parametrize("kind", ["rating", "imported_interest", "imported_rejection"])
def test_label_kinds_with_verdict_require_it(kind):
    with pytest.raises(ValidationError, match="verdict"):
        Label.model_validate({"schema_version": "1", "kind": kind, "rated_at": AT})


def test_not_preference_label_has_no_verdict():
    Label.model_validate({"schema_version": "1", "kind": "imported_not_preference",
                          "rated_at": AT})
    with pytest.raises(ValidationError, match="verdict"):
        Label.model_validate({"schema_version": "1", "kind": "imported_not_preference",
                              "verdict": "negative", "rated_at": AT})


def test_label_without_strength_loads_as_before():
    label = Label.model_validate({"schema_version": "1", "kind": "rating",
                                  "verdict": "positive", "rated_at": AT})
    assert label.strength is None


@pytest.mark.parametrize(("verdict", "strength"), [
    ("positive", "strong"), ("positive", "weak"), ("negative", "weak"), ("negative", "strong")])
def test_label_holds_each_of_the_four_levels(verdict, strength):
    label = Label.model_validate({"schema_version": "1", "kind": "rating", "verdict": verdict,
                                  "strength": strength, "rated_at": AT})
    assert (label.verdict, label.strength) == (verdict, strength)


def test_strength_needs_a_verdict():
    with pytest.raises(ValidationError, match="strength needs a verdict"):
        Label.model_validate({"schema_version": "1", "kind": "imported_not_preference",
                              "strength": "weak", "rated_at": AT})


@pytest.mark.parametrize(("field", "value"), [
    ("kind", "liked"), ("verdict", "neutral"), ("strength", "medium")])
def test_label_rejects_value_outside_enum(field, value):
    data = {"schema_version": "1", "kind": "rating", "verdict": "positive", "rated_at": AT}
    with pytest.raises(ValidationError, match=field):
        Label.model_validate(with_(data, **{field: value}))


def test_profile_rejects_unknown_remote_value():
    with pytest.raises(ValidationError, match="remote"):
        Profile.model_validate({"schema_version": "1", "summary": "x", "remote": "sometimes"})


@pytest.mark.parametrize("feature_type", ["categorical", "list"])
def test_option_features_require_options(feature_type):
    feature = {"id": "f", "description": "d", "type": feature_type}
    with pytest.raises(ValidationError, match="options"):
        PolicyPack.model_validate(with_(POLICY_PACK, feature_set=[feature]))


@pytest.mark.parametrize(("operator", "value"), [
    ("contains_any", "night shift"),
    ("equals", ["a", "b"]),
    ("matches_regex", "(unclosed"),
])
def test_exclusion_rule_value_must_fit_operator(operator, value):
    rule = {"id": "r", "field": "text", "operator": operator, "value": value}
    with pytest.raises(ValidationError, match="value"):
        PolicyPack.model_validate(with_(POLICY_PACK, exclusion_rules=[rule]))


def test_exclusion_rule_rejects_unknown_field():
    rule = {"id": "r", "field": "salary", "operator": "equals", "value": "x"}
    with pytest.raises(ValidationError, match="field"):
        PolicyPack.model_validate(with_(POLICY_PACK, exclusion_rules=[rule]))


def test_a_chip_may_name_the_verdict_it_belongs_to():
    chips = [{"id": "great-stack", "label": "toller Tech-Stack", "polarity": "positive"},
             {"id": "too-junior", "label": "zu junior", "polarity": "negative"},
             {"id": "location", "label": "Standort"}]
    pack = PolicyPack.model_validate(with_(POLICY_PACK, reason_chips=chips))
    assert [chip.polarity for chip in pack.reason_chips] == ["positive", "negative", None]
    with pytest.raises(ValidationError):
        PolicyPack.model_validate(with_(POLICY_PACK, reason_chips=[
            {"id": "x", "label": "x", "polarity": "neutral"}]))


def test_policy_pack_rejects_duplicate_chip_ids():
    chips = [{"id": "a", "label": "one"}, {"id": "a", "label": "two"}]
    with pytest.raises(ValidationError, match="duplicate"):
        PolicyPack.model_validate(with_(POLICY_PACK, reason_chips=chips))


def test_version_1_posting_reads_as_open_without_origin():
    posting = Posting.model_validate(POSTING)
    assert (posting.status, posting.origin) == ("open", None)


def test_version_2_posting_round_trips():
    data = with_(POSTING, schema_version="2", status="applied",
                 origin={"table": "High", "fit": "8", "status": "applied"})
    posting = Posting.model_validate(data)
    assert Posting.model_validate_json(posting.model_dump_json()) == posting
    assert posting.origin.fit == "8"


@pytest.mark.parametrize("status", ["open", "in_progress", "applied", "interview", "rejected",
                                    "done"])
def test_version_2_posting_loads_with_each_status(status):
    posting = Posting.model_validate(with_(POSTING, schema_version="2", status=status))
    assert posting.status == status


@pytest.mark.parametrize("status", ["in_progress", "interview", "rejected"])
def test_import_mapping_takes_the_new_statuses(status):
    pack = PolicyPack.model_validate(with_(POLICY_PACK, import_mapping={
        "values": {"a": status, "b": "applied", "c": "done", "d": "skip"}}))
    assert pack.import_mapping.values["a"] == status


def test_label_stays_at_version_1():
    with pytest.raises(ValidationError, match="schema_version"):
        Label.model_validate({"schema_version": "2", "kind": "rating", "verdict": "positive",
                              "rated_at": AT})


@pytest.mark.parametrize("value", [-1, 11])
def test_score_is_bounded_0_to_10(value):
    with pytest.raises(ValidationError, match="score"):
        Score.model_validate({"schema_version": "1", "score": value, "reasoning": "r",
                              "example_ids": [], "scored_at": AT})


def test_pool_defaults_and_pass_history():
    pool = Pool.model_validate({"schema_version": "1"})
    assert (pool.settings.correction_threshold, pool.settings.correction_rate) == (10, 0.3)
    assert pool.passes == []
    entry = {"finished_at": AT, "scored": 5, "corrections": 1, "rated": 12, "rate": 0.1}
    assert Pool.model_validate({"schema_version": "1", "passes": [entry]}).passes[0].scored == 5


def test_extraction_labels_hold_values_per_posting_and_feature():
    labels = ExtractionLabels.model_validate({
        "schema_version": "1", "min_accuracy": 0.8,
        "labels": {"p1": {"seniority": "senior", "tech_stack": ["python"], "remote": True}}})
    assert labels.min_accuracy == 0.8
    assert labels.labels["p1"]["tech_stack"] == ["python"]
    assert labels.labels["p1"]["remote"] is True


def test_extraction_labels_default_to_no_minimum_and_no_labels():
    labels = ExtractionLabels.model_validate({"schema_version": "1"})
    assert (labels.min_accuracy, labels.labels) == (None, {})


@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_extraction_labels_reject_a_minimum_outside_0_to_1(value):
    with pytest.raises(ValidationError, match="min_accuracy"):
        ExtractionLabels.model_validate({"schema_version": "1", "min_accuracy": value})


AVAILABILITY = {"state": "closed", "set_at": AT, "set_by": "check"}


@pytest.mark.parametrize("version", ["1", "2"])
def test_posting_without_availability_loads_as_never_checked(version):
    assert Posting.model_validate(with_(POSTING, schema_version=version)).availability is None


def test_availability_round_trips_on_a_posting():
    posting = Posting.model_validate(with_(POSTING, availability=AVAILABILITY))
    assert posting.availability.state == "closed"
    assert Posting.model_validate_json(posting.model_dump_json()) == posting


@pytest.mark.parametrize(("field", "value"), [
    ("state", "gone"), ("set_by", "robot"), ("set_at", "2026-01-05T09:00:00")])
def test_availability_rejects_a_bad_value(field, value):
    with pytest.raises(ValidationError, match=field):
        Posting.model_validate(with_(POSTING, availability={**AVAILABILITY, field: value}))


def test_policy_pack_without_closed_rules_loads():
    assert PolicyPack.model_validate(POLICY_PACK).closed_rules is None


def test_policy_pack_holds_closed_rules_with_one_marker_each():
    rules = [{"host": "linkedin.com", "redirect_marker": "trk=gone"},
             {"host": "jobs.example.com", "text_marker": "position filled"}]
    pack = PolicyPack.model_validate(with_(POLICY_PACK, closed_rules=rules))
    assert [(rule.host, rule.redirect_marker, rule.text_marker) for rule in pack.closed_rules] == [
        ("linkedin.com", "trk=gone", None), ("jobs.example.com", None, "position filled")]


BOARD, EMPLOYER = "https://jobs.example.com/1", "https://employer.example.org/careers/1"


def test_a_posting_without_added_links_was_stored_with_every_link():
    """data-repository → Scenario: Posting file without added links."""
    for version in ("1", "2"):
        posting = Posting.model_validate(with_(POSTING, schema_version=version,
                                               urls=[BOARD, EMPLOYER]))
        assert posting.added_urls is None and stored_with(posting) == [BOARD, EMPLOYER]


def test_an_added_link_round_trips_and_is_not_one_it_was_stored_with(tmp_path):
    """data-repository → Scenario: Link added; a posting with none is written without the key,
    and `null` (what emptying the list writes) loads like an absent field."""
    plain = create_posting(tmp_path, "plain", Posting.model_validate(POSTING))
    assert "added_urls" not in (tmp_path / "postings" / f"{plain}.json").read_text()
    posting = Posting.model_validate(with_(POSTING, urls=[BOARD, EMPLOYER], added_urls=[EMPLOYER]))
    posting_id = create_posting(tmp_path, "added", posting)
    assert read_posting(tmp_path, posting_id) == posting
    assert stored_with(posting) == [BOARD]
    emptied = update_posting(tmp_path, posting_id, {"added_urls": None})
    assert emptied.added_urls is None and stored_with(emptied) == [BOARD, EMPLOYER]
    assert read_posting(tmp_path, posting_id) == emptied


def test_a_status_change_is_recorded_with_its_time_oldest_first(tmp_path):
    """data-repository → Scenario: Status change recorded."""
    posting_id = create_posting(tmp_path, "p", Posting.model_validate(POSTING))
    before = datetime.now(UTC)
    update_posting(tmp_path, posting_id, {"status": "in_progress"})
    update_posting(tmp_path, posting_id, {"status": "applied"})
    after = datetime.now(UTC)
    stored = read_posting(tmp_path, posting_id)
    assert [change.status for change in stored.status_changes] == ["in_progress", "applied"]
    first, second = (change.at for change in stored.status_changes)
    assert before <= first <= second <= after
    assert (stored.status, stored.schema_version) == ("applied", "2")


def test_the_same_status_again_records_nothing(tmp_path):
    """data-repository → Scenario: Same status again; also a write of the default open."""
    posting_id = create_posting(tmp_path, "p", Posting.model_validate(POSTING))
    update_posting(tmp_path, posting_id, {"status": "open"})
    assert read_posting(tmp_path, posting_id).status_changes is None
    update_posting(tmp_path, posting_id, {"status": "in_progress"})
    update_posting(tmp_path, posting_id, {"status": "in_progress"})
    assert [c.status for c in read_posting(tmp_path, posting_id).status_changes] == ["in_progress"]


def test_a_file_holding_null_changes_takes_a_status_change(tmp_path):
    """A file with `"status_changes": null` is valid; the change is recorded as the first."""
    posting_id = create_posting(tmp_path, "p", Posting.model_validate(POSTING))
    path = tmp_path / "postings" / f"{posting_id}.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"status_changes": None}))
    update_posting(tmp_path, posting_id, {"status": "in_progress"})
    assert [c.status for c in read_posting(tmp_path, posting_id).status_changes] == ["in_progress"]


def test_a_write_without_a_status_keeps_the_recorded_changes(tmp_path):
    posting_id = create_posting(tmp_path, "p", Posting.model_validate(POSTING))
    update_posting(tmp_path, posting_id, {"status": "done"})
    update_posting(tmp_path, posting_id, {"title": "Renamed"})
    stored = read_posting(tmp_path, posting_id)
    assert stored.title == "Renamed" and [c.status for c in stored.status_changes] == ["done"]


def test_a_posting_file_without_recorded_changes_loads_with_its_status(tmp_path):
    """data-repository → Scenario: Posting file without recorded changes."""
    for version in ("1", "2"):
        posting = Posting.model_validate(with_(POSTING, schema_version=version))
        assert posting.status_changes is None and posting.status == "open"
    kept = Posting.model_validate(with_(POSTING, schema_version="2", status="rejected"))
    assert kept.status_changes is None and kept.status == "rejected"


@pytest.mark.parametrize("added", [["https://elsewhere.example.net/1"], [f"{BOARD}/"]])
def test_an_added_link_outside_the_links_is_invalid(added):
    """data-repository → Scenario: Added link not among the links (by exact string)."""
    with pytest.raises(ValidationError, match="added_urls"):
        Posting.model_validate(with_(POSTING, added_urls=added))


@pytest.mark.parametrize("rule", [
    {"host": "jobs.example.com"},
    {"host": "jobs.example.com", "redirect_marker": "a", "text_marker": "b"},
    {"host": "jobs.example.com", "text_marker": ""},
    {"host": "https://jobs.example.com/", "text_marker": "filled"},
    {"host": "localhost", "text_marker": "filled"},
])
def test_closed_rule_needs_exactly_one_marker_and_a_host(rule):
    with pytest.raises(ValidationError, match="closed_rules"):
        PolicyPack.model_validate(with_(POLICY_PACK, closed_rules=[rule]))


@pytest.mark.parametrize("changes", [{}, {"cut_rules": None}, {"cut_rules": []}],
                         ids=["missing", "null", "empty"])
def test_policy_pack_without_cut_rules_loads(changes):
    """data-repository -> Scenario: Existing policy pack."""
    assert not PolicyPack.model_validate(with_(POLICY_PACK, **changes)).cut_rules


def test_policy_pack_holds_cut_rules_with_an_optional_end_marker():
    rules = [{"host": "jobs.example.com", "start": "Your fit", "end": "About the role"},
             {"host": "jobs.example.com", "start": "Similar openings"}]
    pack = PolicyPack.model_validate(with_(POLICY_PACK, cut_rules=rules))
    assert [(rule.host, rule.start, rule.end) for rule in pack.cut_rules] == [
        ("jobs.example.com", "Your fit", "About the role"),
        ("jobs.example.com", "Similar openings", None)]


@pytest.mark.parametrize("rule", [
    {"host": "jobs.example.com"},
    {"host": "jobs.example.com", "start": ""},
    {"host": "jobs.example.com", "start": "Your fit", "end": ""},
    {"host": "https://jobs.example.com/", "start": "Your fit"},
    {"start": "Your fit"},
])
def test_cut_rule_needs_a_host_and_non_empty_markers(rule):
    with pytest.raises(ValidationError, match="cut_rules"):
        PolicyPack.model_validate(with_(POLICY_PACK, cut_rules=[rule]))


def test_invalid_cut_rule_names_file_and_position(data_repository):
    """data-repository -> Scenario: Rule with an empty end marker."""
    path = data_repository / "policy-pack.json"
    rules = [{"host": "jobs.example.com", "start": "Your fit"},
             {"host": "jobs.example.com", "start": "Similar openings", "end": ""}]
    write_json(path, {**json.loads(path.read_text()), "cut_rules": rules})
    with pytest.raises(DataRepositoryError) as error:
        load(data_repository)
    assert "policy-pack.json: cut_rules[1].end: " in str(error.value)
