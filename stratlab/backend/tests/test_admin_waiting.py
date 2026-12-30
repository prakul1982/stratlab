"""What waits for a person in Admin, as counts for Home (30 Dec 2026, the overhaul): the invites held for a look, the students who asked for their price and
the customer and supplier names not settled yet. Each counts only what waits; one that can't be read is left out and the other two still come."""
import pytest

from app import admin_waiting, invite_rewards, main, offers, supply_links
from tests import world as W
from tests.fake_db import headers

ADMIN, FREE = headers("admin-token"), headers("free-token")


@pytest.fixture
def waits(monkeypatch):
    monkeypatch.setattr(invite_rewards, "all_rows", lambda: {"a": {"status": "review"}, "b": {"status": "paid"}, "c": {"status": "review"}})
    monkeypatch.setattr(offers, "requests", lambda: [{"status": "pending"}, {"status": "approved"}, {"status": "rejected"}])
    monkeypatch.setattr(supply_links, "unsettled", lambda: 7)


def test_only_what_waits_is_counted(waits):
    assert admin_waiting.counts() == {"invites": 2, "students": 1, "names": 7}


def test_one_that_cannot_be_read_is_left_out_and_the_rest_still_come(waits, monkeypatch):
    def down():
        raise RuntimeError("the store is not answering")
    monkeypatch.setattr(offers, "requests", down)
    assert admin_waiting.counts() == {"invites": 2, "students": None, "names": 7}


def test_the_overview_carries_the_counts_for_an_admin_and_no_name(waits, monkeypatch):
    w = W.build(monkeypatch)
    try:
        r = w["client"].get("/admin/overview", headers=ADMIN)
        assert r.status_code == 200 and r.json()["server"]["waiting"] == {"invites": 2, "students": 1, "names": 7}
        assert w["client"].get("/admin/overview", headers=FREE).status_code in (401, 403)
    finally:
        w["close"]()
    assert main.app
