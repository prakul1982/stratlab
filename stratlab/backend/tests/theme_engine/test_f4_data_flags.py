"""f4 (lanes20): the model gates' data flags on the golden set resolved where the figures stage handles the case, never by loosening a gate.

- F4 flags a figure the theme counts ("ok"); a figure the figures stage already marked and keeps out of every median (n.m., a gain ‡, not
  reconciled †, invalid, held) is not flagged again, as v1 marks it once (deck.py n.m./‡/†, theme_data.in_median).
- A net margin above the EBITDA margin is still flagged whatever its sign (v1's one_off needs a positive net; the plan's F4 does not).
- A margin's year-on-year move is measured between the figure's own year and the year before it, both inside their bounds.
- A gain outside the business is said as v1 says ‡; beyond ±100% it is n.m. keeping that note (v1 deck181, RC5); that year's ROE is a one-off.
- The golden fixture reads each member's figures from the admin capture's page facts as production does (v1's dive rows only without one).
- The who-sells-what matrix gives a name on two lines a row of two lines (us-reits, once every member has figures: L5)."""
from app.intel import theme_data as D
from app.theme_engine.contracts import FigureValue, Period, SourceRef
from app.theme_engine.figures import bounds, rows
from app.theme_engine.gates.run import incomplete
from app.theme_engine.layout import checks
from app.theme_engine.viz import matrix
from tests.theme_engine import r2b_fixtures as F


def fv(key, v, state="ok", label="Mar 2026", flags=None):
    return FigureValue(key=key, value=v, state=state, unit="%", period=Period(label=label), source=SourceRef(kind="page"), flags=list(flags or []))


def hist(key, *pairs):
    return {key: [fv(key, v, label=lab) for lab, v in pairs]}


def f4(x):
    return [f for f in x.flags if f.startswith("F4:")]


# ---------- F4 on what the theme counts ----------
def test_a_net_margin_above_ebitda_is_flagged_only_while_the_theme_counts_it():
    got = bounds.apply({"ebitda": fv("ebitda", 5.2), "net": fv("net", 12.4)})
    assert f4(got["net"]) == ["F4: net above EBITDA"]
    for state in ("one_off", "check", "not_meaningful"):          # ‡ a gain, † not reconciled or invalid, n.m.: marked, out of medians
        got = bounds.apply({"ebitda": fv("ebitda", 5.2), "net": fv("net", 12.4, state, flags=["its own note"])})
        assert f4(got["net"]) == [] and got["net"].flags == ["its own note"] and got["net"].state == state


def test_a_loss_smaller_than_the_ebitda_loss_is_still_flagged():
    # v1's one_off needs a positive net margin; F4 (plan 5: "net margin above EBITDA margin") does not, and is not loosened here
    assert f4(bounds.apply({"ebitda": fv("ebitda", -67.1), "net": fv("net", -52.7)})["net"]) == ["F4: net above EBITDA"]
    # set against an EBITDA margin the row prints as n.m. too; never against one held out of the row
    assert f4(bounds.apply({"ebitda": fv("ebitda", -133.0, "not_meaningful"), "net": fv("net", -25.5)})["net"]) == ["F4: net above EBITDA"]
    assert f4(bounds.apply({"ebitda": fv("ebitda", None, "check"), "net": fv("net", 4.0)})["net"]) == []


def test_returns_beyond_100_are_flagged_either_way_and_once_however_often_the_bounds_apply():
    got = bounds.apply({"roe": fv("roe", -120.0), "roce": fv("roce", 157.0)})
    assert f4(got["roe"]) == ["F4: roe beyond ±100%"] and f4(got["roce"]) == ["F4: roce beyond ±100%"]
    h = hist("net", ("Mar 2025", 2.0), ("Mar 2026", 30.0))
    once = bounds.apply({"ebitda": fv("ebitda", 10.0), "net": fv("net", 30.0)}, "", h)
    twice = bounds.apply(once, "", h)
    assert f4(twice["net"]) == f4(once["net"]) == ["F4: net above EBITDA", "F4: net moved +28.0 points in a year"]


# ---------- a margin's move in a year ----------
def test_a_margin_move_is_the_figures_own_year_against_the_year_before():
    h = hist("ebitda", ("Mar 2024", 41.8), ("Mar 2025", 26.6), ("Mar 2026", 8.7))
    assert f4(bounds.apply({"ebitda": fv("ebitda", 8.7)}, "", h)["ebitda"]) == ["F4: ebitda moved -17.9 points in a year"]
    # FORTISMLR: no margin in its latest two years; the move between two earlier years is not this figure's
    h = hist("net", ("Mar 2023", -18.0), ("Mar 2024", 76.8), ("Mar 2025", None), ("Mar 2026", None))
    assert f4(bounds.apply({"net": fv("net", None, "unavailable")}, "", h)["net"]) == []
    assert f4(bounds.apply({"net": fv("net", 5.0)}, "", h)["net"]) == []
    # a gap year: Mar 2024 is not the year before Mar 2026
    h = hist("net", ("Mar 2024", -10.0), ("Mar 2026", 20.0))
    assert f4(bounds.apply({"net": fv("net", 20.0)}, "", h)["net"]) == []


def test_no_move_is_measured_to_or_from_a_margin_beyond_its_bounds():
    # SAMSRITA: −4950% to −43550%; DOLPHMED's +16 points stays flagged
    h = hist("ebitda", ("Mar 2025", -4950.0), ("Mar 2026", -60.0))
    assert f4(bounds.apply({"ebitda": fv("ebitda", -60.0)}, "", h)["ebitda"]) == []
    h = hist("ebitda", ("Mar 2025", 0.0), ("Mar 2026", 16.0))
    assert f4(bounds.apply({"ebitda": fv("ebitda", 16.0)}, "", h)["ebitda"]) == ["F4: ebitda moved +16.0 points in a year"]
    # a figure not counted (here n.m.) gets no move flag either
    h = hist("ebitda", ("Mar 2025", 10.0), ("Mar 2026", 99.0))
    assert f4(bounds.apply({"ebitda": fv("ebitda", 140.0)}, "", h)["ebitda"]) == []


# ---------- ‡ and n.m. as v1 marks them ----------
def _row(**kw):
    rec = {"state": D.VERIFIED, "value": kw.get("net")}
    return {"year": "Mar 2026", "verify": {"net": rec}, **kw}


def test_a_gain_outside_the_business_is_said_as_v1_says_it_and_n_m_beyond_100():
    st, v, flags = rows._state("net", _row(net=24.6, ebitda=5.6, gain=True))
    assert st == "one_off" and v == 24.6 and rows.GAIN_NOTE in flags and not any("not explained" in f for f in flags)
    st, v, flags = rows._state("net", _row(net=662.7, ebitda=-11.8, gain=True))          # Kiri Industries: n.m.‡ in v1 (deck181)
    assert st == "not_meaningful" and v == 662.7 and "beyond ±100% of revenue" in flags and rows.GAIN_NOTE in flags


def test_the_roe_of_a_gain_year_is_a_one_off_with_its_note():
    st, v, flags = rows._state("roe", _row(net=242.4, ebitda=10.5, roe=168.0, gain=True))          # Raymond's demerger year
    assert st == "one_off" and v == 168.0 and rows.GAIN_ROE_NOTE in flags
    assert rows._state("roe", _row(net=12.0, ebitda=20.0, roe=168.0))[0] == "ok"
    assert rows._state("roe", {"year": "Mar 2026", "roe": 15.0, "gain": True, "bank": True})[0] == "ok"


# ---------- the golden fixture reads the admin capture's page facts ----------
def test_the_golden_model_has_figures_for_the_members_v1s_dive_did_not_read():
    from tools import golden as G
    d = G.inputs("it-services")
    mem, _ = G.membership_of(d)
    rows_ = {r.get("symbol") for b in d["dive"]["layers"] for r in b.get("companies") or []}
    model, _about = F.golden("it-services")
    figs = {s: mc.figures for s, mc in model.companies.items() if mc.figures is not None}
    counted = [x.symbol for x in mem.decisions if x.counted()]
    extra = [s for s in counted if s not in rows_]
    assert extra and all(s in figs for s in extra)
    # read as production reads a piece (facts.read_piece), every member with a stored page, those v1's dive read too
    assert all(figs[s].piece_hash != "golden:it-services" for s in counted if d["page_facts"].get(s))
    assert any(s in rows_ for s in counted if d["page_facts"].get(s))
    assert not [n for n in incomplete(mem, figs) if n.startswith("revenue:")]
    # a public capture keeps no page facts: its model is as before
    assert F.page_figures({"region": "IN"}, mem, {}, None) == {}


# ---------- the matrix's rows hold their names ----------
def test_a_name_on_two_lines_gets_a_row_of_two_lines():
    names = ["WELLTOWER", "Prologis", "Blackstone Real Estate Income Trust", "WEYERHAEUSER"] + [f"Co {i}" for i in range(8)]
    rs = [{"name": n, "cells": {"Industrial": True, "Retail": i % 2 == 0}} for i, n in enumerate(names)]
    def codes(h):
        return {f.code for f in checks.check_scene(matrix.who_sells_what(rs, ["Industrial", "Retail"], w=4.0, h=h))}
    # at 4.0 in the twelve rows shared evenly gave the two-line name a row of one and a half lines: it ran into its neighbours (L5) and
    # nothing asked for more height; now the rows that do not fit are said (L1), so the block is given more, and at 4.5 in all fit
    assert codes(4.0) == {"L1"}
    assert codes(4.5) == set()


# ---------- round 2: marks with v1's meanings, decided once in figures ----------
def test_each_figure_gets_its_mark_and_note_once_in_the_figures_stage():
    from app.theme_engine.figures import marks
    h = hist("ebitda", ("Mar 2025", 26.6), ("Mar 2026", 8.7))
    got = bounds.apply({"ebitda": fv("ebitda", 8.7), "roe": fv("roe", 120.0), "net": fv("net", 3.0)}, "", h)
    assert (got["ebitda"].mark, got["ebitda"].note) == ("unusual", "moved −17.9 pts on the year")
    assert (got["roe"].mark, got["roe"].note) == ("unusual", "ROE beyond ±100%") and got["net"].mark == ""
    gain = fv("net", 24.6, "one_off", flags=[rows.GAIN_NOTE])
    unrec = fv("net", 25.7, "check", flags=["not_reconciled", "net profit above EBITDA; nothing stored explains it"])
    invalid = fv("net", -26450.0, "check", flags=["invalid", "net profit 10 times its revenue or more (a unit gap); no stored line gives it"])
    nm_gain = fv("net", 662.7, "not_meaningful", flags=["beyond ±100% of revenue", rows.GAIN_NOTE])
    got = {k: bounds.apply({"net": x})["net"] for k, x in (("gain", gain), ("unrec", unrec), ("invalid", invalid), ("nm", nm_gain))}
    assert [got[k].mark for k in ("gain", "unrec", "invalid", "nm")] == ["gain", "unreconciled", "check", "gain"]
    assert got["invalid"].note.startswith("invalid: net profit") and "…" not in got["invalid"].note
    # (changed on purpose, Release 230, the owner 25 Dec: a flag is said in words, never printed as a symbol)
    assert {marks.name(c) for c in marks.MARKS} == {"Lifted by a gain", "Not reconciled", "Under check", "Unusual"}
    assert not any(ch.isdigit() for _g, m in marks.MARKS.values() for ch in m)          # legend text prints with no model id (C1)


def test_every_document_says_what_each_mark_means():
    from app.theme_engine.docs.sections import base, overview
    from app.theme_engine.figures import marks
    badges = {b for b, _t in overview.LEGEND}
    assert {"Lifted by a gain", "Not reconciled", "Under check", "Unusual", "n.m."} <= badges and not any(x in "".join(badges) for x in marks.SYMBOLS)
    assert all(g in base.NOTE_STATES for g, _m in marks.MARKS.values()) and not any(ch.isdigit() for ch in base.NOTE_STATES)


# ---------- round 2: F4 fires when an anomaly reaches print without its mark and note ----------
def _marked(slug="hospitals"):
    model, about = F.golden(slug)
    for s, mc in sorted(model.companies.items()):
        if mc.decision.counted() and mc.figures is not None:
            for k, x in mc.figures.figures.items():
                if x.mark == "unusual":
                    return model, about, s, k
    raise AssertionError("no unusual figure in the golden model")


def _without_mark(model, s, k):
    mc = model.companies[s]
    figs = {**mc.figures.figures, k: mc.figures.figures[k].model_copy(update={"mark": "", "note": ""})}
    f = mc.figures.model_copy(update={"figures": figs})
    return model.model_copy(update={"companies": {**model.companies, s: mc.model_copy(update={"figures": f})}})


def test_f4_passes_a_marked_anomaly_and_fires_on_one_without_its_mark():
    from app.theme_engine.gates import figures as GF
    model, _about, s, k = _marked()
    assert GF.f4(model) == []
    got = GF.f4(_without_mark(model, s, k))
    assert [(f.code, f.severity, f.subject) for f in got] == [("F4", "P1", s)] and "without its mark and note" in got[0].message


def test_f4_reads_the_documents_for_a_symbol_the_note_and_its_meaning():
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    from app.theme_engine.figures import marks
    from app.theme_engine.gates import figures as GF
    model, about, s, k = _marked()
    docs = {kd: to_json(v) for kd, v in web.all_three(model, about).items()}
    assert GF.f4_docs(model, docs) == []
    ref = f"co:{s}:{k}"
    assert not any(x in str(docs) for x in marks.SYMBOLS)                    # Release 230: on no page, slide or guide

    def strip(x, what):
        if isinstance(x, dict):
            if what == "mark" and x.get("ref") == ref:
                return {**x, "text": x["text"] + marks.SYMBOLS[1]}
            if what == "note" and x.get("ref") == ref + ":note":
                return {"text": ""}
            return {kk: strip(v, what) for kk, v in x.items()}
        if isinstance(x, list):
            return [strip(v, what) for v in x]
        return x
    for what, says in (("mark", "with a symbol"), ("note", "no note saying why")):
        broken = {**docs, "analysis": strip(docs["analysis"], what)}
        got = GF.f4_docs(model, broken)
        assert got and all(f.code == "F4" and f.severity == "P1" for f in got) and any(says in f.message for f in got), what


# ---------- round 2: v1's size and quality floor in the membership ----------
def test_v1s_size_floor_leaves_a_dust_member_out_with_v1s_reason():
    from app.theme_engine.contracts import MembershipDecision
    from app.theme_engine.universe import roles
    from app.theme_engine.universe.candidates import Cand
    cands = {"BIG": Cand("BIG", facts={"revenue": 900.0, "market_cap": 4000.0}),
             "DUST": Cand("DUST", facts={"revenue": 3.0, "market_cap": 40.0}),
             "OWN": Cand("OWN", facts={"revenue": 3.0, "market_cap": 40.0}),
             "ADJ": Cand("ADJ", facts={"revenue": 3.0, "market_cap": 40.0})}
    ds = [MembershipDecision(symbol="BIG", role="core", layer_id="a", confidence="high"),
          MembershipDecision(symbol="DUST", role="core", layer_id="a", confidence="high"),
          MembershipDecision(symbol="OWN", role="core", layer_id="a", confidence="high", decided_by="owner"),
          MembershipDecision(symbol="ADJ", role="adjacent", layer_id="a", confidence="high")]
    got = {d.symbol: d for d in roles.size_floor(ds, cands, "IN")}
    assert got["BIG"].role == "core" and got["OWN"].role == "core" and got["ADJ"].role == "adjacent"
    assert got["DUST"].role == "excluded" and got["DUST"].layer_id is None and not got["DUST"].counted()
    assert got["DUST"].reasons[0] == D.dust_of("IN", {"revenue": 3.0, "cap": 40.0, "year": None}, "").join(
        ("under the theme's size and quality floor: ", ""))


def test_the_golden_membership_leaves_v1s_dust_out():
    from tools import golden as G
    mem, _ = G.membership_of(G.inputs("hospitals"))
    out = [d for d in mem.decisions if d.role == "excluded" and d.reasons and d.reasons[0].startswith("under the theme's size and quality floor")]
    assert out and all("under the theme's floor" in d.reasons[0] or "no market value" in d.reasons[0] or "a year or more before" in d.reasons[0]
                       for d in out)
