"""cdeck4a (research pick 3): the Portfolio X-ray's themes, checks of the filings and "what changed" cards across the holdings, worked by
hand. Facts only: no advice word in anything the X-ray or the weekly summary says; the checks only for COMPANY_FLAGS_AUDIENCE (admin); the
weekly summary is built and never sent (no mail module is called)."""
import sys

from app import xray as X
from app.company_engine.gates import advice

VIEW = {"usd_inr": 80.0, "rows": [
    {"symbol": "TCS", "market": "IN", "kind": "stock", "name": "Tata Consultancy", "value": 50000.0, "invested": 40000.0},
    {"symbol": "INFY", "market": "IN", "kind": "stock", "name": "Infosys", "value": 30000.0, "invested": 30000.0},
    {"symbol": "KCP", "market": "IN", "kind": "stock", "name": "KCP", "value": 10000.0, "invested": 12000.0},
    {"symbol": "NIFTYBEES", "market": "IN", "kind": "etf", "name": "Nifty BeES", "value": 99999.0, "invested": 99999.0},
    {"symbol": "MSFT", "market": "US", "kind": "stock", "name": "Microsoft", "value": 125.0, "invested": 100.0}]}

THEMES = {"IN": {"TCS": [("/themes/in/it-services", "IT services", "Large outsourcing")],
                 "INFY": [("/themes/in/it-services", "IT services", "Large outsourcing"), ("/themes/in/ai", "AI", "Services")],
                 "KCP": [("/themes/in/cement", "Cement", "Larger producers")]},
          "US": {}}

SETS = {("IN", "KCP"): {"built_at": "2026-12-10", "checks_run": 9, "flags": [
            {"id": "pledge", "name": "Promoter shares pledged", "stands_out": True, "period": "Sep 2026"},
            {"id": "tax_rate", "name": "Effective tax rate", "stands_out": False, "period": "Mar 2026"}],
            "positives": [{"id": "capacity_commissioned", "name": "Capacity commissioned"}]},
        ("IN", "TCS"): {"built_at": "2026-12-12", "checks_run": 7, "flags": [], "positives": []}}

CARD = {"schema": "company-changes/1", "region": "IN", "symbol": "TCS", "name": "TCS", "kind": "deck", "date": "2026-12-12",
        "since": "2026-11-02",
        "results": {"quarter": "Sep 2026", "prev_quarter": "Jun 2026", "year_ago_quarter": "Sep 2025",
                    "rows": [{"line": "sales", "name": "Sales", "unit": "₹ crore", "now": 65799.0, "prev": 63437.0, "year_ago": 64259.0,
                              "qoq": 3.72, "yoy": 2.4, "change_kind": "pct"},
                             {"line": "opm", "name": "Operating margin", "unit": "%", "now": 26.5, "prev": 25.9, "year_ago": 26.0,
                              "qoq": 0.6, "yoy": 0.5, "change_kind": "pts"}]},
        "promises": [{"what": "Margin band of 26-28%", "result": "met"}],
        "holding": {"quarter": "Sep 2026", "since_quarter": "Jun 2026", "rows": [{"category": "fii", "from": 12.0, "to": 11.4, "pts": -0.6}]},
        "pledge": None, "ratings": [], "business": [],
        "flags": {"new": [{"id": "dilution", "name": "Share count and new shares issued"}], "cleared": []},
        "counts": {"total": 4, "flags_new": 1, "flags_cleared": 0}}


def themes_of(region):
    return THEMES.get(region, {})


def flagset_of(region, sym):
    return SETS.get((region, sym))


def card_of(region, sym, audience=""):
    if sym != "TCS":
        return None
    from app.company_engine.changes import for_audience
    return for_audience(CARD, audience)


def test_exposure_by_theme_is_the_share_of_the_stocks_money():
    got = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "admin")["themes"]
    # stocks held directly: 50,000 + 30,000 + 10,000 + 125 x 80 = 100,000 (the ETF is not a stock)
    assert got["total"] == 100000.0
    by = {t["theme"]: t for t in got["themes"]}
    assert by["IT services"]["pct"] == 80.0 and [h["symbol"] for h in by["IT services"]["holdings"]] == ["TCS", "INFY"]
    assert by["AI"]["pct"] == 30.0 and by["Cement"]["pct"] == 10.0       # INFY counts in both its themes
    assert [t["theme"] for t in got["themes"]] == ["IT services", "AI", "Cement"]
    assert got["none"] == {"label": X.NO_THEME, "pct": 10.0, "value": 10000.0, "count": 1}     # MSFT, in no theme here
    assert by["Cement"]["holdings"][0]["url"] == "/research/IN/KCP" and by["Cement"]["url"] == "/themes/in/cement"
    assert "more than 100%" in got["note"]


def test_us_stocks_without_a_rate_are_left_out():
    view = {**VIEW, "usd_inr": None}
    got = X.flags_and_themes(view, themes_of, flagset_of, card_of)["themes"]
    assert got["total"] == 90000.0 and got["none"] is None


def test_checks_only_for_the_flags_audience():
    assert X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "pro")["flags"] is None
    assert X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "")["flags"] is None
    got = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "admin")["flags"]
    assert got["decks"] == 2 and got["carry"] == 1 and got["count"] == 4
    first = got["holdings"][0]
    assert first["symbol"] == "KCP" and [f["id"] for f in first["stand_out"]] == ["pledge"]     # the quiet check is not listed
    assert first["url"] == "/research/IN/KCP" and first["positives"][0]["id"] == "capacity_commissioned"
    wider = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "pro", env={"COMPANY_FLAGS_AUDIENCE": "pro"})["flags"]
    assert wider is not None and wider["carry"] == 1


def test_what_changed_cards_with_their_checks_for_the_audience_only():
    pro = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "pro")["changes"]["cards"]
    adm = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "admin")["changes"]["cards"]
    assert [c["symbol"] for c in pro] == ["TCS"] and pro[0]["date"] == "2026-12-12"
    assert pro[0]["lines"][0] == "Sales: ₹65,799 cr in Sep 2026 (+3.7% on Jun 2026; +2.4% on Sep 2025)"
    assert pro[0]["lines"][1] == "Operating margin: 26.5% in Sep 2026 (+0.6 pts on Jun 2026; +0.5 pts on Sep 2025)"
    assert "Promise met: Margin band of 26-28%" in pro[0]["lines"]
    assert "FII holding: 12.0% in Jun 2026 to 11.4% in Sep 2026" in pro[0]["lines"]
    assert not any(x.startswith("Checks of the filings") for x in pro[0]["lines"])
    assert any(x.startswith("Checks of the filings: Share count") for x in X.card_lines(card_of("IN", "TCS", "admin"), most=20))
    assert adm[0]["url"] == "/research/IN/TCS"


def test_weekly_summary_is_facts_only_and_never_sent(monkeypatch):
    sent = []
    for mod in ("app.mailer", "app.email_send", "app.newsletter"):
        if mod in sys.modules:
            monkeypatch.setattr(sys.modules[mod], "send", lambda *a, **k: sent.append(a), raising=False)
    part = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "admin")
    w = X.weekly_summary(part, "2026-12-16")
    assert w["subject"] == "Your holdings this week (16 Dec 2026)"
    assert w["lines"][0] == "Where your stocks sit: 80.0% in IT services; 30.0% in AI; 10.0% in Cement; 10.0% in no theme."
    assert "1 of the 2 holdings with a company deck built carry a check of the filings that stands out." in w["lines"]
    assert "KCP: Promoter shares pledged." in w["lines"]
    assert w["lines"][-1].endswith("Not investment advice.")
    assert advice.banned_in(w["text"]) == [] and advice.banned_in(w["text"], advice.VALUATION_WORDS) == []
    for v in (X.THEMES_NOTE, X.FLAGS_NOTE, X.NO_THEME):
        assert advice.banned_in(v) == []
    for word in ("sell", "buy", "exit", "avoid", "target", "recommend", "undervalued", "overvalued"):
        assert word not in w["text"].lower().split()
    assert sent == []
    # a reader outside the audience: no checks in the summary
    w2 = X.weekly_summary(X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "basic"), "2026-12-16")
    assert not any("check of the filings" in x for x in w2["lines"])
    assert X.weekly_summary({}, "2026-12-16")["lines"][0] == "Nothing new to report on your holdings this week."


def test_readers_that_fail_never_break_the_xray():
    def boom(*a, **k):
        raise RuntimeError("store down")
    got = X.flags_and_themes(VIEW, boom, boom, boom, "admin")
    assert got["themes"]["themes"] == [] and got["flags"]["decks"] == 0 and got["changes"]["cards"] == []


def test_the_route_reads_the_stored_sets_and_cards(monkeypatch):
    from app import main, public_themes
    from app.company_engine import changes, flagsets
    monkeypatch.setattr(public_themes, "themes_of", themes_of)
    monkeypatch.setattr(flagsets, "stored", lambda r, s, *a, **k: flagset_of(r, s))
    monkeypatch.setattr(changes, "latest_card", lambda r, s, audience="", store=None: card_of(r, s, audience))
    got = main.xray_flags_themes(VIEW, "admin")
    assert got["flags"]["carry"] == 1 and got["themes"]["themes"][0]["theme"] == "IT services" and got["changes"]["cards"][0]["symbol"] == "TCS"
    assert main.xray_flags_themes(VIEW, "basic")["flags"] is None
    monkeypatch.setattr(public_themes, "themes_of", lambda r: (_ for _ in ()).throw(RuntimeError("down")))
    assert main.xray_flags_themes(VIEW, "basic")["themes"]["themes"] == []


def test_a_newer_results_day_note_takes_the_cards_place():
    note = {"date": "2026-12-14", "state": "ok", "filing": {"date": "2026-12-14", "title": "Results", "url": "https://example.org/r.pdf"},
            "card": {**CARD, "kind": "results_day", "date": "2026-12-14"},
            "lines": ["Sales: ₹66,000 crore in Sep 2026, up 4.0% on Jun 2026"]}

    def note_of(region, sym, audience=""):
        return note if sym == "TCS" else ({"date": "2026-12-01", "state": "waiting", "lines": ["x"]} if sym == "INFY" else None)
    got = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "pro", note_of=note_of)["changes"]["cards"]
    assert [(c["symbol"], c["kind"]) for c in got] == [("TCS", "results_day")]          # INFY's note still waiting: not shown
    assert got[0]["lines"] == note["lines"] and got[0]["filing"]["url"].endswith("r.pdf")
    older = {**note, "date": "2026-12-01"}
    got = X.flags_and_themes(VIEW, themes_of, flagset_of, card_of, "pro", note_of=lambda r, s, a="": older if s == "TCS" else None)
    assert got["changes"]["cards"][0]["kind"] == "deck"                                  # the card is newer than the note
