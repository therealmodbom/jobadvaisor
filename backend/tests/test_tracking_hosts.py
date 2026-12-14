"""Tracking hosts in the policy pack and their API (`206-tracking-link-preview` design →
Policy): an optional list that authorizes no host while it is absent, null or empty."""

import json

import pytest
from conftest import write_json
from pydantic import ValidationError
from test_api_alert_mails import client
from test_triage_graph import POLICY_PACK, add_posting

from jobadvaisor.data.models import PolicyPack
from jobadvaisor.data.writer import write_tracking_hosts


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path / "state"))
    root = tmp_path / "data"
    write_json(root / "profile.json", {"schema_version": "1", "summary": "Developer"})
    write_json(root / "policy-pack.json", POLICY_PACK | {"login_wall_hosts": ["xing.com"]})
    add_posting(root, "p1", "Engineer 1")
    return root


def test_the_policy_pack_takes_an_optional_host_list():
    assert PolicyPack(schema_version="1").tracking_hosts is None
    assert PolicyPack(schema_version="1", tracking_hosts=["trk.example.com"]).tracking_hosts == [
        "trk.example.com"]
    with pytest.raises(ValidationError):
        PolicyPack(schema_version="1", tracking_hosts=["https://trk.example.com/ls/click"])


@pytest.mark.parametrize("stored", [{}, {"tracking_hosts": None}, {"tracking_hosts": []}])
def test_an_absent_null_or_empty_list_reads_as_no_host(tmp_path, root, stored):
    write_json(root / "policy-pack.json", POLICY_PACK | stored)
    answer = client(tmp_path, root).get("/policy-pack/tracking-hosts")
    assert answer.status_code == 200 and answer.json() == {"hosts": []}


def test_a_saved_list_is_normalized_and_keeps_the_other_settings(tmp_path, root):
    api = client(tmp_path, root)
    saved = api.put("/policy-pack/tracking-hosts", json={
        "hosts": [" TRK.example.com", "", "trk.example.com", "click.example.org "]})
    assert saved.status_code == 200 and saved.json() == {
        "hosts": ["trk.example.com", "click.example.org"]}
    assert json.loads((root / "policy-pack.json").read_text()) == POLICY_PACK | {
        "login_wall_hosts": ["xing.com"],
        "tracking_hosts": ["trk.example.com", "click.example.org"]}
    assert api.get("/policy-pack/tracking-hosts").json() == {
        "hosts": ["trk.example.com", "click.example.org"]}


def test_an_invalid_list_is_rejected_and_nothing_written(tmp_path, root):
    api = client(tmp_path, root)
    api.put("/policy-pack/tracking-hosts", json={"hosts": ["trk.example.com"]})
    before = (root / "policy-pack.json").read_text()
    answer = api.put("/policy-pack/tracking-hosts",
                     json={"hosts": ["click.example.org", "https://trk.example.com/ls/click"]})
    assert answer.status_code == 422
    assert "https://trk.example.com/ls/click" in answer.json()["detail"]
    assert (root / "policy-pack.json").read_text() == before


def test_removing_the_last_host_stores_an_empty_list(tmp_path, root):
    api = client(tmp_path, root)
    api.put("/policy-pack/tracking-hosts", json={"hosts": ["trk.example.com"]})
    assert api.put("/policy-pack/tracking-hosts", json={"hosts": []}).json() == {"hosts": []}
    assert json.loads((root / "policy-pack.json").read_text())["tracking_hosts"] == []
    assert api.get("/policy-pack/tracking-hosts").json() == {"hosts": []}


def test_the_writer_changes_only_the_tracking_hosts(root):
    pack = write_tracking_hosts(root, ["trk.example.com"])
    assert pack.tracking_hosts == ["trk.example.com"] and pack.login_wall_hosts == ["xing.com"]
