"""feat111 — family portfolios: members on an account, their data kept apart per person, plan limits, consent, masked PAN, whole-family
read-only sums, deletion with a typed name, the data export, the admin member count, and that no account ever reads another's members."""
import pytest
from cryptography.fernet import Fernet

from app import db, family, holdings, money_mf, money_networth, plans, user_data
from app.config import settings
from tests import world

PRO, BASIC, FREE, ADMIN = (world.headers(t) for t in ("pro-token", "basic-token", "free-token", "admin-token"))
PRO_ID, BASIC_ID = "u-pro", "u-basic"
PAN = "ABCDE1234F"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    monkeypatch.setattr(settings, "CONNECT_SECRET_KEY", Fernet.generate_key().decode())
    yield built
    built["close"]()


def add(c, h, name="Asha", relation="Spouse", pan=PAN, consent=True):
    return c.post("/family/members", json={"name": name, "relation": relation, "pan": pan, "consent": consent}, headers=h)


def mh(h, mid):
    return {**h, "X-Member": mid}


def test_plan_limits_are_free_0_basic_1_pro_4():
    assert [plans.PLANS[p]["family_members"] for p in ("free", "basic", "pro")] == [0, 1, 4]
    assert all(plans.plan_info(p)["family_members"] == plans.PLANS[p]["family_members"] for p in ("free", "basic", "pro"))


def test_free_cannot_add_and_basic_gets_one(w):
    c = w["client"]
    r = add(c, FREE)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "family_limit"
    assert add(c, BASIC).status_code == 200
    r = add(c, BASIC, name="Ravi")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "family_limit"


def test_pro_gets_four(w):
    c = w["client"]
    for n in ("A", "B", "C", "D"):
        assert add(c, PRO, name=n).status_code == 200
    assert add(c, PRO, name="E").status_code == 402
    assert len(c.get("/family", headers=PRO).json()["members"]) == 4


def test_consent_is_required_and_stored_with_its_date(w):
    c = w["client"]
    r = add(c, PRO, consent=False)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "consent_needed"
    m = add(c, PRO).json()["member"]
    assert m["consent"]["given"] is True and m["consent"]["date"] and m["consent"]["text"] == family.CONSENT_TEXT


def test_pan_is_masked_everywhere_and_sealed_at_rest(w):
    c = w["client"]
    m = add(c, PRO).json()["member"]
    assert m["pan"] == "XXXXXX234F"
    assert PAN not in c.get("/family", headers=PRO).text
    stored = db.get_setting(family.KEY + PRO_ID)
    assert PAN not in stored                                     # sealed, not plain
    assert add(c, PRO, name="Bad", pan="12345").status_code == 400
    assert add(c, PRO, name="NoPan", pan=None).json()["member"]["pan"] is None


def test_a_member_has_their_own_holdings_and_me_is_untouched(w):
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    holdings.save(PRO_ID, [{"symbol": "INFY", "qty": 5, "avg": 1500.0}], "Manual")
    holdings.save(family.scoped(PRO_ID, mid), [{"symbol": "TCS", "qty": 7, "avg": 3000.0}], "Manual")
    me = {r["symbol"] for r in c.get("/holdings", headers=PRO).json()["rows"]}
    her = {r["symbol"] for r in c.get("/holdings", headers=mh(PRO, mid)).json()["rows"]}
    assert me == {"INFY"} and her == {"TCS"}
    assert {r["symbol"] for r in c.get("/holdings", headers=mh(PRO, "me")).json()["rows"]} == {"INFY"}


def test_whole_family_adds_up_and_is_read_only(w):
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    holdings.save(PRO_ID, [{"symbol": "INFY", "qty": 5, "avg": 1000.0}], "Manual")
    holdings.save(family.scoped(PRO_ID, mid), [{"symbol": "INFY", "qty": 5, "avg": 2000.0}, {"symbol": "TCS", "qty": 1, "avg": 3000.0}], "Manual")
    got = {r["symbol"]: r for r in c.get("/holdings", headers=mh(PRO, "family")).json()["rows"]}
    assert got["INFY"]["qty"] == 10 and got["INFY"]["avg"] == pytest.approx(1500.0) and "TCS" in got
    r = c.put("/holdings", json={"items": [{"symbol": "INFY", "qty": 1}], "source": "Manual"}, headers=mh(PRO, "family"))
    assert r.status_code == 400 and r.json()["detail"]["code"] == "one_person"
    assert db.get_setting(f"holdings:{PRO_ID}~all") is None
    c.get("/money/net-worth", headers=mh(PRO, "family"))
    assert db.get_setting(f"networth:{PRO_ID}~all") is None


def test_tax_is_never_added_up(w):
    c = w["client"]
    add(c, PRO)
    for path in ("/tax", "/money/itr", "/money/calendar", "/money/dividends"):
        r = c.get(path, headers=mh(PRO, "family"))
        assert r.status_code == 400 and r.json()["detail"]["code"] == "one_person", path


def test_every_member_aware_route_takes_the_member_header():
    """A route under a member-aware page that still read only the sign-in would silently act on the owner's data while the page showed a member."""
    from app import main
    ok = {"family_profile", "person_profile", "owner_profile"}
    prefixes = ("/holdings", "/tax", "/money/mutual-funds", "/money/net-worth", "/money/calendar", "/money/itr", "/money/dividends",
                "/money/advance-tax", "/money/ltcg", "/money/us-tax", "/connect/inbox", "/connect/statement")
    left = []
    for r in main.app.routes:
        path = getattr(r, "path", "")
        if not path.startswith(prefixes) or not getattr(r, "dependant", None):
            continue
        calls = {getattr(d.call, "__name__", "") for d in r.dependant.dependencies}
        if not calls & ok and not path.endswith(".ics"):
            left.append((sorted(r.methods or []), path))
    assert not left, left


def test_account_a_can_never_read_account_bs_members(w):
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    holdings.save(family.scoped(PRO_ID, mid), [{"symbol": "TCS", "qty": 7}], "Manual")
    # Basic names Pro's member id: not found, never the data
    r = c.get("/holdings", headers=mh(BASIC, mid))
    assert r.status_code == 404 and r.json()["detail"]["code"] == "member_not_found"
    assert c.get("/family", headers=BASIC).json()["members"] == []
    # nor can a scoped id be smuggled in through the header
    assert c.get("/holdings", headers=mh(BASIC, family.scoped(PRO_ID, mid))).status_code == 404
    assert c.post(f"/family/members/{mid}/delete", json={"name": "Asha"}, headers=BASIC).status_code == 404
    assert holdings.load(family.scoped(PRO_ID, mid))["items"]            # still there


def test_members_past_the_plan_limit_are_locked_not_lost(w, monkeypatch):
    c = w["client"]
    ids = [add(c, PRO, name=n).json()["member"]["id"] for n in ("A", "B")]
    monkeypatch.setitem(plans.PLANS["pro"], "family_members", 1)
    assert c.get("/holdings", headers=mh(PRO, ids[0])).status_code == 200
    r = c.get("/holdings", headers=mh(PRO, ids[1]))
    assert r.status_code == 402 and r.json()["detail"]["code"] == "family_locked"
    assert [m["locked"] for m in c.get("/family", headers=PRO).json()["members"]] == [False, True]


def test_deleting_a_member_needs_the_typed_name_and_removes_their_data(w):
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    sid = family.scoped(PRO_ID, mid)
    holdings.save(sid, [{"symbol": "TCS", "qty": 7}], "Manual")
    money_networth.update(sid, lambda items: [{"id": "x1", "kind": "cash", "name": "Savings", "value": 1000}])
    money_mf.save(sid, {**money_mf.empty(), "schemes": []})
    holdings.save(PRO_ID, [{"symbol": "INFY", "qty": 5}], "Manual")
    r = c.post(f"/family/members/{mid}/delete", json={"name": "Someone"}, headers=PRO)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "confirm_mismatch"
    assert holdings.load(sid)["items"]
    r = c.post(f"/family/members/{mid}/delete", json={"name": " asha "}, headers=PRO)
    assert r.status_code == 200 and r.json()["members"] == []
    assert holdings.load(sid)["items"] == [] and money_networth.load(sid)["items"] == []
    assert db.get_setting(money_mf._key(sid)) is None
    assert holdings.load(PRO_ID)["items"]                                       # the owner's data is untouched


def test_delete_my_data_and_the_export_include_members(w):
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    sid = family.scoped(PRO_ID, mid)
    holdings.save(sid, [{"symbol": "TCS", "qty": 7}], "Manual")
    out = user_data.export({"id": PRO_ID, "email": "x@example.test"})
    assert out["family"]["members"][0]["name"] == "Asha"
    assert out["family"]["members"][0]["data"]["holdings"]["items"][0]["symbol"] == "TCS"
    assert PAN not in str(out) and out["family"]["members"][0]["pan"] == "XXXXXX234F"
    got = user_data.erase(PRO_ID)
    assert got["failed"] == []
    assert holdings.load(sid)["items"] == [] and db.get_setting(family.KEY + PRO_ID) is None


def test_the_statement_inbox_is_per_member(w, monkeypatch):
    from app.connect import inbound
    monkeypatch.setattr(settings, "INBOUND_DOMAIN", "in.example.test")
    monkeypatch.setattr(settings, "INBOUND_WEBHOOK_SECRET", "hook-secret-0123456789")
    c = w["client"]
    mid = add(c, PRO).json()["member"]["id"]
    mine = c.post("/connect/inbox", headers=PRO).json()["inbox"]["address"]
    hers = c.post("/connect/inbox", headers=mh(PRO, mid)).json()["inbox"]["address"]
    assert mine and hers and mine != hers
    assert inbound.user_for([hers]) == family.scoped(PRO_ID, mid) and inbound.user_for([mine]) == PRO_ID
    c.post(f"/family/members/{mid}/delete", json={"name": "Asha"}, headers=PRO)
    assert inbound.user_for([hers]) is None                                      # her address stops working with her data


def test_admin_users_show_a_member_count_and_nothing_else(w):
    import json
    c = w["client"]
    uid = next(u["id"] for u in c.get("/admin/users", headers=ADMIN).json())          # any listed account: the list is of the fake world's users
    secret = {"id": "m0123456789", "name": "Private Name", "relation": "Spouse", "pan_last4": "234F", "pan": "sealed-pan-xyz"}
    db.set_setting(family.KEY + uid, json.dumps({"members": [secret, {**secret, "id": "m9999999999"}]}))
    r = c.get("/admin/users", headers=ADMIN)
    assert r.status_code == 200
    row = next(u for u in r.json() if u["id"] == uid)
    assert row["family_members"] == 2
    assert "Private Name" not in r.text and "234F" not in r.text and "sealed-pan-xyz" not in r.text and "Spouse" not in r.text
