"""Release 28 fixes (the owner's review of the live R27 decks), generic, on the synthetic sets:

  1. the four counts nest: with figures <= confirmed <= considered, every calculation's count <= with figures ("confirmed 59 (of 60 checked) ·
     with figures 60" counted an unconfirmed company among those with figures); the publication gate fails a deck whose counts don't nest
  2. a layer with one confirmed company has no page of its own: one row of the "Layers of two companies or fewer" page after the layer pages, in the value
     chain's order; it stays in the value chain's table
"""



def nest(c: dict) -> None:
    confirmed = c["confirmed"] if c["confirmed"] is not None else c["counted"]
    assert c["with_figures"] <= confirmed <= c["considered"], c
    assert all(k <= c["with_figures"] for _, k in c["each"]), c


# ---------- 2. one-company layers: one "Smaller layers" page ----------


# ---------- 3. the companies to place carry their own descriptions (bounded) ----------
def _place_map(n_rest=90):
    own = {"layer": "Engineering R&D services", "description": "", "companies": [{"ticker": "AI0", "name": "Named Co", "cap": 9e5}]}
    rest = {"layer": "IT - Software", "official": True, "basis": "industry",
            "companies": [{"ticker": f"SM{i:03d}", "name": f"Small {i}", "cap": 1000.0 * (n_rest - i)} for i in range(n_rest)]}
    return {"sector": "IT services", "value_chain": [own, rest]}


def test_the_companies_to_place_get_their_descriptions_read_once_largest_first_and_bounded(monkeypatch):
    from app.intel import theme_routes as TR
    stored = {"SM000", "SM002"}                                  # already kept: never read again
    asked = []
    monkeypatch.setattr(TR, "_has_description", lambda region, s: s in stored)
    monkeypatch.setattr(TR, "evidence_reader", lambda region, names: (lambda syms: asked.extend(syms) or ({}, set())))
    out = _place_map()
    got = TR.describe_unplaced("IN", out, {}, {"assign": {"SM001": {"layer": "Engineering R&D services", "by": "ai"}}})
    assert got == asked and len(got) == TR.PLACE_READS                                    # at most PLACE_READS a theme check
    assert got[:3] == ["SM003", "SM004", "SM005"]                                          # largest first; kept and placed ones skipped
    assert not {"SM000", "SM001", "SM002"} & set(got)
    # (updated on purpose, h56: with nothing to place, the map's companies still without a description are read, largest first, so each
    # is checked by its own words rather than its industry label; those already kept are never read again)
    none_to_place = TR.describe_unplaced("IN", {"value_chain": out["value_chain"][1:]}, {}, None)
    assert none_to_place[:3] == ["SM001", "SM003", "SM004"] and not {"SM000", "SM002"} & set(none_to_place)
    every = {"assign": {c["ticker"]: {"layer": "", "by": "words"} for c in out["value_chain"][1]["companies"]}}
    asked.clear()
    kept_all = TR.describe_unplaced("IN", out, {}, every)
    assert kept_all == asked and kept_all[:2] == ["AI0", "SM001"] and not {"SM000", "SM002"} & set(kept_all)     # a placement kept: by its labels' words


def test_a_description_looked_for_lately_and_not_found_is_not_read_again(monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app.intel import theme_routes as TR
    now = datetime.now(timezone.utc)
    rows = {"theme:evidence:IN:A": {"at": now.isoformat(), "about": "Makes software."},
            "theme:evidence:IN:B": {"at": now.isoformat(), "about": ""},
            "theme:evidence:IN:C": {"at": (now - timedelta(days=TR.NO_DESCRIPTION_DAYS + 1)).isoformat(), "about": ""}}
    monkeypatch.setattr(TR.db, "get_setting", lambda k: rows.get(k))
    monkeypatch.setattr(TR.db, "json_value", lambda v, d: v if v is not None else d)
    monkeypatch.setattr(TR, "EVIDENCE_CACHE", TR.TTLCache(max_items=10, max_bytes=10_000))      # nothing from an earlier test
    assert TR._has_description("IN", "A") and TR._has_description("IN", "B")
    assert not TR._has_description("IN", "C") and not TR._has_description("IN", "D")


def test_a_request_never_reads_descriptions_to_place_only_the_background_check_does(monkeypatch):
    from app.intel import theme_base as B
    from app.intel import theme_routes as TR
    calls = []
    monkeypatch.setattr(TR, "describe_unplaced", lambda *a, **k: calls.append(a) or [])
    # tx2 (R45, updated on purpose): place_rest also takes the previous live layers (`previous`)
    # p57 (R56, updated on purpose): place_rest also takes the published memory (`published`, every live placement)
    monkeypatch.setattr(B, "place_rest", lambda out, theme, about, ask=None, kept=None, facts_of=None, carried=False, previous=None, published=None, figures_of=None: (out, {}))  # r59 (updated on purpose): `figures_of` too, the placement always gets the stored-figures reader (theme_base.listed_out)
    m = {"sector": "IT services", "generated_at": 1.0}
    TR.placed("IN", "IT services", m, _place_map(), ask=None)
    assert calls == []
    TR.placed("IN", "IT services", m, _place_map(), ask=lambda *a: {})
    assert len(calls) == 1


def test_the_how_they_earn_line_counts_the_companies_the_page_shows():
    """R28: the live R27 IT deck said "shown for only 6 of these 46 companies" on a page of 6 companies; the line now counts what is shown."""
    from app.intel.theme_base import shown_model
    model = {"id": "project_services", "family": "services", "known": 6, "of": 46, "out": 40, "sparse": True,
             "line": "How they earn is shown for only 6 of these 46 companies, mainly fees; the other 40 are listed but left out."}
    rows = [{"symbol": f"S{i}", "model": "project_services", "model_tags": [], "model_confidence": "high"} for i in range(4)] + \
           [{"symbol": "U1", "model": "", "model_tags": [], "model_confidence": "", "model_out": True}]
    got = shown_model(model, rows)
    assert got["of"] == 5 and got["known"] == 4 and got["out"] == 1 and not got.get("sparse")
    assert "46" not in got["line"] and got["line"].startswith("They earn mainly from ") and "1 of 5 is listed but left out" in got["line"]
    same = shown_model({**model, "of": 5}, rows)
    assert same["line"] == model["line"]                  # counts already agree: unchanged
    none = shown_model(model, [{"symbol": "U", "model": "", "model_out": True}] * 3)
    assert none["sparse"] and none["line"].startswith("None of these 3 companies")
