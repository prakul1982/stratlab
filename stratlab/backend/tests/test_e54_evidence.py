"""Lane e54 (Release 54): evidence states and population reconciliation, from the owner's review of the live R53 decks.

1. P0 membership-evidence states, one each, the same on the deck, the app's theme page and the public page: "description_verified" (own
   words read and showing the work), "industry_code_supported" (kept on its official industry alone), "membership_unverified" (not checked
   yet); never "confirmed by their own description" for a company kept on its industry (Medical devices p.4: "100 confirmed by their own
   description" beside "18 companies with figures have no description in their own words yet"; Hospitals 98 vs 43). Counts add up.
2. P0 core vs adjacent populations: every count says which population it is of (Medical devices: "76 with figures" beside "Each layer" rows
   adding up to 100, the adjacent participants among them); the core's share of market value leaves the adjacent out.
3. P1 consolidated vs segment: a company whose whole-company figures, of another way of earning too, stand in a layer's figures says so on
   its row and in the layer's notes; layers of different ways of earning set side by side say why they are never ranked against each other.
4. P1 verified coverage: the membership check moves on through the companies not checked yet, a bounded step each stored read (Biotech
   "564 still not checked", Software 488: the check was always the same window), with the checked share after each version.
deck_check: "evidence state" and "population mismatch".

The live inputs are tests/fixtures/themes_live/inputs_r52 (the owner's read-only placement inputs of 14 Nov 2026); every figure is synthetic."""
import json
import re
from datetime import date

from app import public_themes
from app.intel import theme_base, theme_changes as TC, theme_data as D, theme_routes as TR
from tests.test_d53_fixes import DC, inputs, replay
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)

WORDS = D._stems("Medical devices implants catheters surgical instruments")


# ---------- 1. evidence states ----------
def test_each_company_has_one_evidence_state_and_an_industry_code_is_never_its_own_description():
    base = {"base": True, "basis": "industry", "industry": "Surgical & Medical Instruments"}
    assert D.evidence_state({**base, "ticker": "A", "name": "Alpha", "what": ""}, WORDS) == "industry_code_supported"
    # a line that is no words of its own about its work (an encyclopedia's lead) is no description either
    lead = {**base, "ticker": "B", "name": "Beta Corp", "what": "Beta Corp is an American company headquartered in Ohio"}
    assert D.evidence_state(lead, WORDS) == "industry_code_supported"
    assert D.evidence_state({**base, "ticker": "C", "name": "Gamma", "what": "We make catheters and surgical instruments."}, WORDS) == "description_verified"
    # its stored description read and found to say its layer's work (verified), with its own words there to show
    ver = {**base, "ticker": "D", "name": "Delta Ltd", "what": "", "verified": True}
    assert D.evidence_state(ver, WORDS, about="Delta Ltd makes orthopaedic implants for hospitals.") == "description_verified"
    assert D.evidence_state(ver, WORDS, about=None) == "industry_code_supported"          # nothing of its own to show: its industry
    assert D.evidence_state({"ticker": "E", "name": "Eps", "base": False, "verified": True, "what": "makes implants"}, WORDS) == "description_verified"
    # v55 (R55 review, updated on purpose): a company the map named whose check gave no answer (no words of its own) is not checked yet, never
    # one whose own words describe other work (the live R54 Payments deck's Adyen)
    assert D.evidence_state({"ticker": "F", "name": "Phi", "base": False, "verified": False, "what": ""}, WORDS) == "membership_unverified"
    assert D.evidence_state({**base, "ticker": "G", "name": "Gee", "what": "We operate a chain of hotels and restaurants."}, WORDS) == "not_confirmed"
    assert D.evidence_state({"ticker": "H", "name": "Aitch", "what": ""}, WORDS) == "membership_unverified"     # a map from before the checks
    assert D.evidence_state({"ticker": "I", "base": True, "basis": "list", "name": "Eye", "what": ""}, WORDS) == "list_supported"
    assert D.evidence_counts({"A": "description_verified", "B": "industry_code_supported"})["industry_code_supported"] == 1


# ---------- 3. consolidated figures and ways of earning ----------
def _layer(name, fam, mid, cos):
    return {"layer": name, "model": {"id": mid, "family": fam, "line": ""}, "companies": cos}


def _c(sym, tags=(), **kw):
    return {"symbol": sym, "name": f"{sym.title()} Corp", "status": "core", "revenue": 100.0, "model_tags": list(tags), "calc": {"in": True}, **kw}


# ---------- 4. the membership check moves on ----------
def _map(n):
    return {"value_chain": [{"layer": "Drug makers", "official": True, "basis": "industry",
                             "companies": [{"ticker": f"C{i:03d}", "name": f"Co {i}", "base": True, "basis": "industry", "cap": 1000.0 - i, "what": ""}
                                           for i in range(n)]}]}


def test_the_membership_check_moves_on_through_the_companies_not_checked_yet_a_bounded_step_each_time():
    """Fails before: the companies checked were always the same window (every company the AI named, then the largest by market value), so a
    theme of 821 showed the same 721 not checked yet after every check."""
    m = _map(250)
    about = {"C100": "Co 100 makes drugs for diabetes."}.get
    first = D.membership_round(m, {f"C{i:03d}" for i in range(100)}, D._stems("drug makers pharmaceuticals"), about, step=60)
    assert sorted(first) == [f"C{i:03d}" for i in range(100, 160)]          # the next 60 by market value
    assert first["C100"] == "description_verified" and first["C101"] == "industry_code_supported"
    second = D.membership_round(m, {f"C{i:03d}" for i in range(100)} | set(first), set(), about, step=60)
    assert sorted(second) == [f"C{i:03d}" for i in range(160, 220)]


def test_each_stored_read_keeps_what_was_checked_and_the_checked_share_after_it():
    m = _map(250)
    window = {f"C{i:03d}": "industry_code_supported" for i in range(100)}
    dive = {"evidence": window, "coverage": {"placed": 250}}
    # (updated on purpose, h56: each point is the evidence tally's, with its description-verified count; a theme of 250: 63 a read)
    one = TR.membership_check("Drug makers", m, m, dive, None, lambda s: None, date(2026, 11, 7))
    assert (one["checked"], one["total"], one["step"]) == (163, 250, 63) and one["history"] == [["2026-11-07", 163, 250, 0]]
    snap = TC.snapshot({**dive, "membership_check": one, "layers": [{"layer": "Drug makers", "companies": [{"symbol": "C000", "name": "Co 0"}]}]}, ["C000"])
    assert len(snap["ev"]) == 63 and set(snap["ev"].values()) == {"i"} and snap["ev_hist"] == [["2026-11-07", 163, 250, 0]]
    stored = TC.apply({}, snap)["snap"]
    two = TR.membership_check("Drug makers", m, m, dive, stored, lambda s: None, date(2026, 11, 14))
    assert (two["checked"], two["step"]) == (226, 63) and two["history"] == [["2026-11-07", 163, 250, 0], ["2026-11-14", 226, 250, 0]]
    # the deck says the progress, and the tally adds up to the theme's companies
    v = {"membership": {"placed": 100, "confirmed": 100, "not_confirmed": 0}, "membership_evidence": {"industry_code_supported": 100}, "membership_check": two}


# ---------- the public page and the deck gate ----------
def test_the_public_page_says_each_companys_evidence_state_from_the_stored_dive(monkeypatch):
    dive = {"evidence": {"A": "description_verified", "B": "industry_code_supported"}, "membership_check": {"outside": {"C": "industry_code_supported"}}}
    of = public_themes._evidence(dive)
    assert (of("A"), of("C"), of("D")) == ("description_verified", "industry_code_supported", "membership_unverified")
    assert public_themes._evidence({}) is None
    assert "confirm the work its layer names; a company of the theme's official industries is shown on that classification" in public_themes.METHOD
    payload = {"value_chain": [{"layer": "Ships", "companies": [{"ticker": "A", "name": "A Ltd", "verified": True, "what": "builds ships"},
                                                                {"ticker": "B", "name": "B Ltd", "base": True, "basis": "industry", "verified": False},
                                                                {"ticker": "D", "name": "D Ltd", "base": True, "basis": "industry", "verified": False}]}]}
    monkeypatch.setattr(public_themes, "_dive", lambda r, n, p: dive)
    monkeypatch.setattr(public_themes, "_index_caps", lambda r: {})
    monkeypatch.setattr(public_themes.stock_pages, "companies", lambda r: set())
    v = public_themes.view({"region": "IN", "name": "Ships", "label": "Ships", "slug": "ships", "at": None}, payload)
    # e80 (updated on purpose: LIVE16A-008, the members whose own words describe other work are counted too, so the parts add up)
    assert v["evidence"] == {"description_verified": 1, "industry_code_supported": 1, "list_supported": 0, "membership_unverified": 1, "not_confirmed": 0}
    page = public_themes.render(v)
    # l55 (R55, the owner's review of the live R54 decks, updated on purpose): the deck's state names, never "confirmed"
    assert "Membership: 1 description-verified, 1 industry-supported, 1 not checked." in page
    # (updated on purpose, LIVE9A-011: each company's state is its row's Membership cell in the layer's table)
    # (updated on purpose, LIVE10A-007: each cell carries its column's name for the phone's stacked rows)
    assert re.search(r'<td class="l" data-label="Ticker">B</td>.*?<td class="l" data-label="Membership">industry-supported \(official industry only\)</td>', page, re.S)
    assert re.search(r'<td class="l" data-label="Ticker">D</td>.*?<td class="l" data-label="Membership">not checked</td>', page, re.S) and "3 companies in 1 layer" in page


def test_deck_check_finds_evidence_state_contradictions_and_population_mismatches():
    # the live R53 Medical devices deck's own words (pdftotext of scratchpad/lanes11/r53-decks), its two columns interleaved
    meddev = ("Data confidence\n                               222 companies (217 in the exchange's industry list, 5 added by the AI); 100 checked\n"
              "                                                                       Only confirmed companies count in a median\n"
              " Universe                      (the map's own picks, then the largest by market value): 100 confirmed by their own\n"
              "                                                                       or total.\n"
              "                               description, 0 not; 122 not checked yet.\n"
              " Membership                    18 companies with figures have no description in their own words yet: SS Innovations\n\f"
              "Coverage\n Companies, by count           76 of 222              companies: confirmed, with figures, of every company the deck lists\n"
              "                                                      companies with figures: Implantable devices 13 of 13 · Surgical robotics systems 25 of 25 · Orthopedic and surgical device\n"
              " Each layer                                           makers 14 of 14 · Home and wearable monitoring devices 12 of 12 · High-volume disposables and supplies 9 of 9 · Diagnostic\n"
              "                                                      and genetic testing labs 16 of 16 · Hospital and care facility operators 8 of 8 · Other medical device companies 3 of 3\n"
              "StratLab · Medical devices · Theme deep dive · 14 Nov 2026\n")
    got = DC.check_text(meddev)["counts"]
    assert got["evidence state"] == 1 and got["population mismatch"] == 1
    hosp = "Universe 98 companies; 98 confirmed by their own description, 0 not yet.\nMembership 43 companies with figures have no description in their own words yet: A.\n"
    assert DC.check_text(hosp)["counts"]["evidence state"] == 1
    fixed = ("Universe 222 companies; 100 checked (the map's own picks, then the largest by market value): 82 confirmed by their own description, 18 kept on "
             "their official industry only, 0 whose own words describe other work; 122 not checked yet.\n"
             "Membership 18 companies with figures have no description in their own words yet: A.\n\f"
             "Coverage\nCompanies, by count 76 of 222 companies: confirmed, with figures; the theme's core members only, the 24 adjacent participants with figures apart\n"
             "Each layer 76 core members + 24 adjacent participants = 100 with figures (adjacent layers: Labs, Hospitals); companies with figures: "
             "Implants 60 of 60 · Tools 16 of 16 · Labs 16 of 16 · Hospitals 8 of 8\n")
    got2 = DC.check_text(fixed)["counts"]
    assert got2["evidence state"] == 0 and got2["population mismatch"] == 0
    # more companies without words than the deck keeps on their official industry
    worse = fixed.replace("18 kept on", "10 kept on").replace("82 confirmed", "90 confirmed")
    assert DC.check_text(worse)["counts"]["evidence state"] == 2          # 90 + 18 above the 100 checked, and 18 without words above the 10 kept


def test_the_description_reads_move_on_past_the_largest_companies_once_those_are_described(monkeypatch):
    """Fails before: the candidates were cut to the largest PLACE_MAX (120) before the described ones were passed over, so once those had
    their words no company past them was read again (Biotech's 564 "not checked yet (no description of their own is kept)")."""
    out = {"value_chain": [{"layer": "Drug developers", "companies": [{"ticker": "AI1"}]},
                           {"layer": "Drug makers", "official": True, "basis": "industry",
                            "companies": [{"ticker": f"C{i:03d}", "cap": 1000.0 - i} for i in range(300)]}]}
    described = {f"C{i:03d}" for i in range(150)}
    monkeypatch.setattr(TR, "_has_description", lambda region, s: s in described)
    asked = []
    monkeypatch.setattr(TR, "evidence_reader", lambda region, names: (lambda syms: asked.extend(syms) or [{}]))
    got = TR.describe_unplaced("US", out, {}, None)
    assert got == [f"C{i:03d}" for i in range(150, 150 + TR.PLACE_READS)] and asked == got
