"""social104 (owner, 2 Dec: "its posting on my personal ac from which i made the page not on the stratlab page … dont post from my ac", and
of the live post "Aerospace and defense in the US: 84 listed companies in 10 layers (map made 15 Nov 2026) …": "what is this shit"):
LinkedIn posts go out only as the StratLab Company Page (the Community Management API on its own app), never as a person, by any path; each
post reads like an analyst wrote it (a hook, short lines with real numbers, the page's link, hashtags, "Facts, not investment advice."),
every number traced to one snapshot of stored data, with a 1200 × 627 image card. No real LinkedIn call is ever made: HTTP is a fake."""
import io
import json
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from PIL import Image

from app import db, social, social_card, social_insights as si, social_post
from app.connect import vault
from tests.test_social103 import ADMIN, DEFENCE, PAGE_ID, UPLOAD, at, connect, keep, w  # noqa: F401  (w: the fixture)

LINK = "https://stratlab.studio/themes/us/aerospace-and-defense?from=linkedin"


def co(sym, name, cap, rev=True):
    return {"symbol": sym, "name": name, "cap": si.usd_text(cap) if cap else None, "cap_v": cap, "revenue": "$1.0B" if rev else None}


def aero(members=14, all_=15):
    cos = [co("GE", "GE Aerospace", 348200.0), co("RTX", "RTX Corp", 270200.0), co("LMT", "Lockheed Martin Corp", 138400.0),
           co("BA", "Boeing Co", 137500.0), co("GD", "General Dynamics Corp", 99500.0), co("NOC", "Northrop Grumman Corp", 80100.0),
           co("TDG", "TransDigm Group Inc", 75000.0), co("HWM", "Howmet Aerospace Inc", 70000.0), co("LHX", "L3Harris Technologies Inc", 50000.0),
           co("HII", "Huntington Ingalls Industries Inc", 12000.0), co("ATI", "ATI Inc", 26400.0), co("CRS", "Carpenter Technology Corp", 14300.0),
           co("PKE", "Park Aerospace Corp", 544.0), co("SIF", "Sifco Industries Inc", 98.0)][:members]
    return {"region": "US", "label": "Aerospace and defense", "slug": "aerospace-and-defense", "name": "aerospace and defence",
            "members": members, "all": all_, "prices": "2026-12-01", "day": "2026-11-15", "tally_at": "2026-11-27",
            "evidence": {"description_verified": 11}, "layers": [{"name": "Primes", "companies": cos[:7]}, {"name": "Parts", "companies": cos[7:]}]}


def extra():
    syms = ["GE", "RTX", "LMT", "BA", "GD", "NOC", "TDG", "HWM", "LHX", "HII", "ATI", "CRS", "PKE", "SIF"]
    m1 = dict(zip(syms, [4.2, -3.1, 8.8, 12.4, 1.0, -6.5, 2.2, 15.7, -0.4, 3.3, -9.9, 6.0, 1.1, -2.0]))
    ytd = dict(zip(syms, [55.0, 31.0, -4.0, 20.0, 12.0, 15.0, 9.0, 80.1, 18.0, 7.0, 40.0, 61.0, 3.0, -10.0]))
    fin = {s: (m, g) for s, m, g in zip(syms, [12, 9, 8, -3, 10, 9, 20, 15, 7, 5, 11, 9, 6, -8], [8, 6, 3, -2, 5, 4, 12, 9, 2, 3, 7, 10, -1, -4])}
    other = {"region": "IN", "label": "Aerospace and defence (India)", "slug": "aerospace-and-defence", "members": 12, "prices": "2026-12-02",
             "layers": [{"name": "Makers", "companies": [{"symbol": f"I{i}", "name": n, "cap": si.inr_text(c), "cap_v": c} for i, (n, c) in enumerate(
                 [("Hindustan Aeronautics Ltd", 310000.0), ("Bharat Electronics Ltd", 290000.0), ("Mazagon Dock Shipbuilders Ltd", 110000.0)] +
                 [(f"Small Co {i} Ltd", 1000.0 * i) for i in range(1, 10)])]}]}
    return {"heat": {"day": "2026-12-01", "m1": m1, "ytd": ytd}, "fin": fin, "other": other,
            "multi": {"GE": 4, "HWM": 3, "RTX": 2, "LMT": 2, "BA": 1}, "themes_total": 25, "fx": 84.62}


def snap(**kw):
    return si.snapshot(aero(**kw), extra())


# ---------- Part A: only ever as the Company Page ----------
def test_the_guard_refuses_any_linkedin_post_or_upload_not_made_as_an_organization(w):
    net = w["net"]
    for method, url, body in (("POST", social.LI_POSTS, {"author": "urn:li:person:abc123", "commentary": "x"}),
                              ("POST", social.LI_POSTS, {"author": "", "commentary": "x"}),
                              ("POST", social.LI_POSTS, {"commentary": "x"}),
                              ("POST", social.LI_POSTS, {"author": "urn:li:organization:12x"}),
                              ("POST", social.LI_IMAGES, {"initializeUploadRequest": {"owner": "urn:li:person:abc123"}}),
                              ("POST", "https://api.linkedin.com/v2/ugcPosts", {"author": "urn:li:person:abc123"}),
                              ("POST", "https://api.linkedin.com/rest/posts?x=1", {"author": "urn:li:member:9"}),
                              ("PUT", "https://api.linkedin.com/rest/anything", {"owner": "urn:li:person:abc123"})):
        with pytest.raises(social.SocialError, match="Refused"):
            social._call(method, url, "LinkedIn", json=body)
    assert net.calls == []                                                   # nothing left the machine
    social._guard("POST", social.LI_POSTS, {"json": {"author": f"urn:li:organization:{PAGE_ID}"}})       # the page: allowed


def test_no_code_path_posts_with_a_person_urn(w, time_machine):
    """The old personal sign-in (social103) stays stored and its old switch on: the daily job, Post now and the switch all refuse it, and the
    source has no person author anywhere."""
    c, net = w["client"], w["net"]
    keep("IN", "defence", DEFENCE)
    db.set_setting(social.LEGACY_KEY, json.dumps({"access": vault.seal("acc-OLD"), "expires_at": 9e12, "account": {"id": "abc123", "name": "The Owner"},
                                                  "connected_at": "2026-11-29T05:00:00+00:00"}))
    db.set_setting(social.CONF_KEY, json.dumps({"linkedin": {"enabled": True}}))                     # social103's switch, on
    assert social.conf()["linkedin"]["enabled"] is False and not social.connected("linkedin") and social.auth("linkedin") == {}
    for hm in ("09:41", "10:30"):                                                                   # a Monday: LinkedIn's day
        time_machine.move_to(at("2026-11-30", hm))
        assert social.job.tick(at("2026-11-30", hm)) == {}
    r = c.post("/admin/social/linkedin/post-now", headers=ADMIN)
    assert r.status_code == 400 and "Company Page isn't connected" in r.json()["detail"]["message"]
    r = c.put("/admin/social/linkedin", headers=ADMIN, json={"enabled": True})
    assert r.status_code == 400 and "never posts as your own profile" in r.json()["detail"]["message"]
    with pytest.raises(social.SocialError):
        social.send_linkedin("Facts, not investment advice.")
    assert net.calls == []
    # a page sign-in whose stored page isn't an organization id (tampered, or the old member id) never posts either
    db.set_setting(social.auth_key("linkedin"), json.dumps({"access": vault.seal("acc-LI-1"), "expires_at": 9e12,
                                                            "account": {"id": "abc123", "org": "abc123", "orgs": [{"id": "abc123"}]}}))
    assert social.page_of(social.auth("linkedin")) is None and not social.connected("linkedin")
    with pytest.raises(social.SocialError, match="No Company Page"):
        social.send_linkedin("Facts, not investment advice.")
    assert net.calls == []
    src = Path(social.__file__).read_text()
    assert "urn:li:person:{" not in src and "urn:li:person:" not in src.replace('"urn:li:person" in said', "")
    assert 'f"urn:li:organization:{page[\'id\']}"' in src


def test_every_linkedin_call_of_a_whole_day_is_made_as_the_page(w, time_machine):
    c, net = w["client"], w["net"]
    keep("IN", "defence", DEFENCE)
    connect(c, "linkedin")
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"enabled": True}).status_code == 200
    time_machine.move_to(at("2026-11-30", "09:41"))
    assert social.job.tick(at("2026-11-30", "09:41")) == {"linkedin": "posted"}
    sent = [(m, u, kw) for m, u, kw in net.calls if m in ("POST", "PUT") and "linkedin.com" in u and u != social.LI_TOKEN]
    assert [u for _, u, _ in sent] == [social.LI_IMAGES, UPLOAD, social.LI_POSTS]
    assert sent[0][2]["json"] == {"initializeUploadRequest": {"owner": f"urn:li:organization:{PAGE_ID}"}}
    assert sent[1][2]["content"][:8] == b"\x89PNG\r\n\x1a\n" and sent[1][2]["headers"]["Content-Type"] == "image/png"
    post = sent[2][2]["json"]
    assert post["author"] == f"urn:li:organization:{PAGE_ID}" and post["content"]["media"]["id"] == "urn:li:image:C4E10AQ"
    assert post["content"]["media"]["altText"]
    assert "urn:li:person" not in json.dumps([kw.get("json") for _, _, kw in net.calls])


def test_the_old_personal_sign_in_is_shown_as_not_used_and_can_be_disconnected(w):
    c = w["client"]
    db.set_setting(social.LEGACY_KEY, json.dumps({"access": vault.seal("acc-OLD"), "account": {"id": "abc123", "name": "The Owner"},
                                                  "connected_at": "2026-11-29T05:00:00+00:00"}))
    li = next(n for n in c.get("/admin/social", headers=ADMIN).json()["networks"] if n["key"] == "linkedin")
    assert li["legacy"] == {"name": "The Owner", "connected_at": "2026-11-29T05:00:00+00:00"} and not li["connected"] and li["page"] is None
    assert "acc-OLD" not in json.dumps(li)
    li = next(n for n in c.post("/admin/social/linkedin/legacy/disconnect", headers=ADMIN).json()["networks"] if n["key"] == "linkedin")
    assert li["legacy"] is None and db.get_setting(social.LEGACY_KEY) is None
    assert c.post("/admin/social/linkedin/legacy/disconnect", headers=world_pro()).status_code == 403
    # the personal sign-in's callback is gone; the page's own is the only LinkedIn door
    assert c.get("/admin/social/linkedin/callback", params={"code": "c", "state": "s"}, follow_redirects=False).status_code == 404


def world_pro():
    from tests import world
    return world.headers("pro-token")


def test_several_pages_the_owner_picks_the_stratlab_page_before_the_switch_turns_on(w):
    c, net = w["client"], w["net"]
    acl = {"elements": [{"organization": "urn:li:organization:111", "role": "ADMINISTRATOR"}, {"organizationTarget": "urn:li:organization:222",
                                                                                              "role": "ADMINISTRATOR"},
                        {"organization": "urn:li:person:abc123", "role": "ADMINISTRATOR"}]}
    net.answer("GET", f"{social.LI_ACLS}?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED", httpx.Response(200, json=acl))
    net.answer("GET", social.LI_ORGS + "111", httpx.Response(200, json={"localizedName": "Owner's Old Shop"}))
    net.answer("GET", social.LI_ORGS + "222", httpx.Response(200, json={"localizedName": "StratLab", "vanityName": "stratlab"}))
    url = c.post("/admin/social/linkedin/connect", headers=ADMIN).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    r = c.get("/admin/social/linkedin-page/callback", params={"code": "the-code", "state": state}, follow_redirects=False)
    assert r.headers["location"].endswith("social=linkedin&result=pick_page")
    li = next(n for n in c.get("/admin/social", headers=ADMIN).json()["networks"] if n["key"] == "linkedin")
    assert li["signed_in"] and not li["connected"] and li["page"] is None
    assert li["pages"] == [{"id": "111", "name": "Owner's Old Shop"}, {"id": "222", "name": "StratLab"}]          # a person is never a page
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"enabled": True}).status_code == 400
    assert c.put("/admin/social/linkedin/page", headers=ADMIN, json={"org": "333"}).status_code == 400
    li = next(n for n in c.put("/admin/social/linkedin/page", headers=ADMIN, json={"org": "222"}).json()["networks"] if n["key"] == "linkedin")
    assert li["connected"] and li["page"] == {"id": "222", "name": "StratLab"} and li["account"] == "StratLab"
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"enabled": True}).json()["networks"][-1]["enabled"] is True


def test_a_member_who_administers_no_page_is_told_so_and_nothing_is_kept(w):
    c, net = w["client"], w["net"]
    net.answer("GET", f"{social.LI_ACLS}?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED", httpx.Response(200, json={"elements": []}))
    url = c.post("/admin/social/linkedin/connect", headers=ADMIN).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    r = c.get("/admin/social/linkedin-page/callback", params={"code": "the-code", "state": state}, follow_redirects=False)
    assert r.headers["location"].endswith("result=no_page")
    li = next(n for n in c.get("/admin/social", headers=ADMIN).json()["networks"] if n["key"] == "linkedin")
    assert not li["signed_in"] and "isn't an administrator of any Company Page" in li["problem"] and db.get_setting("social:auth:linkedin-page") is None


def test_an_upload_address_off_linkedin_is_refused_and_the_token_never_goes_there(w, time_machine):
    c, net = w["client"], w["net"]
    keep("IN", "defence", DEFENCE)
    connect(c, "linkedin")
    evil = httpx.Response(200, json={"value": {"uploadUrl": "https://evil.example/up", "image": "urn:li:image:1"}})
    net.answer("POST", social.LI_IMAGES, evil, evil)                                   # Post now tries once more at once
    r = c.post("/admin/social/linkedin/post-now", headers=ADMIN)
    assert r.json()["post"]["status"] == "failed" and "image upload" in r.json()["post"]["error"]
    assert not [u for _, u, _ in net.calls if "evil.example" in u] and not net.posts(social.LI_POSTS)


def test_a_page_sign_in_with_a_refresh_token_is_renewed_and_keeps_its_page(w, time_machine):
    time_machine.move_to(at("2026-11-28", "11:00"))
    c, net = w["client"], w["net"]
    net.answer("POST", social.LI_TOKEN, httpx.Response(200, json={"access_token": "acc-LI-1", "expires_in": 5184000, "refresh_token": "ref-LI-1",
                                                                  "refresh_token_expires_in": 31536000}))
    connect(c, "linkedin")
    net.answer("POST", social.LI_TOKEN, httpx.Response(200, json={"access_token": "acc-LI-2", "expires_in": 5184000}))
    time_machine.shift(timedelta(days=60))
    assert social.access_token("linkedin")[0] == "acc-LI-2"
    assert [x for x in net.calls if x[1] == social.LI_TOKEN][-1][2]["data"]["grant_type"] == "refresh_token"
    assert social.page_of(social.auth("linkedin")) == {"id": PAGE_ID, "name": "StratLab"}


def test_linkedin_posts_monday_wednesday_and_friday_by_default_and_the_days_can_change(w, time_machine):
    c = w["client"]
    keep("IN", "defence", DEFENCE)
    keep("IN", "railways", __import__("tests.test_social103", fromlist=["RAIL"]).RAIL)
    connect(c, "linkedin")
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"enabled": True}).status_code == 200
    assert social.conf()["linkedin"]["days"] == (0, 2, 4)
    time_machine.move_to(at("2026-12-01", "09:41"))                                                 # a Tuesday
    assert social.job.tick(at("2026-12-01", "09:41")) == {}
    time_machine.move_to(at("2026-12-02", "09:41"))                                                 # a Wednesday
    assert social.job.tick(at("2026-12-02", "09:41")) == {"linkedin": "posted"}
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"days": []}).status_code == 400
    assert c.put("/admin/social/linkedin", headers=ADMIN, json={"days": [7]}).status_code == 400
    li = next(n for n in c.put("/admin/social/linkedin", headers=ADMIN, json={"days": [1, 3]}).json()["networks"] if n["key"] == "linkedin")
    assert li["days"] == [1, 3] and li["schedule"] == "9:40 AM India time, Tuesday and Thursday" and li["enabled"] is True
    assert social.days_text((0, 1, 2, 3, 4, 5)) == "Monday to Saturday" and social.days_text(range(7)) == "every day"
    assert social.next_run(at("2026-12-02", "10:00"), (1, 3)).date() == date(2026, 12, 3)


def test_hashtags_go_to_linkedin_as_its_hashtag_template_and_reserved_characters_are_escaped():
    out = social.li_commentary("GE (big) → 46%\n\n#Aerospace #USStocks\nFacts, not investment advice.")
    assert "{hashtag|\\#|Aerospace} {hashtag|\\#|USStocks}" in out and "\\(big\\)" in out


# ---------- the image ----------
def test_the_card_is_a_1200_by_627_png_in_the_house_palette():
    s = snap()
    for kind in ("concentration", "movers", "profit", "spread", "versus", "multi", "top"):
        ins = si.INSIGHTS[kind](s)
        assert ins, kind
        png = social_card.render(ins["card"], "US", s["label"])
        img = Image.open(io.BytesIO(png))
        assert img.size == (1200, 627) and img.format == "PNG" and len(png) < 400_000
        assert img.getpixel((5, 5)) == (0xF5, 0xF1, 0xE8)                                         # cream paper


# ---------- Part B: posts people read ----------
def test_each_insight_type_reads_like_a_post_with_a_hook_short_lines_link_hashtags_and_not_advice():
    s = snap()
    seen = set()
    for kind in si.TYPES:
        got = si.build(s, LINK, avoid=[t for t in si.TYPES if t != kind], lint=social_post.lint)
        assert got and got["insight"] == kind, kind
        seen.add(got["insight"])
        text = got["text"]
        blocks = text.split("\n\n")
        assert len(text) <= si.LIMIT and text.endswith("\nFacts, not investment advice.")
        assert not blocks[0].startswith("→") and re.search(r"\d", blocks[0]), kind                  # a hook with a real number
        facts = [x for x in blocks[1].split("\n") if x.startswith("→ ")]
        assert 2 <= len(facts) <= 4 and all(re.search(r"\d", x) for x in facts), kind
        assert blocks[2] == f"All 14 companies, with market value and revenue, free:\n{LINK}"
        tags = blocks[3].split("\n")[0].split()
        assert 3 <= len(tags) <= 5 and all(t.startswith("#") for t in tags)
        for jargon in ("layer", "map made", "membership check", "Membership", "description-verified"):
            assert jargon not in text, (kind, jargon)
        assert social_post.lint(text) == [] and si.trace(text, s) == []
    assert seen == set(si.TYPES)


def test_one_count_everywhere_the_theme_count_never_shows_its_other_total():
    # the live post said "84 listed companies" and then "61 of the 85 companies": a post says the page's one count only
    s = si.snapshot(aero(members=14, all_=15), extra())
    for kind in si.TYPES:
        got = si.build(s, LINK, avoid=[t for t in si.TYPES if t != kind], lint=social_post.lint)
        assert "15" not in re.sub(r"\d+\.\d+|\d{2,},\d{3}", "", got["text"]), kind
        assert "14 listed" in got["text"] or "All 14 companies" in got["text"]


def test_shares_are_worked_out_from_the_same_snapshot():
    s = snap()
    got = si.i_concentration(s)
    caps = [c["cap"] for c in si.valued(s)]
    share = round(100 * sum(caps[:3]) / sum(caps))
    assert got["hook"].endswith(f"make up {share}% of their combined market value.")
    assert "GE Aerospace ($348.2B), RTX ($270.2B) and Lockheed Martin ($138.4B)" in got["lines"][0]


def test_a_subset_is_said_as_one():
    v = aero()
    for x in v["layers"][1]["companies"][-3:]:
        x["cap_v"], x["cap"] = None, None
    s = si.snapshot(v, extra())
    got = si.i_concentration(s)
    assert any("11 of the 14 have a market value" in x for x in got["lines"])
    assert got["card"]["note"] == "11 of the 14 companies have a market value in the data."


def test_a_number_that_does_not_trace_to_the_snapshot_refuses_the_post(monkeypatch):
    s = snap()
    good = si.build(s, LINK, lint=social_post.lint)["text"]
    for bad in ("The 3 largest hold 99% of it.", "Up 12.5% since 3 Mar 2026.", "Worth $9.9T.", "Revenue of ₹4,321 crore."):
        assert si.trace(good.replace("\n\n#", f"\n\n{bad}\n\n#", 1), s), bad
    # an insight that says a figure from nowhere is passed over for the next type
    real = si.INSIGHTS["concentration"]
    monkeypatch.setitem(si.INSIGHTS, "concentration", lambda sn: {**real(sn), "hook": "Just 3 companies make up 97% of it."})
    got = si.build(s, LINK, avoid=["multi"], lint=social_post.lint)
    assert got["insight"] != "concentration" and "97%" not in got["text"]


def test_a_banned_word_refuses_the_insight_and_a_theme_with_no_figures_gives_none():
    s = snap()
    s["cos"][0]["name"] = "Target Corp"
    got = si.build(s, LINK, avoid=["multi"], lint=social_post.lint)
    assert got and "Target" not in got["text"]
    empty = si.snapshot({"region": "US", "label": "Tiny", "slug": "tiny", "members": 2, "layers": [{"name": "A", "companies": [co("A", "A Inc", None)]}]})
    assert si.build(empty, LINK, lint=social_post.lint) is None


def test_types_skip_without_their_data_and_rotate_so_consecutive_posts_differ():
    bare = si.snapshot(aero(), {})
    assert [t for t in si.TYPES if si.INSIGHTS[t](bare)] == ["concentration", "spread"]
    assert si.order_for(["movers"]) == ["profit", "spread", "versus", "multi", "concentration", "movers"]
    assert set(si.order_for(["movers", "profit"])[-2:]) == {"movers", "profit"} and si.order_for(["movers", "profit"])[0] == "spread"
    rows = [{"net": "linkedin", "insight": "spread", "status": "posted", "at": "2026-11-30T04:10:00+00:00"},
            {"net": "linkedin", "insight": "concentration", "status": "posted", "at": "2026-11-28T04:10:00+00:00"},
            {"net": "linkedin", "insight": "movers", "status": "failed", "at": "2026-12-01T04:10:00+00:00"}]
    assert social_post.recent_insights(rows, "linkedin") == ["spread", "concentration"]
    s = snap()
    kinds = []
    for _ in range(6):
        kinds.append(si.build(s, LINK, avoid=kinds[::-1][:2], lint=social_post.lint)["insight"])
    assert all(a != b for a, b in zip(kinds, kinds[1:])) and len(set(kinds)) == 6


def test_india_against_the_us_says_rupees_with_their_dollar_figure_at_the_stored_rate():
    s = snap()
    got = si.i_versus(s)
    assert got["hook"] == "The US has 14 listed aerospace and defense companies. India has 12. Here is how the biggest compare."
    assert "Hindustan Aeronautics (₹3.10 lakh crore (about $36.6B))" in got["lines"][0]
    assert got["card"]["note"] == "Rupees at ₹84.62 to the dollar."
    no_fx = si.snapshot(aero(), {**extra(), "fx": None})
    assert si.i_versus(no_fx) is None


def test_movers_say_their_dates_and_the_profit_count_its_year():
    s = snap()
    mv = si.i_movers(s)
    assert mv["hook"] == "Howmet Aerospace rose 15.7% in the month to 1 Dec 2026, the biggest gain of the 14 listed US aerospace and defense companies."
    assert "Biggest fall: ATI, −9.9%." in mv["lines"] and mv["card"]["signed"]
    pr = si.i_profit(s)
    assert pr["hook"].endswith("12 of 14 made a profit in their latest full year.")
    assert "11 of the 14 grew revenue over the last 3 years." in pr["lines"]


def test_the_admin_preview_shows_the_next_posts_words_and_image(w):
    c = w["client"]
    keep("IN", "defence", DEFENCE)
    li = next(n for n in c.get("/admin/social", headers=ADMIN).json()["networks"] if n["key"] == "linkedin")
    assert li["next"]["parts"][0].endswith("Facts, not investment advice.") and li["next"]["insight"]
    png = __import__("base64").b64decode(li["next"]["image"].split(",", 1)[1])
    assert Image.open(io.BytesIO(png)).size == (1200, 627)
