"""Release 27, lane r27-class (the owner's outside review of the eight live R26 decks): each company has one primary revenue model, secondary
tags and a confidence, stored with the map from the same batched answer; a layer names its diversified members ("3 of the 9 also earn from
..."); a company whose model is unknown or of low confidence is listed in its layer but left out of its figures and rankings (one line says how
many and why); more of the stored text (the company page's business read, the earning sentences of a long description) reaches the model's
question; a split never leaves a one-company layer; the model families keep comparable businesses apart in every sector (IT hardware, software,
platforms, BPO and projects; contract makers and product companies; OEMs and components; insurers by type). Generic: synthetic themes only,
India and the US; no name or figure tuned to a real company."""
import copy
import json

import pytest

from app import deck
from app.intel import ai as A
from app.intel import theme_base as B
from app.intel import theme_check as C
from app.intel import theme_data as D
from tests.synth_structures_r27class import NEW, banks_in, structures
from tests.test_export import texts
from tests.test_r18_deck import deck_of
from tests.test_r20_deck import test_every_rule_holds_on_every_synthetic_theme as every_rule
from tests.test_r25_class import co


def split(theme: dict) -> tuple:
    t = copy.deepcopy(theme)
    vc = B.by_model(t["map"]["value_chain"], t["models"], t["map"]["sector"], tags=t["tags"], confidence=t["confidence"])
    return t, vc


def layer_of(vc, sym):
    return next(v for v in vc if sym in [c["ticker"] for c in v["companies"]])


# ---------- 5. comparable segments, generic by sector; every deck rule on the new structures ----------
@pytest.mark.parametrize("name,theme", list(structures()), ids=[n for n, _ in structures()])
def test_each_sector_splits_comparable_businesses_apart_and_every_deck_rule_holds(name, theme):
    t, vc = split(theme)
    models = t["models"]
    # one family a layer, never a one-company layer made by the split
    for v in vc:
        # lane d1 (updated on purpose): a company the map named in the layer, of a way of earning no layer has, stays there listed as
        # "other business" (model_out), out of the layer's figures (R43), so the layer's figures stay of one family
        fams = {C.model_family(models.get(c["ticker"])) for c in v["companies"] if t["confidence"].get(c["ticker"]) != "low"
                and c.get("model_out") != "other"} - {""}
        assert len(fams) <= 1, (v["layer"], fams)
        if not v.get("official"):
            assert len(v["companies"]) != 1 or not v.get("by_model"), v["layer"]
    # the models that must stay apart never share a layer
    for a, b in t["apart"]:
        for v in vc:
            ids = {models.get(c["ticker"]) for c in v["companies"]}
            assert not (a in ids and b in ids) or v.get("official"), (v["layer"], a, b)
    # every company carries its model, tags and confidence for the checks
    for v in vc:
        for c in v["companies"]:
            assert {"model", "model_tags", "model_confidence"} <= set(c), c["ticker"]
    m = {**t["map"], "value_chain": vc}
    view, slides = deck_of(t["region"], m, t["facts"])
    every_rule(name, view, slides)
    tx = texts(deck.with_held(slides))          # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    assert "In common: they earn mainly from" in tx
    assert "Hotels, travel and consumer services" not in tx
    # the theme data carries each company's model for the quality gate
    rows = [r for x in view.get("layers") or [] for r in x.get("companies") or []]
    assert rows and all("model" in r and "model_confidence" in r and "model_tags" in r for r in rows)


def test_the_new_structures_are_the_ones_the_brief_names():
    assert set(NEW) == {"chemicals (IN)", "real estate (IN)", "telecom (IN)", "telecom (US)", "consumer retail (US)", "utilities and power (IN)",
                        "metals and mining (IN)"}


# ---------- 1. primary model, tags and confidence; the layer names its diversified members ----------
def test_a_layer_names_how_many_of_its_companies_also_earn_another_way():
    t, vc = split(dict(structures())["auto (IN)"])
    oem = layer_of(vc, "OEM0")
    assert oem["model"]["id"] == "manufacturing" and oem["model"]["also"] == [{"id": "lending", "n": 2}]
    assert oem["model"]["line"] == "They earn mainly from making and selling finished products of their own. 2 of the 4 also earn from interest on loans they make."
    assert layer_of(vc, "CMP0") is not oem and layer_of(vc, "CMP0")["model"]["id"] == "components"
    view, slides = deck_of(t["region"], {**t["map"], "value_chain": vc}, t["facts"])
    assert "In common: they earn mainly from making and selling finished products of their own. 2 of the 4 also earn from interest on loans" in texts(deck.with_held(slides))  # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    # a tag of the layer's own family isn't news: pharma brands that also make for others are named, contract makers stay apart
    t, vc = split(dict(structures())["pharma (IN)"])
    brands = layer_of(vc, "FRM0")
    assert "2 of the 4 also earn from making products to other companies' designs and orders." in brands["model"]["line"]
    assert layer_of(vc, "CDM0") is not brands


def test_place_in_layers_reads_primary_model_tags_and_confidence():
    def ask(system, text):
        return {"place": [], "rename": [], "extra": [], "models": {
            "A1": {"model": "manufacturing", "also": ["lending", "made-up", "manufacturing"], "confidence": "High"},
            "A2": "software",                                            # the R25 form still reads
            "A3": {"model": "unknown", "also": ["lending"], "confidence": "high"},
            "ZZ": {"model": "software"}}}                               # not asked about
    got = C.place_in_layers([{"layer": "L", "companies": [{"ticker": "A1", "name": "a"}, {"ticker": "A2", "name": "b"}, {"ticker": "A3", "name": "c"}]}],
                            [], ask, "Autos")
    assert got["models"] == {"A1": "manufacturing", "A2": "software"}
    assert got["tags"] == {"A1": ["lending"]} and got["confidence"] == {"A1": "high"}
    lst = C.place_in_layers([{"layer": "L", "companies": [{"ticker": "A1", "name": "a"}]}], [],
                            lambda s, t: {"models": [{"symbol": "A1", "model": "lending", "also": [], "confidence": "low"}]}, "Banks")
    assert lst["models"] == {"A1": "lending"} and lst["confidence"] == {"A1": "low"}
    assert '"also"' in C.PLACE_SYSTEM2 and '"confidence"' in C.PLACE_SYSTEM2


@pytest.mark.parametrize("model,evidence,said,level", [
    ("software", "Industry: Software Products. Sells subscriptions to its own software.", "", "high"),
    ("software", "Industry: Software Products. Helps firms grow.", "", "medium"),
    ("software", "Industry: Banks. Helps firms grow.", "", "low"),
    ("software", "Industry: Software Products. Sells subscriptions to its own software.", "medium", "medium"),       # never above what the AI said
    ("software", "Industry: Banks. Helps firms grow.", "high", "low"),                                                  # never above the evidence
    ("lending", "Industry: Private Sector Bank. Serves households.", "", "medium"),
    ("unknown", "anything", "high", ""),
])
def test_confidence_is_how_directly_the_evidence_states_the_model(model, evidence, said, level):
    assert C.model_confidence(model, evidence, said) == level


def test_tags_need_words_of_their_kind_and_are_never_the_primary():
    ev = "Industry: Cars. Makes cars under its brands; its financing arm lends to buyers."
    assert C.model_tags(["lending", "manufacturing", "platform", "lending", "x"], "manufacturing", ev) == ["lending"]
    assert C.model_tags("lending", "manufacturing", ev) == [] and C.model_tags(None, "manufacturing", ev) == []


def calls_ai(calls, said=None):
    """A placement answer that gives each company the model, tags and confidence its words show."""
    signs = [("contact centre", "bpo"), ("back-office", "bpo"), ("subscription", "software"), ("project", "project_services"),
             ("consult", "project_services"), ("makes", "manufacturing"), ("lends", "lending")]

    def ask(system, text):
        if system == C.NAMES_SYSTEM:
            calls.append(("names", None))
            return {"rename": []}
        if system == C.MODEL_SYSTEM:
            body = json.loads(text.split("EVIDENCE:\n", 1)[1])
            calls.append(("again", body))
            return {"models": {c["symbol"]: next((m for k, m in signs if k in c["evidence"].lower()), "unknown") for c in body["companies"]}}
        body = json.loads(text.split("COMPANIES:\n", 1)[1])
        calls.append(("place", body))
        models = {}
        words = {mem.split(" · ", 1)[0]: mem.split(" · ", 1)[1] for lay in body["layers"].values() for mem in lay["members"]}
        words.update({c["symbol"]: f"{c['description']} {c.get('evidence') or ''}" for c in body["companies"]})
        for sym, w in words.items():
            md = next((m for k, m in signs if k in w.lower()), "unknown")
            models[sym] = {"model": md, "also": ["lending"] if "financ" in w.lower() else [], "confidence": (said or {}).get(sym, "high")}
        models.update({s: {"model": m, "also": [], "confidence": "high"} for s, m in ((said or {}).get("override") or {}).items()})
        return {"place": [{"symbol": c["symbol"], "layer": "L0"} for c in body["companies"]], "rename": [], "extra": [], "models": models}
    return ask


def autos_map():
    oem = [co(f"OM{i}", f"Carmake {i} Ltd", "makes cars under its brands; its financing arm lends to buyers", "Passenger Cars & Utility Vehicles", cap=90000 - i)
           for i in range(3)]
    return {"sector": "Autos", "summary": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
            "value_chain": [{"layer": "Vehicle makers", "description": "Cars.", "companies": oem},
                            {"layer": "Passenger Cars & Utility Vehicles", "official": True, "basis": "industry", "description": "",
                             "companies": [{"ticker": "OM9", "name": "Carmake 9 Ltd", "industry": "Passenger Cars & Utility Vehicles", "cap": 100,
                                            "base": True, "basis": "industry"}]}]}


def test_tags_and_confidence_are_stored_once_with_the_map_and_not_asked_again():
    calls = []
    about = {"OM9": "Carmake 9 makes cars under its brands."}
    out, got = B.place_rest(copy.deepcopy(autos_map()), "Autos", about.get, ask=calls_ai(calls))
    assert [k for k, _ in calls if k != "names"] == ["place"]                          # one batched answer, as before (names: R26's kept check)
    assert got["model_tags"] == {f"OM{i}": ["lending"] for i in range(3)}
    assert got["model_confidence"]["OM0"] == "high" and got["models"]["OM9"] == "manufacturing"
    lay = next(v for v in out["value_chain"] if v["layer"] == "Vehicle makers")
    assert "3 of the 4 also earn from interest on loans they make." in lay["model"]["line"]
    again, got2 = B.place_rest(copy.deepcopy(autos_map()), "Autos", about.get, ask=lambda s, t: pytest.fail("asked again"), kept=got)
    assert got2 == got and [v["model"] for v in again["value_chain"] if "model" in v] == [v["model"] for v in out["value_chain"] if "model" in v]


# ---------- 2. unknown or low confidence: listed, left out of the layer's figures and rankings ----------
def test_unknown_and_low_confidence_companies_are_listed_but_left_out_of_the_layer_figures():
    t, vc = split(banks_in())
    lay = layer_of(vc, "LND0")
    assert {c["ticker"] for c in lay["companies"]} >= {"LOW0", "UNK0"}                   # listed in their layer
    out = {c["ticker"] for c in lay["companies"] if c.get("model_out")}
    # lane d1 (updated on purpose, R43): UNK0 has no description of its own and the layer's own official industry, held by no other layer: it
    # is in the layer's figures on its industry ("on_industry"); LOW0, whose own words show how it earns only weakly, stays out
    assert out == {"LOW0"}
    assert lay["model"]["line"] == ("They earn mainly from interest on loans they make. 1 of 7 is listed but left out of this layer's figures and "
                                    "rankings, as its evidence shows how it earns only weakly.")
    low = next(c for c in lay["companies"] if c["ticker"] == "LOW0")
    assert low["model"] == "lending" and low["model_confidence"] == "low"
    unk = next(c for c in lay["companies"] if c["ticker"] == "UNK0")
    assert unk["model"] == "lending" and unk["model_confidence"] == "low" and unk["on_industry"]
    view, slides = deck_of(t["region"], {**t["map"], "value_chain": vc}, t["facts"])
    block = next(x for x in view["layers"] if x["layer"] == lay["layer"])
    assert block["n"] == 6 and block["listed"] == 7 and block["model_out"] == ["LOW0"]
    assert all(r.get("model_out") for r in block["companies"] if r["symbol"] in ("LOW0",))
    # the layer's median is the five lenders' and UNK0's, never LOW0's
    six = [r for r in block["companies"] if r["symbol"].startswith("LND") or r["symbol"] == "UNK0"]
    assert block["revenue"] == sum(r["revenue"] for r in six if r.get("revenue"))
    assert all(st is None or st["n"] <= 6 for st in block["stats"].values())
    page = next(s for s in slides if s.title.startswith("Layer ") and lay["layer"] in s.title)
    cells = [str(r[0] if not isinstance(r[0], dict) else r[0].get("text")) for b in page.blocks if b["kind"] == "table" for r in b["rows"]]
    # the lenders in the figures fill the page's rows first; a "(left out)" row comes after them, with its note (lane d1, updated on purpose:
    # the page now shows at least 5 rows and room for them all, so LOW0's row and note are on it)
    shown_out = [x for x in cells if x.endswith("(insufficient evidence)")]          # (updated on purpose, ex49: the mark is the reason's kind)
    assert "Lendwell 0 Ltd" in cells and all(cells.index(x) > cells.index("Lendwell 0 Ltd") for x in shown_out)
    assert bool(shown_out) == ("(insufficient evidence):" in deck.page_said(deck.with_held(slides), page.title))          # deck89 (changed on purpose): its notes in the appendix · deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    assert D.model_fields({"companies": [{"ticker": "X", "model": "lending", "model_tags": [], "model_confidence": "low", "model_out": True}]}, "X") == \
        {"model": "lending", "model_tags": [], "model_confidence": "low", "model_out": True}
    assert D.model_fields({"companies": [{"ticker": "X"}]}, "X") == {}
    for b in page.blocks:
        if b["kind"] == "hbars":
            # rel160 (changed on purpose, deck181 RC4: the market value chart draws every listed company, one left out of the figures in grey,
            # said with the chart; Quietfin, in the figures on its industry, as any other)
            for c, col in zip(b["cats"], b["colors"]):
                assert (col == deck.MUTED) == ("Vaguebank" in c), c
            assert not any("Vaguebank" in c for c in b["cats"]) or "A grey bar" in b["how"]
    assert "left out of this layer's figures and rankings" in texts(deck.with_held(slides))          # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    every_rule("banks with unsure models (IN)", view, slides)


def test_a_left_out_company_shown_on_the_layer_page_is_marked_with_its_note():
    from tests.synth_structures_r27class import build
    # changed on purpose, rel106 merging deck105 (LIVE20A-017): a layer named like its theme is no layer, so the theme is "Bank lending", the layer "Lenders"
    t = build("IN", "Bank lending", [
        ("Lenders", "Lend.", [(f"L{i}", f"Loanco {i} Ltd", "a bank that lends", "Private Sector Bank", "lending", (), "high") for i in range(3)]
         + [("LW", "Vaguefin Ltd", "a group", "Private Sector Bank", "lending", (), "low")]),
        ("Fund managers", "Fees.", [(f"F{i}", f"Fundco {i} Ltd", "manages funds for fees", "Asset Management Company", "asset_management", (), "high")
                                    for i in range(3)])], [])
    _, vc = split(t)
    view, slides = deck_of("IN", {**t["map"], "value_chain": vc}, t["facts"])
    page = next(s for s in slides if s.title.startswith("Layer ") and "Lenders" in s.title)
    cells = [str(r[0] if not isinstance(r[0], dict) else r[0].get("text")) for b in page.blocks if b["kind"] == "table" for r in b["rows"]]
    # (updated on purpose, ex49: the mark is the reason's kind, its note says what evidence is missing)
    assert "Vaguefin Ltd (insufficient evidence)" in cells and cells.index("Vaguefin Ltd (insufficient evidence)") == 3          # after the three counted
    assert "(insufficient evidence): Vaguefin Ltd: its evidence shows how it earns only weakly" in deck.page_said(deck.with_held(slides), page.title)          # deck89 (changed on purpose) · deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    assert "1 of 4 is listed but left out of this layer's figures and rankings, as its evidence shows how it earns only weakly." in texts(deck.with_held(slides))   # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    every_rule("lenders, one left out (IN)", view, slides)


def test_a_low_confidence_model_moves_no_company():
    _, vc = split({**banks_in(), "models": {**banks_in()["models"], "LOW0": "asset_management"}})
    assert layer_of(vc, "LOW0") is layer_of(vc, "LND0")                                  # stays where it was placed


# ---------- 3. more of the stored text reaches the model's question ----------
def it_small_companies():
    """India, the IT services shape: two named layers and 51 base companies of the exchange's industry the map didn't place. 14 describe how they
    earn at the start; 15 only past the start of a long description; 12 have no description but a stored business read; 4 state it in so
    many words the AI leaves unknown ("staff augmentation"); 6 have nothing."""
    out = [co(f"OS{i}", f"Outsource {i} Ltd", "runs back offices for banks as a contact centre and back-office provider", cap=900000 - i) for i in range(4)]
    proj = [co(f"PN{i}", f"Named {i} Ltd", "delivers digital projects and consulting for clients", cap=80000 - i) for i in range(4)]
    base = [{"ticker": f"B{i:02d}", "name": f"Base {i} Ltd", "industry": "IT - Software", "cap": 50000 - i * 500, "base": True,
             "basis": "industry", "verified": False} for i in range(51)]
    m = {"sector": "IT services", "summary": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "value_chain": [{"layer": "Outsourcing and back offices", "description": "Run clients' processes.", "companies": out},
                         {"layer": "Digital projects", "description": "Project work.", "companies": proj},
                         {"layer": "IT - Software", "official": True, "basis": "industry", "description": "", "companies": base}]}
    fluff = ("The company was promoted by first-generation engineers and has grown steadily over three decades. It has won several awards for "
             "quality and is ISO certified. Its head office is in Pune and it has offices in four cities. ")
    about, kept = {}, {}
    for i in range(51):
        s = f"B{i:02d}"
        if i < 14:
            about[s] = "The company delivers IT projects and consulting to clients in banking and retail."
        elif i < 29:
            about[s] = fluff + "Its revenue comes from subscriptions to its own payroll software sold to mid-sized firms."
        elif i < 41:
            kept[s] = {"business": C.business_text({"summary": "Earns fees from IT projects delivered for clients.", "segments": [], "customers": "Banks"})}
        elif i < 45:
            about[s] = "The company provides staff augmentation to technology firms."
    return m, about, kept


def known_share(monkeypatch, r26: bool) -> tuple[int, dict]:
    m, about, kept = it_small_companies()
    if r26:      # R26's evidence: no business read, no earning sentences past the description's start, no model from stated words
        monkeypatch.setattr(C, "earning_lines", lambda *a, **k: "")
        monkeypatch.setattr(C, "model_from_words", lambda ev: "")
        monkeypatch.setattr(C, "stated_model", lambda ev: "")          # R37: the stated-words rule reads model_from_words' words itself (updated on purpose)
        kept = {}
    out, got = B.place_rest(copy.deepcopy(m), "IT services", about.get, ask=calls_ai([]), facts_of=lambda s: kept.get(s) or {})
    monkeypatch.undo()
    base = [f"B{i:02d}" for i in range(51)]
    return sum(1 for s in base if s in got["models"]), {"out": out, "got": got}


def test_more_stored_text_gives_more_small_companies_a_model(monkeypatch, capsys):
    before, _ = known_share(monkeypatch, r26=True)
    after, run = known_share(monkeypatch, r26=False)
    assert before == 14 and after == 45, (before, after)
    got = run["got"]
    assert got["models"]["B20"] == "software" and got["model_confidence"]["B20"] == "high"           # the sentence past the start
    assert got["models"]["B30"] == "project_services"                                                # the business read
    assert got["models"]["B42"] == "project_services" and got["model_confidence"]["B42"] == "medium"  # stated in so many words
    assert "B48" not in got["models"]
    with capsys.disabled():
        print(f"\nIT services, 51 small companies: known model before (R26 evidence) {before} of 51 ({before / 51:.0%}); "
              f"after (R27) {after} of 51 ({after / 51:.0%})")


def test_evidence_carries_the_business_read_and_the_earning_sentence():
    long = "Founded long ago by engineers with a vision. " * 8 + "Its revenue comes from licence fees on its own banking software."
    ev = C.model_evidence("IT - Software", long, business=C.business_text({"summary": "Sells core banking software.", "segments": [
        {"name": "Products", "what": "licences"}], "customers": "Banks"}))
    assert ev.startswith("Industry: IT - Software. Business: Sells core banking software. Products: licences. Customers: Banks.")
    assert "licence fees on its own banking software" in ev and len(ev) <= 420
    assert C.business_text(None) == "" and C.business_text({}) == ""
    assert C.model_evidence("x", "", earns="Its revenue comes from rent on its malls.") == "Industry: x. Its revenue comes from rent on its malls."
    assert C.model_from_words("Industry: IT. A CDMO serving innovators.") == "contract_manufacturing"
    assert C.model_from_words("Industry: Fabless chips. Sells products.") == ""                     # the industry alone is not its own words
    # R32 (updated on purpose): own words that it designs chips, with no fab of its own, now state fabless (theme_check.chip_designer)
    assert C.model_from_words("Industry: Fabless chips. Designs chips.") == "fabless"
    assert C.model_from_words("A fabless company and a CDMO.") == ""                               # two models: none


def test_the_facts_reader_adds_the_stored_business_read(monkeypatch):
    from app import db, deepdive
    from app.intel import theme_routes as T
    monkeypatch.setattr(deepdive, "stored", lambda s: {"business": {"summary": "Runs contact centres for telecom firms.",
                                                                   "segments": [{"name": "Voice", "what": "customer care"}]}})
    monkeypatch.setattr(T, "own_filings", lambda r, s: "")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    f = T._facts_reader("IN")("XYZ")
    assert f["segments"] == ["Voice"] and f["business"] == "Runs contact centres for telecom firms. Voice: customer care."


# ---------- 4. no one-company layer; a label its evidence supports ----------
def it_with_a_visa_firm():
    proj = [co(f"PJ{i}", f"Projectly {i} Ltd", "delivers IT projects and consulting for clients", cap=90000 - i) for i in range(4)]
    mgd = [co(f"MG{i}", f"Runwell {i} Ltd", "runs clients' IT systems under managed services contracts", cap=50000 - i) for i in range(3)]
    visa = co("VIS", "Visaline Ltd", "runs visa and passport application centres and back-office processing for governments", cap=40000)
    return {"sector": "IT services", "summary": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
            "value_chain": [{"layer": "IT projects", "description": "Projects.", "companies": proj + [visa]},
                            {"layer": "Managed IT services", "description": "Run systems.", "companies": mgd}]}


def test_a_lone_company_never_gets_its_own_layer_and_a_consumer_label_needs_consumer_words():
    calls = []
    m = it_with_a_visa_firm()
    out, got = B.place_rest(copy.deepcopy(m), "IT services", lambda s: None,
                            ask=calls_ai(calls, said={"override": {"VIS": "consumer_services", "PJ0": "project_services"}}))
    assert not C.model_supported("consumer_services", "Industry: IT. Runs visa and passport application centres for governments.")
    assert C.model_supported("consumer_services", "Runs hotels and resorts.")
    assert got["models"]["VIS"] == "bpo"                                   # asked again with its evidence: back-office work for governments
    names = [v["layer"] for v in out["value_chain"]]
    assert "Hotels, travel and consumer services" not in names
    assert not any(len(v["companies"]) == 1 and not v.get("official") for v in out["value_chain"]), names
    home = next(v for v in out["value_chain"] if "VIS" in [c["ticker"] for c in v["companies"]])
    # (lane d1: R43 keeps such a company in its map layer only when its own words say what the layer's name says; a visa centre's don't)
    assert home.get("basis") == "rest" and home["layer"] == "Other IT service companies"


def test_a_lone_company_joins_the_largest_layer_of_its_family_when_there_is_one():
    proj = [co(f"PJ{i}", f"P {i}", "projects", cap=100 - i) for i in range(4)]
    mgd = [co(f"MG{i}", f"M {i}", "managed", cap=50 - i) for i in range(3)]
    soft = [co("SW0", "S 0", "software", cap=10), co("MGX", "M x", "managed", cap=9)]
    vc = [{"layer": "Projects", "companies": proj}, {"layer": "Managed", "companies": mgd}, {"layer": "Products", "companies": soft}]
    models = {**{c["ticker"]: "project_services" for c in proj}, **{c["ticker"]: "managed_services" for c in mgd}, "SW0": "software",
              "MGX": "managed_services"}
    out = B.by_model(vc, models, "IT")
    # "Products" keeps its software firm alone after the managed firm moves: SW0 has no layer of its family, so it goes to "Other"
    assert [v["layer"] for v in out] == ["Projects", "Managed", "Products", "Other IT companies"]
    assert out[2]["companies"] == [] and [c["ticker"] for c in out[3]["companies"]] == ["SW0"]
    assert out[1]["model"]["family"] == "services" and "MGX" in [c["ticker"] for c in out[0]["companies"] + out[1]["companies"]]


# ---------- RULES, prompts ----------
def test_rules_bumped_map_prompt_unchanged_and_new_segments_have_needs():
    assert B.RULES == 87 and A.MAP_V == 23          # (changed on purpose, p0ac, 12 Dec: rules 87); (changed on purpose, depth184, 11 Dec: rules 86); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: rules 85); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); e89 (the owner's Alcoholic beverages deck, 25 Nov): RULES 80, PLACE_CARRY[80] = 79, EARLIER_MAX 35, dive text 52 (changed on purpose, e89); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): RULES 70, PLACE_CARRY[70] = 69, EARLIER_MAX 25, deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); r571 (R57.1): RULES 57, PLACE_CARRY[57] = 56 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); cl48 (R48): RULES 47, PLACE_CARRY[47] = 46, deck 58, dive text 18, primary-business validation and the coverage control (updated on purpose); cv47 (R47): RULES 46, PLACE_CARRY[46] = 45, filing titles are no words of a company's own, the AI's industry pick kept across rules changes (PICK_RULES); deck and dive text unchanged (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text stays 16), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose); lane s2-exact bumped RULES: exact replays of the live placement (updated on purpose); lane s1-fit bumped RULES: the split places by fit (updated on purpose); lane r2 bumped RULES: models stated by companies' own words, layers by kind of business (updated on purpose); lane r1 bumped RULES: foundry vs IDM, platform vs retail, off-industry companies (updated on purpose); q1 bumped RULES: telecom operators (updated on purpose); lane n2 bumped RULES: low-confidence models read again (updated on purpose); lane m1 bumped RULES: the materials rule and the merge rule reach kept checks (updated on purpose); R33 bumped RULES (updated on purpose); R31 bumped RULES: models made exact by the R31 boundaries, layers merged (updated on purpose)
    for new in ("bpo", "components", "fabless", "life_insurance", "general_insurance", "reinsurance", "property_development"):
        assert new in C.MODELS and new in C.MODEL_NEEDS and new in C.PLACE_SYSTEM2
    assert C.model_family("contract_manufacturing") != C.model_family("manufacturing") == C.model_family("fabless")
    assert C.model_family("components") != C.model_family("manufacturing")
    assert C.model_family("bpo") != C.model_family("project_services") == C.model_family("managed_services")
    assert len({C.model_family(x) for x in ("life_insurance", "general_insurance", "reinsurance", "underwriting")}) == 4
    assert set(C.MODEL_NEEDS) <= set(C.MODELS) and set(C.MODEL_WORDS) <= set(C.MODELS) and set(C.MODEL_SAYS) <= set(C.MODELS)
