"""r2c: a small hand-made model and the three documents made from it (web, analysis, guide), for the parity, consistency and layout gates
and serve's v2 page. Documents are DocSpec JSON (the release 2 fields: headline_spans, columns, meta, counts, header), so they read the same
whether or not this checkout's contract has those fields yet.

`FakeRefs` stands in for docs/refs.py (builder B): resolve(model, ref) -> object with .value, display(model, ref) -> the printed string,
KeyError for an id the model does not hold. Its formats are the fixture's own (one decimal, "x" for a series point); the gates only compare
a document's text with whatever the resolver prints."""
from __future__ import annotations

import copy
from dataclasses import dataclass

from app.theme_engine.contracts import (Aggregate, Company, CompanyFigures, FigureValue, Header, LayerDef, MembershipDecision, ModelCompany,
                                        ModelLayer, Series, SeriesPoint, ThemeModel)


class UnknownRef(KeyError):
    pass


@dataclass
class R:
    value: object


class FakeRefs:
    UnknownRef = UnknownRef

    @staticmethod
    def resolve(model: ThemeModel, ref: str) -> R:
        if "@" in ref:
            sid, _, lab = ref.partition("@")
            s = model.series.get(sid)
            p = next((p for p in (s.points if s else []) if p.label == lab), None)
            if p is None:
                raise UnknownRef(ref)
            return R(p.value)
        if ref.startswith("co:"):
            _, sym, key = ref.split(":", 2)
            mc = model.companies.get(sym)
            if mc is None or mc.figures is None or key not in mc.figures.figures:
                raise UnknownRef(ref)
            return R(mc.figures.figures[key].value)
        if ref == "claims:tailwinds":
            return R(len(model.claims.tailwinds))
        if ref == "claims:risks":
            return R(len(model.claims.risks))
        base, _, part = ref.partition("#")
        a = model.aggregates.get(base)
        if a is None:
            raise UnknownRef(ref)
        return R(getattr(a, part) if part in ("n", "of") else a.value)

    @staticmethod
    def display(model: ThemeModel, ref: str) -> str:
        v = FakeRefs.resolve(model, ref).value
        if "@" in ref:
            return f"{v:.1f}x"
        if ref.endswith(("#n", "#of")) or ref.startswith("claims:"):
            return str(int(v))
        return f"{v:.1f}"


def _fig(key, v):
    return FigureValue(key=key, value=v, state="ok")


def model() -> ThemeModel:
    layers = [("rac", "Room AC makers", "durables", ["A", "B", "C"], ["G"]), ("comp", "AC components", "components", ["D", "E", "F"], [])]
    rev = {"A": 100.0, "B": 120.0, "C": 80.0, "D": 200.0, "E": 150.0, "F": 150.0, "G": 40.0}
    companies = {}
    for lid, _n, _f, mem, adj in layers:
        for s in mem + adj:
            companies[s] = ModelCompany(company=Company(symbol=s, region="IN", name=f"Company {s}"),
                                        decision=MembershipDecision(symbol=s, role="core" if s in mem else "adjacent", layer_id=lid,
                                                                    confidence="high"),
                                        figures=CompanyFigures(symbol=s, figures={"revenue": _fig("revenue", rev[s])}))
    aggs = [Aggregate(id="theme:ebitda:median", metric="ebitda", method="median", value=12.34, n=6, of=6, members=list("ABCDEF")),
            Aggregate(id="layer:rac:revenue:sum", metric="revenue", method="sum", value=300.0, n=3, of=3, members=list("ABC")),
            Aggregate(id="layer:comp:revenue:sum", metric="revenue", method="sum", value=500.0, n=3, of=3, members=list("DEF"))]
    series = Series(id="theme:pe:series", metric="pe", points=[SeriesPoint(label="Mar 2025", value=30.1), SeriesPoint(label="Mar 2026", value=38.2)])
    from app.theme_engine.contracts import Claims
    return ThemeModel(header=Header(theme_id="air-conditioners", region="IN", name="Air conditioners", engine_version="t",
                                    built_at="2026-12-11T00:00:00+00:00", prices_as_of="2026-12-11"),
                      layers=[ModelLayer(**{"def": LayerDef(id=lid, name=n, family=f, order=i)}, members=mem, adjacent=adj)
                              for i, (lid, n, f, mem, adj) in enumerate(layers)],
                      companies=companies, aggregates={a.id: a for a in aggs}, series={series.id: series},
                      claims=Claims(tailwinds=[{"text": "a"}, {"text": "b"}], risks=[{"text": "c"}]))


def cell(text, ref):
    return {"text": text, "ref": ref}


def _table(bid="rac-table"):
    return {"kind": "table", "id": bid, "title": "Room AC makers", "data_refs": ["layer:rac:revenue:sum"],
            "columns": [{"id": "name", "label": "Company"}, {"id": "rev", "label": "Revenue", "numeric": True}],
            "rows": [{"symbol": s, "name": {"text": f"Company {s}", "name": s}, "rev": cell(f"{v:.1f}", f"co:{s}:revenue")}
                     for s, v in (("A", 100.0), ("B", 120.0), ("C", 80.0))]}


def _chart(members=("A", "B", "C"), excluded=()):
    return {"kind": "share_bars", "id": "rac-share", "visual": True, "title": "Revenue share", "data_refs": ["layer:rac:revenue:sum"],
            "how_to_read": "Each bar is a company's share.",
            "rows": [{"name": f"Company {s}", "value": 1.0} for s in members],
            "meta": {"members": list(members), "excluded": list(excluded), "table": "rac-table",
                     "args": {"items": [{"name": f"Company {s}", "value": 10.0} for s in members]}}}


def web() -> dict:
    return {"kind": "web", "theme_id": "air-conditioners",
            "header": {"name": "Air conditioners", "prices_as_of": "11 Dec 2026"},
            "counts": {"members": 6, "layers": 2, "listed": 1, "tailwinds": 2, "risks": 1},
            "sections": [
                {"id": "cover", "kind": "cover", "title": "Air conditioners", "headline": "Median EBITDA margin 12.3; P/E at 38.2x",
                 "headline_spans": [{"text": "Median EBITDA margin "}, cell("12.3", "theme:ebitda:median"), {"text": "; P/E at "},
                                    cell("38.2x", "theme:pe:series@Mar 2026")],
                 "blocks": [{"kind": "tiles", "id": "cover-tiles", "visual": True,
                             "rows": [{"label": "EBITDA margin", "value": cell("12.3", "theme:ebitda:median"), "sub": "median of 6"},
                                      {"label": "Revenue, room AC", "value": cell("300.0", "layer:rac:revenue:sum")}]}]},
                {"id": "layer-rac", "kind": "layer", "title": "Room AC makers", "headline": "Room AC makers take 300.0",
                 "headline_spans": [{"text": "Room AC makers take "}, cell("300.0", "layer:rac:revenue:sum")],
                 "blocks": [_chart(), _table(), {"kind": "text", "id": "rac-text", "rows": [{"spans": [{"text": "Sold in summer, made in winter, since 2001."}]}]}]},
            ]}


def analysis() -> dict:
    d = copy.deepcopy(web())
    d["kind"] = "analysis"
    return d


def guide() -> dict:
    return {"kind": "guide", "theme_id": "air-conditioners", "header": {"name": "Air conditioners", "family": "components"},
            "counts": {"members": 6, "layers": 2},
            "sections": [{"id": "numbers", "kind": "numbers", "title": "Numbers that matter",
                          "headline_spans": [{"text": "Components take "}, cell("500.0", "layer:comp:revenue:sum")],
                          "blocks": [{"kind": "tiles", "id": "g-tiles", "visual": True,
                                      "rows": [{"label": "EBITDA margin", "value": cell("12.3", "theme:ebitda:median")}]}]}]}
