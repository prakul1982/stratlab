"""Release 43: a theme's companies as a CSV is a download, so Basic and up (plans.py "theme_workbook", the theme's downloads), answered
by the server (GET /research/theme-dive/companies.csv) with a 402 for Free. Free still sees every company on the theme's page."""
import csv
import io

from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)

URL = "/research/theme-dive/companies.csv?q=AI%20data%20centers&region=US"


def test_free_gets_a_402_naming_basic_and_nothing_is_counted(api, monkeypatch):
    from app.intel import routes
    monkeypatch.setattr(routes, "public_facts", lambda region, sym: None)
    r = api.get(URL)
    assert r.status_code == 402
    d = r.json()["detail"]
    assert d["code"] == "upgrade_required" and "Basic" in d["message"] and "CSV" in d["message"]
    assert api.usage == []


def test_basic_gets_every_company_of_the_page_with_its_figures_and_no_deck_is_counted(api, monkeypatch):
    from app import main
    from app.intel import routes
    monkeypatch.setattr(routes, "public_facts", lambda region, sym: None)
    main.app.dependency_overrides[main.current_profile] = lambda: {"id": "u1", "_plan": "basic", "plan": "basic"}
    r = api.get(URL)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    disp = r.headers["content-disposition"]
    assert disp.startswith('attachment; filename="stratlab-theme-ai-data-centers-us-companies-') and disp.endswith('.csv"')
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0] == ["Company", "Symbol", "Layer", "Industry", "Market value ($ million)", rows[0][5], "EBITDA margin (%)", "Net margin (%)",
                       "ROCE (%)", "Year of the figures", "In the theme by", "What it does, in its own words", "Counted in the theme's figures"]      # (changed on purpose, R212)
    assert rows[0][5].startswith("Revenue (")
    assert len(rows) > 1 and all(len(x) == 13 and x[0] and x[1] and x[2] for x in rows[1:])
    assert not any(u.startswith("deck") for u in api.usage)


def test_a_cell_that_starts_like_a_formula_is_written_as_text():
    from app.intel import theme_routes
    m = {"sector": "T", "value_chain": [{"layer": "L", "companies": [{"ticker": "AAA", "name": "=HYPERLINK(1)", "base": True}]}], "sub_themes": []}
    rows = list(csv.reader(io.StringIO(theme_routes.companies_csv(m, {"layers": [], "subs": []}, "US").decode("utf-8-sig"))))
    assert rows[1][0] == "'=HYPERLINK(1)" and rows[1][10] == "Official industry"


def test_a_company_the_deck_counts_has_the_decks_part_and_figures():
    """R212 (the owner's Automotive downloads of 24 Dec disagreed with the deck): the served model's figures, id by id, and every company it counts."""
    from app.intel import theme_routes as TR
    from app.theme_engine.docs import refs
    from tests.theme_engine.r2b_fixtures import synthetic
    model = synthetic()[0][1]
    counted = {s: x for x in model.layers for s in x.members}
    first = next(iter(counted))
    m = {"sector": "T", "sub_themes": [], "value_chain": [{"layer": "An older part", "companies": [{"ticker": first, "name": "First"}, {"ticker": "ZZZ", "name": "Left out"}]}]}
    dive = {"layers": [{"layer": "An older part", "companies": [{"symbol": first, "name": "First", "revenue": 1.0, "ebitda": 1.0, "net": 1.0}]}]}
    rows = {x["Symbol"]: x for x in csv.DictReader(io.StringIO(TR.companies_csv(m, dive, model.header.region, model).decode("utf-8-sig")))}
    assert set(counted) <= set(rows) and rows["ZZZ"]["Counted in the theme's figures"] == "No"
    seen = 0
    for sym, x in counted.items():
        assert rows[sym]["Layer"] == x.def_.name and rows[sym]["Counted in the theme's figures"] == "Yes"
        for col, k in (("EBITDA margin (%)", "ebitda"), ("Net margin (%)", "net"), ("ROCE (%)", "roce")):
            fv = refs.company_figure(model, sym, k)
            if fv is not None and fv.usable():
                assert float(rows[sym][col]) == float(fv.value), (sym, k)
                seen += 1
            else:
                assert rows[sym][col] == "" or rows[sym][col].startswith("n."), (sym, k)
    assert seen > 5
