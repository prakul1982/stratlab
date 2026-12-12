"""Display-data fixtures for the r2a layout, visual and renderer tests (shaped like builder B's display rows)."""
from functools import partial

from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec
from app.theme_engine.layout.table import TableSpec
from app.theme_engine.viz import bars, flow, tiles

SHARES = [{"name": f"Company {i}", "value": round(30 - i * 1.3, 1)} for i in range(14)] + [{"name": "Quiet Ltd", "value": None}]
LAYERS = [{"name": "Makers", "median": 12.3, "lo": 4.1, "hi": 20.2, "n": 9}, {"name": "Parts", "median": 8.0, "lo": -2.5, "hi": 11.0, "n": 5},
          {"name": "Empty", "median": None}]
QUARTERS = [{"label": f"Q{i % 4 + 1} FY{24 + i // 4}", "value": 100 + 20 * (i % 4 == 3) + i * 3, "q": i % 4 + 1} for i in range(7)] + \
           [{"label": "Q4 FY25", "value": None, "q": 4}]
TILES = [{"label": "Revenue", "value": "₹ 1.24 lakh cr", "sub": "+12.3% a year", "series": [1, 1.1, 1.2, 1.24], "peer_median": 1.1},
         {"label": "EBITDA margin", "value": "18.2%", "series": [17, 18, 18.2], "peer_median": 15.0}, {"label": "Members", "value": "23"},
         {"label": "Net cash", "value": ""}]
CHAIN = [{"name": "Components", "text": "Compressors, coils"}, {"name": "Makers", "text": "Assemble units"},
         {"name": "Dealers", "text": "Sell and install"}, {"name": "Buyers"}, {"name": "", "text": "nameless"}]
ACTORS = [{"title": "AC makers"}, {"title": "Households"}, {"title": "Dealers"}, {"title": "Component makers"}, {"title": "Banks"}]
FLOWS = [{"a": 1, "b": 0, "text": "Buy units"}, {"a": 0, "b": 3, "text": "Buy parts"}, {"a": 0, "b": 2, "text": "Dealer margin"},
         {"a": 4, "b": 1, "text": "Consumer loans"}]

VISUALS = {
    "share_bars": partial(bars.share_bars, SHARES),
    "layer_bars": partial(bars.layer_bars, LAYERS),
    "seasonality": partial(bars.seasonality, QUARTERS),
    "kpi_tiles": partial(tiles.kpi_tiles, TILES),
    "value_chain": partial(flow.value_chain, CHAIN),
    "money_flow": partial(flow.money_flow, ACTORS, FLOWS),
}
DROPS = {"share_bars": ["Quiet Ltd"], "layer_bars": ["Empty"], "seasonality": ["Q4 FY25"], "kpi_tiles": ["Net cash"], "value_chain": ["nameless"],
         "money_flow": []}


def table(n: int, short: bool = False, name: str = "Company number {i} Limited") -> TableSpec:
    rows = [[name.format(i=i), f"{1000 + i * 37:,}", f"{10 + i * 0.37:.1f}%", f"{0.5 + i / 10:.1f}x"] for i in range(n)]
    sh = {r[0]: f"Co {i}" for i, r in enumerate(rows)} if short else {}
    return TableSpec(["Company", "Revenue ₹ cr", "EBITDA margin", "Debt/EBITDA"], rows, [False, True, True, True], short=sh)


def stress_sections(rows: int = 40) -> list[SectionSpec]:
    v = VISUALS
    return [
        SectionSpec("cover", "Air conditioners", "Twenty-three listed makers; margins steady.", [
            LayoutBlock("tiles", kind="tiles", priority=1, min_h=1.4, build=v["kpi_tiles"]),
            LayoutBlock("chain", min_h=2.2, ideal_h=3, build=v["value_chain"])]),
        SectionSpec("share", "Who sells most", "The top eight hold most sales.", [
            LayoutBlock("share", priority=1, span="wide", min_h=3, ideal_h=4, build=v["share_bars"]),
            LayoutBlock("layers", span="narrow", min_h=3, build=v["layer_bars"])]),
        SectionSpec("season", "Seasonality", "Summer quarters lead.", [
            LayoutBlock("season", priority=1, min_h=2.5, build=v["seasonality"]),
            LayoutBlock("tbl", kind="table", table=table(rows))]),
        SectionSpec("money", "Money flow", "Who pays whom.", [LayoutBlock("mf", priority=1, min_h=4, build=v["money_flow"])]),
    ]
