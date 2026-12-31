"""Release 241: the Trade home's rule dots (GET /library/dots): StratLab's own rules only, a few figures each, one that never traded left out."""
import json

import pytest
from fastapi.testclient import TestClient

from app import auth, db, library
from app.main import app


@pytest.fixture
def api(monkeypatch):
    kept = {}

    def add(eid, owner=library.OFFICIAL_OWNER, official=True, **stats):
        kept[library.PREFIX + eid] = json.dumps({"id": eid, "name": f"Rule {eid}", "owner": owner, "official": official, "market": "IN",
                                                 "strategy": {"secret": 1}, "stats": stats, "verdict": {"verdict": "no_edge", "headline": "", "checks": []}})
    add("ahead", ret=30.0, buy_hold=10.0, mdd=-8.0, trades=60)
    add("behind", ret=-5.0, buy_hold=40.0, mdd=-20.0, trades=90)
    add("idle", ret=0.0, buy_hold=40.0, mdd=0.0, trades=0)
    add("theirs", owner="u-9", official=False, ret=300.0, buy_hold=10.0, mdd=-8.0, trades=60)
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda p: [(k, v) for k, v in kept.items() if k.startswith(p)])
    monkeypatch.setattr(library, "_official_cache", [0.0, []])
    app.dependency_overrides[auth.current_profile] = lambda: {"id": "u-1", "email": "u@example.com", "tier": "free", "status": "active"}
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_the_dots_are_stratlabs_own_rules_with_a_few_figures_each(api):
    r = api.get("/library/dots")
    assert r.status_code == 200, r.text
    rows = {x["id"]: x for x in r.json()["rules"]}
    assert set(rows) == {"ahead", "behind"}                       # not a reader's, and not one that never traded
    assert r.json()["tested"] == 3 and sum(r.json()["never"].values()) == 1      # which is still counted, so the home and the library say one number
    assert rows["ahead"]["gap"] == 20.0 and rows["behind"]["gap"] == -45.0
    assert set(rows["ahead"]) == {"id", "name", "market", "ret", "hold", "gap", "mdd", "trades", "label"}
