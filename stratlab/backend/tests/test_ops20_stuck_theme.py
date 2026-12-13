"""ops20: a theme stuck on an old read (live 13 Dec: "theme re-check: IN non bank lender: stopped, failed the same way twice: its read is not
kept under today's rules"; the NBFC page served its 10 Dec read, BHEL counted as core).

The theme was kept as "non bank lender" (aliases: it and "non bank lender nbfc and housing finance") up to an older rules version; the
first read under the next rules was kept from its label's search, which matched no entry under those rules, so under a new name ("non bank
lender nbfc and housing finance") that carried none of the old name's aliases. From then on the old name found nothing under today's rules:
its page served the older read, and its re-check kept each new read under the other name, so it never became current."""
import json

import pytest

from app import computed
from app.intel import ai as A
from app.intel import routes as R
from app.intel import theme_base, theme_library, theme_recheck, theme_routes
from tests import world

LABEL = "Non-bank lenders (NBFCs and housing finance companies)"
OLD, NEW = "non bank lender", "non bank lender nbfc and housing finance"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    computed.reset_for_tests()
    theme_library._refreshing.clear()
    theme_recheck._asked.clear()
    yield built
    built["close"]()


def payload(sector=LABEL, at=5, who="BHEL"):
    co = {"ticker": who, "name": f"{who} Ltd", "what": f"{who} lends to companies", "verified": True}
    return {"sector": sector, "generated_at": at, "ai": None, "placements": {"checked": True, "placed": 1},
            "summary": "Lenders.", "value_chain": [{"layer": "Lenders", "companies": [co]}], "sub_themes": []}


def keep(q, p, **kw):
    assert theme_library.keep("IN", q, json.loads(json.dumps(p)), **kw)


def names() -> dict:
    """{name: [rules, ...]} of the library's IN entries."""
    out: dict = {}
    for e in computed.index(theme_library.KIND)["entries"].values():
        out.setdefault((e.get("meta") or {}).get("q"), []).append((e.get("meta") or {}).get("rules"))
    return out


def split(monkeypatch):
    """The live state: the theme kept as OLD under older rules, and its read under today's rules kept as NEW (as the old keep did)."""
    keep("non bank lenders", payload(at=5, who="BHEL"))
    assert names() == {OLD: [theme_base.RULES]} and NEW in theme_library.find("IN", OLD)["meta"]["aliases"]
    monkeypatch.setattr(theme_base, "RULES", theme_base.RULES + 1)
    keep(LABEL, payload(at=9, who="BAJFINANCE"), name=NEW)                # as the old keep named it from the label's search
    assert names() == {OLD: [theme_base.RULES - 1], NEW: [theme_base.RULES]}


def test_a_theme_renamed_under_new_rules_is_found_under_its_old_name(w, monkeypatch):
    split(monkeypatch)
    hit = theme_library.find("IN", OLD)
    assert hit["name"] == NEW                                            # failed before: None, so the page got the older read
    got = theme_library.stored("IN", OLD)
    assert got["name"] == NEW and got["payload"]["value_chain"][0]["companies"][0]["ticker"] == "BAJFINANCE"
    assert theme_library.older("IN", OLD) is None
    r, theme, m, _ = R.theme_map(theme_recheck.SYSTEM, "IN", OLD)
    assert m["_library"] == NEW and not m.get("_older")


def test_another_theme_sharing_an_alias_but_not_the_label_is_not_taken_for_it(w, monkeypatch):
    keep("non bank lenders", payload(at=5))
    monkeypatch.setattr(theme_base, "RULES", theme_base.RULES + 1)
    keep("housing finance", payload(sector="Housing finance companies", at=9), name=NEW)      # same alias text, another theme's label
    assert theme_library.find("IN", OLD) is None and theme_library.older("IN", OLD)["name"] == OLD


def test_a_read_kept_under_new_rules_keeps_the_name_its_search_had_under_the_older_ones(w, monkeypatch):
    keep("non bank lenders", payload(at=5))
    monkeypatch.setattr(theme_base, "RULES", theme_base.RULES + 1)
    keep(LABEL, payload(at=9, who="BAJFINANCE"))                         # the label's search, as the re-check's first query
    assert names() == {OLD: [theme_base.RULES - 1, theme_base.RULES]}    # failed before: a new theme NEW was made
    e = theme_library.find("IN", OLD)
    assert e["name"] == OLD and NEW in e["meta"]["aliases"] and OLD in e["meta"]["aliases"]


def test_the_recheck_keeps_a_themes_new_read_under_its_own_name_whatever_its_search_matches(w, monkeypatch):
    """A theme kept only under older rules whose stored search (its label's) now matches another theme: the rebuild keeps the read it works
    out under the theme's own name and goes on to its dive, the other theme untouched."""
    keep("ships", payload(sector="Ship yards", at=5))                                 # "ship", label "Ship yards"
    monkeypatch.setattr(theme_base, "RULES", theme_base.RULES + 1)
    keep("ship building", payload(sector="Shipbuilding", at=9), name="ship building")
    computed.touch(theme_library.KIND, theme_library.find("IN", "ship building")["id"], aliases=["ship building", "ship yard"])
    assert theme_library.stored("IN", "ship") is None and theme_library.find("IN", "Ship yards")["name"] == "ship building"
    monkeypatch.setattr(A, "peek", lambda kind, key: key == ("IN", "ship yards"))     # the AI map stored under the label's search only
    monkeypatch.setattr(R, "sector_payload", lambda *a, **k: payload(sector="Ship yards", at=11, who="COCHINSHIP"))
    monkeypatch.setattr(theme_routes, "checked", lambda r, t, m: m)
    monkeypatch.setattr(theme_routes, "with_descriptions", lambda r, m, *a: m)
    monkeypatch.setattr(theme_routes, "describe_quoted", lambda r, m: False)
    dived = []
    monkeypatch.setattr(theme_routes, "dive_of", lambda r, t, m, rebuild=False: dived.append(m["_library"]))
    theme_recheck.rebuild("IN", "ship")                  # failed before: kept under "ship building", NotDone("its read is not kept ...")
    assert dived == ["ship"] and theme_library.stored("IN", "ship")["payload"]["value_chain"][0]["companies"][0]["ticker"] == "COCHINSHIP"
    assert theme_library.stored("IN", "ship building")["payload"]["sector"] == "Shipbuilding"


def test_the_stuck_theme_is_current_once_its_renamed_read_has_its_dive(w, monkeypatch):
    split(monkeypatch)
    m = theme_routes.with_descriptions("IN", theme_routes.checked("IN", OLD, {**theme_library.stored("IN", OLD)["payload"], "_library": NEW}))
    computed.put(theme_library.DIVE, theme_routes.dive_key("IN", OLD, m), {"dive": {"sector": LABEL, "layers": []}, "pieces": {}},
                 label=LABEL, region="IN", meta={"q": NEW, "rules": theme_base.RULES})
    assert theme_recheck.current("IN", OLD) and theme_recheck.current("IN", NEW)
