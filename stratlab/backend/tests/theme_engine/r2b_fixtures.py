"""Release 2 builder B: the models the narrative, insight and document tests run on.

- golden(slug): a golden theme's model offline: its membership as the engine makes it (pipeline.membership_for, through tools.golden), and
  each member's figures as production reads them, from the admin capture's stored page facts (page_figures; f4), or, in a public capture
  (no page facts), from the capture's dive rows (figures/rows.figures_of: the validated v1 rows), its tailwinds and risks from the map; the companies' stored words from the capture (golden.GoldenSource.about).
- synthetic(): every synthetic theme (tests/synthetic_themes_r27) through pipeline.run, then given what the synthetic pages lack (eight
  quarters, a shareholding, dated events, tailwinds and risks) and rebuilt with model/build, so every section has data.
- PRIMER: an industry primer answer in the AI's shape, with a flow that does not touch the centre, an ended scheme and products."""
from __future__ import annotations

from datetime import date
from functools import lru_cache

from app.theme_engine.contracts import Claims, Close, CompanyFigures, Event, Holding, Quarter
from app.theme_engine.figures import rows
from app.theme_engine.model.build import build_model

WHEN = "2026-12-11T00:00:00+00:00"


class _Unread:
    """A capture's readers with its business-update rows hidden (golden(..., business=False))."""

    def __init__(self, src):
        self._src = src

    def __getattr__(self, name):
        if name == "business":
            raise AttributeError(name)
        return getattr(self._src, name)


@lru_cache(maxsize=None)
def golden(slug: str, business: bool = True):
    """The golden theme's model and its companies' words. vet: its stored business-update rows are read as production reads them
    (`business=False`: the build before they are, the base the reader and plan-gate tests add them to)."""
    from tools import golden as G
    d = G.inputs(slug)
    mem, comps = G.membership_of(d)
    figs = {}
    for layer in (d.get("dive") or {}).get("layers") or []:
        for r in layer.get("companies") or []:
            s = r.get("symbol")
            if not s or s in figs:
                continue
            parts = rows.figures_of(d["region"], s, r, None, "golden:" + slug)
            figs[s] = CompanyFigures(symbol=s, region=d["region"], piece_hash="golden:" + slug, fx=parts["fx"], figures=parts["figures"],
                                     lender=parts["lender"], insurer=parts["insurer"], us=parts["us"], history=parts["history"],
                                     close=Close(price=r.get("price"), date=str(r.get("price_at") or "")[:10] or None))
    src = G.GoldenSource(d) if business else _Unread(G.GoldenSource(d))
    figs.update(page_figures(d, mem, {}, src))
    # design round 2: the stored document reads, where the capture holds them; vet: and the business-update rows (production's readers)
    if callable(getattr(src, "documents", None)) or callable(getattr(src, "business", None)):
        from app.theme_engine import pipeline
        pipeline._sector_reads(d["region"], mem, {x.id: x.family for x in mem.layers}, comps, figs, src)
    m = d.get("map") or {}
    model = build_model(mem, comps, figs, WHEN, claims=Claims(tailwinds=list(m.get("tailwinds") or []), risks=list(m.get("risks") or [])))
    return model, {s: src.about(s) for s in model.companies}


def golden_primer(slug: str) -> dict | None:
    """The theme's stored primer as the admin capture holds it (design round 2: the guide's own sections are tested on the golden set where
    production stores one); None when it stores none."""
    from tools import golden as G
    p = (G.inputs(slug) or {}).get("primer")
    return p if isinstance(p, dict) and p else None


def page_figures(d: dict, mem, have: dict, src) -> dict:
    """f4 (lanes20: int163's "incomplete" verdicts, "151 of the 246 counted members have no revenue figure"): the figures of each member the
    engine keeps (not excluded, and not in `have`) read from the admin capture's stored page facts the way production reads them
    (pipeline.run: facts.read_piece on the page facts and the index row, then figures/company.company_figures with the layer's family, the
    stored sector figures and the stored words: the family bounds, F4's flags, the yearly history), so the golden verdicts are a live
    build's. golden() passes no `have`: every member with a stored page is read from it, as production reads it, and the dive's row stands
    in only for a member with no stored page in the capture. A public capture keeps no page facts, so it is as before."""
    from app.intel import sector_metrics
    from app.theme_engine.figures import company as fig_company
    from app.theme_engine.figures.facts import read_piece
    from app.theme_engine.figures.rows import row_of
    pf, idx, metrics = d.get("page_facts") or {}, d.get("index_rows") or {}, d.get("metrics") or {}
    if not pf:
        return {}
    region = d["region"]
    fam = {x.id: x.family for x in mem.layers}
    out = {}
    for x in mem.decisions:
        s = x.symbol
        if x.role == "excluded" or s in have or not pf.get(s):
            continue
        piece = read_piece(region, s, pf.get, idx.get)
        sector_piece = None
        r0 = row_of(region, s, piece.facts) if piece.facts else None
        if r0 and sector_metrics.family_of(region, r0):
            sector_piece = metrics.get(s)
        out[s] = fig_company.company_figures(region, s, piece, fam.get(x.layer_id or "", ""), sector_piece, src.about(s), idx.get(s))
    return out


def golden_slugs() -> list[str]:
    from tools import golden as G
    return [t["slug"] for t in G.themes()]


CLAIMS = {
    "tailwinds": [{"text": "Rising demand for the theme's products supports volumes.", "status": "general", "source": None},
                  {"text": "A production incentive scheme supports local manufacturing of components.", "status": "current",
                   "source": {"at": "2026-10-02", "outlet": "Business Standard", "headline": "Incentive scheme widened", "url": ""}},
                  {"text": "Longer warranties lift the value of each sale.", "status": "general", "source": None},
                  {"text": "Exports open new buyers abroad.", "status": "general", "source": None},
                  {"text": "Cheaper credit helps buyers.", "status": "general", "source": None},
                  {"text": "The FAME II scheme subsidises electric vehicles bought by consumers.", "status": "general", "source": None}],
    "risks": [{"text": "Input price swings squeeze margins when they cannot be passed on.", "status": "current",
               "source": {"at": "2026-11-20", "outlet": "LinkedIn", "headline": "A post", "url": "https://www.linkedin.com/x"}},
              {"text": "Imports compete on price.", "status": "general", "source": None}],
}


def _quarters(base: float) -> list[Quarter]:
    ends = ["2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
    season = [0.9, 1.3, 1.0, 0.8]
    return [Quarter(period_end=e, label=date.fromisoformat(e).strftime("%b %Y"), sales=round(base * season[i % 4] * (1 + i * 0.01), 2),
                    profit=round(base * 0.1, 2), state="ok") for i, e in enumerate(ends)]


@lru_cache(maxsize=None)
def synthetic():
    from app.intel import theme_data as D
    from app.theme_engine import pipeline, store
    from tests.synthetic_themes_r27 import THEMES
    from tests.test_theme1 import TODAY
    out = []
    for name, fn in THEMES:
        region, m, f, market = fn()
        src = D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk)
        v1 = D.build(region, m["sector"], m, src)
        b = pipeline.run(region, m["sector"], m, v1, src, f.get, None, store.Store(store.MemoryBackend()), built_at=WHEN)
        figs = {}
        for i, (s, cf) in enumerate(sorted(b.figures.items())):
            rev = cf.figures.get("revenue")
            base = (rev.value / 4) if rev is not None and rev.value else 100.0
            figs[s] = cf.model_copy(update={
                "quarters": _quarters(base),
                "shareholding": [Holding(period_end="2026-09-30", promoter=50.0 - i, fii=20.0 + i / 2, dii=15.5)],
                "events": [Event(kind="results_due", date="2026-12-20", text="Board meeting for the quarter's results"),
                           Event(kind="action", date="2026-12-05", text="Dividend of 5 a share")] if i % 3 == 0 else []})
        model = build_model(b.membership, b.companies, figs, WHEN, claims=Claims(**CLAIMS))
        out.append((name, model))
    return tuple(out)


_NOUNS = ("orders", "plants", "dealers", "contracts", "exports", "licences", "fleets", "stores", "projects", "clients", "networks", "patents",
          "brands", "routes", "hubs", "sites")


def primer_for(model) -> dict:
    """An AI answer for this model's layers: actors and flows by name (one flow between two actors neither of which is the centre), steps
    and products for each layer, a rule that ended, measures, costs, drivers, questions and a glossary."""
    parts = [x.def_.name for x in model.layers]
    return {
        "money_flow": {"actors": [{"name": "The companies", "role": "They make and sell the goods."},
                                  {"name": "Buyers", "role": "Households and firms that buy the goods."},
                                  {"name": "Suppliers", "role": "Firms that sell parts and materials."},
                                  {"name": "Lenders", "role": "Banks that lend to buyers and makers."},
                                  {"name": "Dealers", "role": "Shops that resell the goods."}],
                       "flows": [{"from": "Buyers", "to": "Dealers", "for": "goods"}, {"from": "Dealers", "to": "The companies", "for": "stock"},
                                 {"from": "The companies", "to": "Suppliers", "for": "parts"},
                                 {"from": "Lenders", "to": "Buyers", "for": "loans"},
                                 {"from": "Buyers", "to": "Lenders", "for": "interest"}]},
        # guide201 (changed on purpose, guide201: one generic chain repeated across parts is now left out): each part its own steps
        "parts": [{"part": p, "what": "They make and sell what the part is named for.",
                   "steps": [{"step": f"{v} {_NOUNS[i % len(_NOUNS)]}", "line": f"They {v.lower()} {_NOUNS[i % len(_NOUNS)]} of their own."}
                             for v in ("Win", "Run", "Grow")]} for i, p in enumerate(parts)],
        "products": [{"part": p, "product": "Finished goods", "line": "The goods the part is named for."} for p in parts],
        "segments": [{"name": "Domestic", "means": "Sales within the country."}, {"name": "Exports", "means": "Sales abroad."}],
        "kpis": [{"name": "Capacity use", "means": "How much of the plant's capacity is in use.", "worked_out": "Output over capacity."},
                 {"name": "Order book", "means": "Orders received and not yet delivered.", "worked_out": "Orders less deliveries."}],
        "costs": [{"cost": "Materials", "line": "The largest cost of a typical company."}, {"cost": "Staff", "line": "Wages and salaries."}],
        "drivers": [{"kind": "demand", "driver": "Household demand", "line": "Spending by households moves sales."},
                    {"kind": "input costs", "driver": "Metal prices", "line": "Metal prices move the cost of goods."}],
        "rules": [{"name": "Competition law", "line": "It governs mergers and pricing.", "in_force": "yes"},
                  {"name": "FAME II scheme", "line": "It subsidised electric vehicles.", "in_force": "yes"},
                  {"name": "An old export scheme", "line": "It paid exporters a rebate.", "in_force": "ended"},
                  {"name": "Standards bureau", "line": "It sets product standards.", "in_force": "yes"}],
        "questions": ["How much of its revenue comes from its largest buyer?", "How much of its capacity is in use?"],
        # (changed on purpose, guide201: the words to know are ten or more; fewer are asked for again and counted by the gate, D23)
        "glossary": [{"term": "Capacity", "means": "The most a plant can make."}, {"term": "Dealer", "means": "A shop that resells goods."}]
                    + [{"term": t, "means": f"An industry word: {t.lower()}."} for t in ("Order book", "Lead time", "Spares", "Warranty",
                                                                                       "Channel", "Tender", "Licence", "Royalty")],
    }
