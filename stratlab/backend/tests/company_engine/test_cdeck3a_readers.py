"""cdeck3a (company plan 11, phase 3, builder A): the filings readers, each on its fixture files, with its version and its states (ok,
not_read, not_filed), bounded, reading only through the app's own exchange client and store:

- the promoter pledge in the shareholding filings (shareholders.pledge_of; 8 quarters kept for opened companies);
- credit rating actions from the rating filings (figures/ratings.py);
- officers' exits with the reason filed (figures/business.py);
- the results filings in XBRL: lines, exceptional items, segments, the auditor's opinion (figures/results_xbrl.py);
- related-party transactions by half-year (figures/rpt.py);
- the standalone summary in the long piece and consolidated against standalone profit (figures/keep.py, figures/long.py);
- the idle turn that reads them (figures/filings_upkeep.py), and the model that carries them."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from app import main  # noqa: F401,I001  (first: the app wires the modules)
from app import shareholders as S
from app.company_engine import contracts as K
from app.company_engine.figures import business as B
from app.company_engine.figures import filings_upkeep as FU
from app.company_engine.figures import keep
from app.company_engine.figures import long as L
from app.company_engine.figures import ownership as O
from app.company_engine.figures import ratings as RT
from app.company_engine.figures import results_xbrl as RX
from app.company_engine.figures import rpt
from app.company_engine.model import build as MB
from tests import fake_ratings, fake_results_xbrl as FX, fake_rpt, fake_shp
from tests import world as W
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck3a_fixtures as F3

NOW = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)


# ---------- the promoter pledge ----------
def test_the_pledge_is_read_from_the_promoter_groups_total_line_in_each_taxonomy_version():
    old = S.parse_xbrl(fake_shp.with_pledge(shares=30_000_000, combined=24_600_000))
    assert old["pledge"] == {"shares": 30_000_000.0, "pledged": None, "encumbered": 24_600_000.0} and old["promoter_pct"] == 44.71
    new = S.parse_xbrl(fake_shp.with_pledge(shares=30_000_000, pledged=1_000_000, encumbered=3_000_000))
    assert new["pledge"] == {"shares": 30_000_000.0, "pledged": 1_000_000.0, "encumbered": 3_000_000.0}
    assert S.parse_xbrl(fake_shp.with_pledge(combined=0))["pledge"]["encumbered"] == 0.0           # zero, stated
    assert S.parse_xbrl(fake_shp.with_pledge())["pledge"] is None                                 # no pledge element: not read, never 0
    assert S.parse_xbrl((fake_shp.DIR / "XPROINDIA_2026-06-30.xml").read_bytes())["pledge"] is None
    assert S.PARSER == 3 and S.PLEDGE_PARSER == 1


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(S, "PAUSE", 0)
    yield world
    world["close"]()
    S.forget()


def test_a_stored_quarter_keeps_the_pledge_and_an_opened_company_keeps_eight_quarters(w):
    parsed = S.parse_xbrl(fake_shp.with_pledge(combined=24_600_000))
    for q in ("2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30"):
        S.store("SAFARI", {"quarter": q, "rec": q, "url": "u", "filed": q + "T10:00", "name": "S"}, parsed)
    assert sorted(S.company("SAFARI")["q"]) == ["2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30"]      # KEEP_QUARTERS
    row = S.company("SAFARI")["q"]["2025-09-30"]
    assert row["pv"] == 1 and row["pl"] == [30_000_000.0, None, 24_600_000.0]
    assert S.mark_deck("SAFARI") and not S.mark_deck("SAFARI")                    # once a day
    assert "SAFARI" in S.deck_symbols()
    for q in ("2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30", "2025-12-31"):
        S.store("SAFARI", {"quarter": q, "rec": q, "url": "u", "filed": q + "T10:00", "name": "S"}, parsed)
    assert len(S.company("SAFARI")["q"]) == S.DECK_QUARTERS == 8


def test_an_opened_companys_backfill_reads_its_filings_once_through_the_exchanges_list(w):
    S.mark_deck("SAFARI")
    got = S.deck_backfill("SAFARI", main.filings_feed, limit=4, sleep=lambda s: None)
    assert got["read"] == 2 and got["left"] == 0 and sorted(S.company("SAFARI")["q"]) == ["2026-03-31", "2026-06-30"]
    assert all(r["pv"] == 1 and "pl" not in r for r in S.company("SAFARI")["q"].values())     # the samples state no pledge: not read
    assert S.deck_backfill("SAFARI", main.filings_feed, sleep=lambda s: None)["read"] == 0      # nothing wanted the second time


def test_the_models_pledge_by_quarter_says_ok_or_not_read_and_fills_the_category_table():
    named = F3.named_with_pledge(read=(False, False, True, True, True, True, True, True))
    pl = O.pledges(named)
    assert [p.state for p in pl] == ["not_read", "not_read"] + ["ok"] * 6
    last = pl[-1]
    assert (last.label, last.pledge_pct, last.encumbered_pct, last.pledge_pct_of_company) == ("Sep 2026", 85.0, 85.0, 51.0)
    inp = FX1.capture(symbol="SUNLIT")
    inp["shareholding"] = {"named": named, "categories": {"cols": ["Sep 2026"], "rows": {"Promoters": [60.0], "Public": [40.0]}}}
    own, gaps = O.ownership(inp)
    assert own.pledge_state == "ok" and own.quarters[-1].pledge_pct == 85.0 and not [g for g in gaps if "pledged" in g.what]
    inp["shareholding"]["named"] = F3.named_with_pledge(read=(False,) * 8)
    own, gaps = O.ownership(inp)
    assert own.pledge_state == "not_read" and [g for g in gaps if "pledged" in g.what]
    inp["shareholding"]["categories"]["rows"]["Promoters"] = [0.0]           # nobody to pledge: no gap
    inp["shareholding"]["named"] = None
    assert not [g for g in O.ownership(inp)[1] if "pledged" in g.what]
    assert O.ownership({**inp, "region": "US"})[0].pledge_state == "not_filed"


# ---------- credit ratings ----------
@pytest.mark.parametrize("subject,text,want", [
    ("Credit Rating- Revision", "CARE Ratings has revised the rating of long term bank facilities from CARE BBB-; Stable to CARE D.",
     ("CARE", "downgrade", "CARE D", "CARE BBB-", "long")),
    ("Credit Rating", "ICRA has downgraded the long-term rating to [ICRA]D from [ICRA]BB+ (Negative) and placed it under the Issuer Not "
     "Cooperating category.", ("ICRA", "not_cooperating", "[ICRA]D", "[ICRA]BB+", "long")),
    ("Credit Rating", "India Ratings has upgraded the company's Long-Term Issuer Rating to IND AA from IND AA-; Outlook Stable.",
     ("India Ratings", "upgrade", "IND AA", "IND AA-", "long")),
    ("Credit Rating", "CRISIL Ratings has revised its rating on the NCDs from CRISIL A+ to CRISIL AA-.",
     ("CRISIL", "upgrade", "CRISIL AA-", "CRISIL A+", "long")),                     # no direction word: the scale says which way
    ("Credit Rating", "CARE Ratings has placed the ratings on Rating Watch with Negative Implications.", ("CARE", "watch", "", "", "")),
    ("Credit Rating", "Acuite has withdrawn the rating of ACUITE BBB on the bank facilities.", ("Acuité", "withdrawn", "ACUITE BBB", "", "")),
    ("Credit Rating", "CRISIL has reaffirmed CRISIL AA+/Stable on the long term bank facilities and CRISIL A1+ on commercial paper.",
     ("CRISIL", "reaffirm", "CRISIL AA+", "", "long")),
    ("Credit Rating", "The health care company: ICRA has assigned [ICRA]AA (Stable) to the proposed NCDs.", ("ICRA", "assigned", "[ICRA]AA", "", "long")),
])
def test_a_rating_filing_is_read_from_its_own_words(subject, text, want):
    got = RT.read_filing(subject, text)
    assert (got["agency"], got["action"], got["rating"], got["previous"], got["term"]) == want
    assert got["quote"] and got["quote"] in f"{subject}. {text}"


@pytest.mark.parametrize("subject,text", [("Credit Rating", "XYZ Limited has informed the Exchange about Credit Rating"),
                                          ("Credit Rating- Revision", "XYZ Limited has informed the Exchange about Credit Rating- Revision"),
                                          ("Credit Rating", "")])
def test_a_rating_filing_whose_words_name_no_action_is_not_read_never_guessed(subject, text):
    assert RT.read_filing(subject, text) is None


def test_the_ratings_coverage_says_what_was_looked_at():
    m = MB.build(F3.sunlit(), "2026-12-16T00:00:00+00:00")
    acts = [(r.date, r.agency, r.action) for r in m.ratings]
    assert acts == [("2025-11-14", "CARE", "withdrawn"), ("2025-03-04", "ICRA", "not_cooperating"), ("2025-03-03", "CARE", "downgrade"),
                    ("2024-06-12", "CARE", "reaffirm")]
    cov = m.ratings_coverage
    assert (cov.state, cov.filings, cov.read, cov.reader) == ("not_read", 6, 4, RT.READER)
    assert [x.date for x in cov.not_read] == ["2026-08-01", "2025-05-20"] and all(x.url for x in cov.not_read)
    st = MB.build(F3.steady(), "2026-12-16T00:00:00+00:00")
    assert [r.action for r in st.ratings] == ["assigned", "upgrade", "reaffirm"]
    inp = FX1.capture(symbol="NONE")
    assert RT.ratings(inp)[1].state == "not_read"                                   # nothing kept: never "none filed"
    inp["kept"] = {"filings": {"rows": [], "covered_since": "2023-12-01", "covered_until": "2026-12-15"}}
    assert RT.ratings(inp)[1].state == "not_filed"
    assert RT.ratings({**inp, "region": "US"})[1].state == "not_filed"


# ---------- officers' exits ----------
def test_an_exit_carries_who_and_the_reason_filed_in_its_own_words():
    m = MB.build(F3.sunlit(), "2026-12-16T00:00:00+00:00")
    by = {(c.role, c.kind): c for c in m.management.changes}
    cfo, ind, cs = by[("CFO", "resigned")], by[("independent director", "resigned")], by[("CS", "resigned")]
    assert (cfo.who, cfo.reason_state, cfo.reason_quote) == ("Rahul Verma", "ok", "due to personal reasons")
    assert ind.reason_quote.startswith("Reason for resignation: pre-occupation") and ind.who == "Asha Rao"
    assert (cs.reason_state, cs.reason_quote) == ("not_read", None)
    assert by[("auditor", "term_ended")].reason_state == "not_filed"
    c = m.changes_coverage
    assert (c.state, c.resignations, c.reasons_quoted, c.reasons_not_read) == ("ok", 4, 2, 2) and c.years >= 3
    assert B.reason_of("Mr X has resigned w.e.f. today.") is None


# ---------- results filings in XBRL ----------
def _docs():
    return FX.company("SUNLIT", rpt_lines=fake_rpt.gensol_like)


def test_a_results_filing_is_read_into_lines_segments_and_the_auditors_opinion():
    docs = FX.company("SUNLIT", rpt_lines=fake_rpt.gensol_like, audit_modified=True)
    p = RX.parse(docs["INTEGRATED_FILING_INDAS_SUNLIT_2026-03-31_C.xml"])
    assert (p["end"], p["start"], p["ytd_start"], p["basis"]) == ("2026-03-31", "2026-01-01", "2025-04-01", "consolidated")
    assert p["q"]["revenue"] == 400.0 and p["q"]["exceptional"] == -5.0 and p["q"]["other_income"] == 6.0 and p["q"]["eps"] == 4.2
    assert p["ytd"]["revenue"] == 1480.0                               # the year to Mar 2026: 340 + 360 + 380 + 400
    assert [s["name"] for s in p["segments"]] == ["EPC contracts", "Electric vehicles leasing"]      # "Unallocable" is not a segment
    assert p["audit"] == {"opinion": "modified", "kind": "qualified", "quote": "Modified opinion: qualified"}
    assert p["rpt"]["rows"][0]["counterparty"] == "Sunlit Mobility Private Limited"
    with pytest.raises(RX.BadFiling):
        RX.parse(FX.doc("X", "2026-09-30", "2026-07-01", "2026-04-01", dtd=True))
    with pytest.raises(RX.BadFiling):
        RX.parse(FX.doc("X", "2026-09-30", "2026-07-01", "2026-04-01", q={"SomethingElse": 1}))


def test_a_companys_filings_are_read_a_few_a_turn_once_each_and_kept_bounded():
    docs = _docs()
    ex = FX.Exchange("SUNLIT", docs)
    box, slept = {}, []
    put = lambda r, s, v: box.__setitem__(s, v) or True          # noqa: E731
    get = lambda r, s: box.get(s)                                # noqa: E731
    got = RX.refresh("IN", "SUNLIT", nse=ex, now=NOW, get=get, put=put, sleep=slept.append)
    assert got == {"listed": 16, "read": RX.DOCS_PER_TURN, "left": 16 - RX.DOCS_PER_TURN, "kept": True}
    assert len(slept) == RX.DOCS_PER_TURN - 1 and ex.calls[0][0] == "/api/integrated-filing-results" and ex.calls[0][2] == "metrics"
    while RX.refresh("IN", "SUNLIT", nse=ex, now=NOW, get=get, put=put, sleep=slept.append)["left"]:
        pass
    archive = [c for c in ex.calls if c[0] == "archive"]
    assert len(archive) == 16 and len({c[1] for c in archive}) == 16                     # each document once
    again = RX.refresh("IN", "SUNLIT", nse=ex, now=NOW, get=get, put=put, sleep=slept.append)
    assert again["read"] == 0 and not again["kept"]
    assert len(json.dumps(box["SUNLIT"])) <= RX.MAX_BYTES
    assert RX.refresh("US", "MSFT", nse=ex) == {"listed": 0, "read": 0, "left": 0, "kept": False}


def test_the_models_results_filed_and_quarters():
    m = MB.build(F3.sunlit(), "2026-12-16T00:00:00+00:00")
    r = m.results_filed
    assert r.state == "ok" and len(r.quarters) == 16 and (r.exceptional_quarters, r.exceptional_of) == (3, 8)
    assert {q.basis for q in r.quarters} == {"consolidated", "standalone"} and all(set(q.lines) <= set(K.FILED_LINES) for q in r.quarters)
    assert [a.label for a in r.audit] == ["Mar 2025", "Mar 2026"]
    assert r.segments[-1].segments[0].share_pct == 70.0 and r.segments[-1].segments[0].ebit_margin == 11.4
    assert {q.label: q.exceptional for q in m.quarterly.quarters}["Mar 2026"] == -5.0
    assert RX.results({"region": "IN"})[0].state == "not_read"
    assert RX.results({"region": "IN", "filed": {"none": "no filing", "docs": {}}})[0].state == "not_filed"
    assert RX.results({"region": "US"})[0].state == "not_filed"


# ---------- related-party transactions ----------
def test_related_party_lines_are_grouped_and_set_against_the_half_years_revenue():
    rp, gaps = rpt.related_party({"region": "IN", "filed": F3.filed_piece()})
    assert rp.state == "ok" and not gaps and [p.label for p in rp.periods] == ["Mar 2025", "Sep 2025", "Mar 2026", "Sep 2026"]
    last = rp.periods[-1]
    assert (last.total.value, last.promoter_group.value, last.given_promoter_group.value) == (956.2, 956.2, 930.0)
    assert (last.revenue.value, last.share_of_revenue.value) == (860.0, 111.19)          # 420 + 440; the half-year's own filing
    assert rp.periods[2].revenue.value == 780.0                                          # the year's 1480 less the first half's 700
    assert rp.periods[0].revenue is None                                                 # its first half is not stored: never guessed
    loan = next(r for r in last.rows if r.kind == "loan_given")
    assert (loan.group, loan.given, loan.closing.value) == ("promoter_group", True, 610.0)
    steady, _ = rpt.related_party({"region": "IN", "filed": F3.filed_piece("STEADY", lambda h: fake_rpt.steady())})
    assert steady.periods[-1].given.value == 0.0 and steady.periods[-1].promoter_group.value == 0.0
    assert {r.group for r in steady.periods[-1].rows} == {"associate_jv", "kmp"}
    none, _ = rpt.related_party({"region": "IN", "filed": F3.filed_piece("NONE", None)})
    assert none.state == "not_filed"                                                      # half-years read, no lines in them
    assert rpt.related_party({"region": "US"})[0].state == "not_filed"


@pytest.mark.parametrize("relation,group", [("Wholly owned subsidiary", "subsidiary"), ("Fellow subsidiary", "promoter_group"),
                                            ("Joint venture", "associate_jv"), ("Promoter group company", "promoter_group"),
                                            ("Enterprise over which KMP have significant influence", "promoter_group"),
                                            ("Relative of director", "kmp"), ("Key Managerial Personnel", "kmp"), ("", "other")])
def test_a_counterpartys_group_comes_from_its_filed_relation_only(relation, group):
    assert rpt.group_of(relation) == group


# ---------- the standalone summary ----------
def test_the_standalone_summary_is_kept_and_carried_when_a_later_read_lacks_the_page():
    page = {"pl": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Sales +": [100, 120], "Net Profit +": [10, 12]}}, "basis": "consolidated"}
    other = {"pl": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Sales +": [80, 90], "Net Profit +": [11, 14], "Expenses +": [60, 70]}},
             "balance": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Borrowings +": [5, 6], "Fixed Assets +": [50, 55]}}}
    first = keep.piece_of(page, "IN", "ABC", other, kept_at="2026-12-01T00:00")
    assert first["standalone"]["tables"]["pl"]["rows"] == {"Sales +": [80, 90], "Net Profit +": [11, 14]}
    assert first["standalone"]["tables"]["balance"]["rows"] == {"Borrowings +": [5, 6]}
    later = keep.carry_standalone(first, keep.piece_of(page, "IN", "ABC", None, kept_at="2026-12-10T00:00"))
    assert later["standalone"]["carried"] == "2026-12-01" and later["hash"] != keep.piece_of(page, "IN", "ABC", None)["hash"]
    st = L.from_tables({**later, "other": None}, "IN", "ABC", False, [], "company:long")
    assert [fv.value for fv in st.standalone["profit"]] == [11.0, 14.0]
    gap = L.consolidation(st)
    assert gap.state == "ok" and (gap.below_last5, gap.of_last5) == (2, 2) and [y.gap.value for y in gap.years] == [-1.0, -2.0]
    assert L.consolidation(st.model_copy(update={"standalone": {}})).state == "not_read"
    assert L.consolidation(st.model_copy(update={"basis": "standalone"})).state == "not_filed"


# ---------- the idle turn ----------
def test_the_filings_upkeep_reads_one_opened_company_a_turn_within_the_days_cap(monkeypatch):
    kv = {}
    monkeypatch.setattr(FU, "_load", lambda: json.loads(kv.get("st") or "{}"))
    monkeypatch.setattr(FU, "_save", lambda st: kv.__setitem__("st", json.dumps(st)))
    entries = [{"label": "IN:AAA", "at": NOW.timestamp()}, {"label": "US:MSFT", "at": NOW.timestamp() + 5},
               {"label": "IN:BBB", "at": NOW.timestamp() - 10}]
    done = []

    def fill(region, sym, nse, now):
        done.append(sym)
        return {"left": sym == "BBB", "results": {"read": 1}}
    assert FU.tick(NOW, entries=entries, fill_fn=fill) == {"filings": "IN:AAA", "results": {"read": 1}}
    assert FU.tick(NOW, entries=entries, fill_fn=fill)["filings"] == "IN:BBB"
    assert FU.tick(NOW, entries=entries, fill_fn=fill) == {}                    # AAA looked at this week, BBB taken up again in 2 hours
    later = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
    assert FU.tick(later, entries=entries, fill_fn=fill)["filings"] == "IN:BBB"
    monkeypatch.setattr(FU, "FILINGS_PER_DAY", 3)
    assert not FU.due(later) and FU.tick(later, entries=entries, fill_fn=fill) == {}
    assert done == ["AAA", "BBB", "BBB"] and "MSFT" not in done
    assert FU.tick(NOW, entries=entries, fill_fn=lambda *a: 1 / 0) == {}        # never raises


# ---------- the model ----------
def test_a_build_reads_nothing_else_and_gives_the_same_model_each_time():
    a1 = MB.build(F3.sunlit(), "2026-12-16T00:00:00+00:00").model_dump_json()
    MB.build(F3.steady(), "2026-12-16T00:00:00+00:00")
    assert MB.build(F3.sunlit(), "2026-12-16T00:00:00+00:00").model_dump_json() == a1


@pytest.mark.parametrize("slug", FX1.slugs())
def test_each_golden_company_says_what_its_filings_readers_hold(slug):
    inp = FX1.golden(slug)
    m = MB.build(inp, "2026-12-16T00:00:00+00:00")
    us = inp["region"] == "US"
    # (changed on purpose, gold196: recaptured inputs 19 Dec) the recaptures keep the results filings read (results_filed "ok" for every
    # Indian company but GENSOL's frozen capture) and, for two companies, the pledge filings: each reader holds what its capture holds
    # or says it is not read
    assert m.results_filed.state in (("not_filed",) if us else ("not_read", "ok"))
    assert m.related_party.state in (("not_filed",) if us else ("not_read", "ok"))
    assert m.ratings_coverage.state in (("not_filed",) if us else ("not_read", "ok", "not_filed"))
    assert m.ownership.pledge_state in (("not_filed",) if us else ("not_read", "ok")) and m.changes_coverage is not None
    if not us and not inp.get("filed"):
        assert m.results_filed.state == "not_read", slug                # nothing kept: said not read, never invented
    assert m.statements.vs_standalone is None or m.statements.vs_standalone.state in ("ok", "not_read", "not_filed")
