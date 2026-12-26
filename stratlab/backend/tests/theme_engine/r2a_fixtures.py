"""Display-data fixtures for the r2a layout, visual and renderer tests (shaped like builder B's display rows)."""
from functools import partial

from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec
from app.theme_engine.layout.table import TableSpec
from app.theme_engine.viz import (
    bars,
    bold,
    bold_company,
    diagram,
    flow,
    lines,
    matrix,
    mix,
    points,
    tiles,
    waterfall,
)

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

MIX = [{"name": "Voltas", "parts": [{"name": "Room ACs", "value": 60}, {"name": "Projects", "value": 25}, {"name": "Products", "value": 12},
                                    {"name": "Exports", "value": 3}, {"name": "Services", "value": None}]},
       {"name": "Blue Star", "parts": [{"name": "Room ACs", "value": 35}, {"name": "Projects", "value": 50}, {"name": "Products", "value": 15}]},
       {"name": "Quiet Ltd", "parts": [{"name": "Room ACs", "value": None}]}]
TREE = [{"name": "Theme", "parts": [{"name": f"Layer {c}", "value": v} for c, v in zip("ABCDEFGHIJ", [40, 20, 12, 9, 7, 5, 3, 2, 1.2, 0.8])]}]
HOLDERS = [{"name": "Amber Enterprises", "rows": [{"label": "Promoters", "value": 38.09, "change": -0.13}, {"label": "FIIs", "value": 20.61, "change": -10.0},
                                                  {"label": "DIIs", "value": 29.76, "change": 9.56}, {"label": "Public", "value": 11.53, "change": 0.55}]},
           {"name": "Voltas", "rows": [{"label": "Promoters", "value": 30.3}, {"label": "FIIs", "value": 25.0, "change": 1.2},
                                       {"label": "DIIs", "value": 30.0}, {"label": "Public", "value": 14.7}]},
           {"name": "Unfiled Ltd", "rows": []}]
SCATTER = [{"name": f"Company {chr(65 + i)} Ltd", "x": round(-5 + (i * 7.3) % 35, 1), "y": round(2 + (i * 5.1) % 23, 1),
            "group": ["Makers", "Parts", "Retail"][i % 3], "size": 100 + (i * 977) % 5000} for i in range(24)] + \
          [{"name": "No Growth Ltd", "x": None, "y": 4.0}]
DOTS = [{"name": "Branded makers", "members": [{"name": f"M{i}", "value": v} for i, v in enumerate([45, 62, 38, 80, 55])] +
         [{"name": "Lossy Ltd", "value": -3.0}]},
        {"name": "Contract makers", "members": [{"name": f"C{i}", "value": v} for i, v in enumerate([90, 120, 75])] + [{"name": "Unlisted", "value": None}]}]
PE = [{"name": "P/E", "points": [{"label": f"FY{y}", "value": v} for y, v in zip(range(19, 27), [30, 35, 52, 60, 48, 40, None, 45.2])]},
      {"name": "Peer median", "points": [{"label": f"FY{y}", "value": v} for y, v in zip(range(19, 27), [25, 28, 40, 45, 38, 35, 33, 36])]},
      {"name": "Stub", "points": [{"label": "FY19", "value": 3.0}]}]
STEPS = [{"name": "Revenue", "value": 100.0, "kind": "total"}, {"name": "Operating costs", "value": -90.2}, {"name": "EBITDA", "value": 9.8, "kind": "total"},
         {"name": "Other income", "value": 1.3}, {"name": "Depreciation", "value": -1.6}, {"name": "Interest", "value": -0.2},
         {"name": "Profit before tax", "value": 9.3, "kind": "total"}, {"name": "Exceptional items", "value": None}, {"name": "Tax", "value": -2.5},
         {"name": "Net profit", "value": 6.8, "kind": "total"}]
PRODUCTS = ["Room ACs", "Commercial HVAC and projects", "Components and EMS", "Compressors", "Water heaters"]
SELLS = [{"name": "Voltas", "cells": {"Room ACs": 55, "Commercial HVAC and projects": 30}},
         {"name": "Blue Star", "cells": {"Room ACs": True, "Commercial HVAC and projects": True}},
         {"name": "Amber Enterprises India", "cells": {"Components and EMS": {"value": 80, "display": "80%"}, "Room ACs": 20}},
         {"name": "Compressor Co", "cells": {"Compressors": True}}, {"name": "Nothing Ltd", "cells": {}}]
ITEMS = [{"title": "Branded room AC makers", "text": "Design, assemble and sell room ACs under consumer brands through dealers."},
         {"title": "Contract manufacturers", "text": "Build units and parts for the brands."}, {"title": "Component makers", "text": "Compressors, tubes, fans."},
         {"title": "Retailers", "text": "Sell to households, often with financing."}, {"title": "", "text": ""}]
LANES = [{"title": "Brands", "sub": "Voltas, Blue Star", "steps": [{"title": "Buy parts", "text": "Compressors and coils"}, {"title": "Assemble", "text": "Own plants or contract"},
                                                                  {"title": "Sell", "text": "Through dealers in summer"}]},
         {"title": "Contract makers", "steps": [{"title": "Win orders", "text": "From brands"}, {"title": "Build", "text": "At scale, thin margin"}]},
         {"title": "Retail", "steps": [{"title": "Stock", "text": "Before summer"}, {"title": "Sell", "text": "With EMI offers"}]}]

# deck241: the approved deck's pictures (viz/bold.py)
def _f(v, text=None) -> dict:
    return {"value": v, "text": text or (f"{v:g}" if v is not None else "")}


MAP = [{"name": f"Part {'ABCDE'[g]}", "share": f"{s}%", "items": [{"name": f"{'ABCDE'[g]}{i} Industries", "value": 900 / (g + 1) / (i + 1),
                                                                "display": f"₹{900 / (g + 1) / (i + 1):.0f} cr"} for i in range(9 - g)]}
       for g, s in enumerate((44, 23, 16, 11, 6))]
POOL = [{"name": n, "sales": _f(s, f"₹{s:g} cr"), "margin": _f(m, f"{m:g}%"), "profit": _f(s * m / 100, f"₹{s * m / 100:.0f} cr"), "share": _f(1, "20.0%")}
        for n, s, m in (("Shipyards", 900, 24.0), ("Electronics", 700, 18.0), ("Explosives", 300, 9.0), ("Loss makers", 200, -6.0), ("Services", 40, 12.0))]
YEAR = [{"name": f"Company {i}", "value": v, "display": f"{v:+.1f}%", "size": 40000 / (i + 1)}
        for i, v in enumerate((12.0, 48.5, -9.3, 77.0, 5.1, -31.0, 240.0, 22.0, 18.0, -55.0, 9.0, 33.0))]
PART = [{"name": f"Company {i} Industries", "sales": _f(900 / (i + 1), f"₹{900 / (i + 1):.0f} cr"), "share": f"{40 / (i + 1):.1f}%",
         "does": "Makes radars and other electronics for ships and aircraft.", "cells": {"ebitda_margin": _f(m, f"{m:g}%"), "pe": _f(30 + i, f"{30 + i}.0x")}}
        for i, m in enumerate((24.0, 11.0, -4.0, 18.0, 9.0))]
PART_COLS = [{"id": "ebitda_margin", "label": "EBITDA margin", "bar": True}, {"id": "pe", "label": "P/E"}]
PRICE = [{"date": f"20{22 + m // 12}-{m % 12 + 1:02d}-28", "value": 100 + m * 3 + 14 * (m % 5)} for m in range(50)]
PROFITS = [{"label": f"Mar 20{y}", "end": f"20{y}-03-31", "value": v, "display": f"₹{v} cr"} for y, v in ((22, 120), (23, -35), (24, 160), (25, 210), (26, 260))]
FLOW_PARTS = [{"name": f"Part {c}", "text": "3 companies. Largest: Alpha Industries, Beta Works.", "value": v, "display": f"₹{v:,} cr"}
              for c, v in zip("ABCDE", (9000, 4200, 2600, 900, 300))] + [{"name": "Part F", "text": "1 company.", "value": None, "display": ""}]
CUTS = [{"name": "Running costs", "value": 77.0, "display": "₹77.0"}, {"name": "Wear, interest and tax", "value": 9.0, "display": "₹9.0"},
        {"name": "Net profit", "value": 14.0, "display": "₹14.0"}]
DIAL = [{"label": n, "value": v, "display": f"{v}%"} for n, v in (("April to June", 18.4), ("July to September", 22.9), ("October to December", 24.1),
                                                              ("January to March", 34.6))]

COINS = [{"key": "costs", "name": "Running costs, less other income", "value": 72.9, "display": "₹72.90"},
         {"key": "tax", "name": "Tax", "value": 6.0, "display": "₹6.00"},
         {"key": "wear", "name": "Wear of equipment, and interest", "value": 2.6, "display": "₹2.60"},
         {"key": "profit", "name": "Profit kept", "value": 18.5, "display": "₹18.50"}]          # deck241: a hundred of sales
CIRCLES = [{"name": "Alpha", "x": 63.0, "y": 17.8, "display_x": "63.0%", "display_y": "17.8x", "size": 919000.0, "me": True},
           {"name": "Beta Technologies", "x": 30.4, "y": 20.6, "display_x": "30.4%", "display_y": "20.6x", "size": 378000.0},
           {"name": "Gamma", "x": 29.6, "y": 23.3, "display_x": "29.6%", "display_y": "23.3x", "size": 122000.0},
           {"name": "Delta Systems", "x": 34.4, "y": 52.8, "display_x": "34.4%", "display_y": "52.8x", "size": 95353.0},
           {"name": "No Return Ltd", "x": None, "y": 12.0, "size": 1000.0}]
FACES = [{"name": n, "cells": [{"value": a, "display": da}, {"value": b, "display": db}]} for n, a, da, b, db in (
    ("Market value", 382000.0, "₹3.82 lakh cr", 512000.0, "₹5.12 lakh cr"), ("Sales in a year", 78868.0, "₹78,868 cr", 64468.0, "₹64,468 cr"),
    ("Net profit", 21018.0, "₹21,018 cr", -159.0, "−₹159 cr"), ("Return on equity", 29.0, "29.0%", None, "n.a."),
    ("Price to book value", 5.4, "5.4x", 10.4, "10.4x"), ("Dividend yield", 4.8, "4.8%", 4.8, "4.8%"))]
VISUALS = {
    "share_bars": partial(bars.share_bars, SHARES),
    "layer_bars": partial(bars.layer_bars, LAYERS),
    "seasonality": partial(bars.seasonality, QUARTERS),
    "kpi_tiles": partial(tiles.kpi_tiles, TILES),
    "value_chain": partial(flow.value_chain, CHAIN),
    "money_flow": partial(flow.money_flow, ACTORS, FLOWS),
    "segment_mix": partial(mix.segment_mix, MIX),
    "treemap": partial(mix.segment_mix, TREE),
    "ownership": partial(mix.ownership_bars, HOLDERS),
    "margin_growth": partial(points.margin_growth, SCATTER),
    "valuation": partial(points.valuation_dots, DOTS, theme_median=55.0),
    "time_lines": partial(lines.time_lines, PE, unit="x"),
    "waterfall": partial(waterfall.margin_waterfall, STEPS),
    "who_sells_what": partial(matrix.who_sells_what, SELLS, PRODUCTS),
    "icons": partial(diagram.icons, ITEMS),
    "lanes": partial(diagram.lanes, LANES),
    "nodes": partial(diagram.nodes, ITEMS),
    "value_map": partial(bold.value_map, MAP, lead="All the companies with a market value. A bigger box is worth more."),
    "profit_pool": partial(bold.profit_pool, POOL, lead="The wider a block, the more its companies sell."),
    "year_bubbles": partial(bold.year_bubbles, YEAR, bench=_f(5.1, "+5.1%"), bench_name="NIFTY 500", lead="A bigger circle is worth more."),
    "part_share": partial(bold.part_share, PART, cols=PART_COLS, whole=_f(2250, "₹2,250 cr"), others="Light ring: the other 6 companies"),
    "price_profit": partial(bold.price_profit, PRICE, PROFITS, last={"text": "₹247.00", "on": "28 Feb 2026"}, high={"text": "₹303.00", "date": "2026-01-28"}),
    "parts_flow": partial(bold.parts_flow, FLOW_PARTS, total=_f(17000, "₹17,000 cr"), count="21 companies"),
    "hundred_note": partial(bold.hundred_note, CUTS, left="₹14.0"),
    "year_dial": partial(bold.year_dial, DIAL, level=_f(25, "25%")),
    "coins": partial(bold_company.hundred_coins, COINS, sub="Each coin stands for one rupee in a hundred of what it billed in the year.",
                     kept="Its net profit in the year", peer="The middle one of its peers keeps less", peers="The peers: Alpha, Beta and Gamma.",
                     how="A hundred coins, coloured by where each went."),
    "peer_circles": partial(bold_company.peer_circles, CIRCLES, x_label="Return on capital employed", y_label="P/E", unit="%", y_word="P/E",
                            sub="Higher up costs more. Further right earns more.", how="A circle a company; its area is its market value."),
    "face_bars": partial(bold_company.face_bars, FACES, ["Alpha", "Beta"], sub="Each pair of bars is on its own scale.",
                         how="A row a measure, a bar a company, each row on its own scale."),
}
DROPS = {"share_bars": ["Quiet Ltd"], "layer_bars": ["Empty"], "seasonality": ["Q4 FY25"], "kpi_tiles": ["Net cash"], "value_chain": ["nameless"],
         "money_flow": [], "segment_mix": ["Voltas: Services", "Quiet Ltd"], "treemap": [], "ownership": ["Unfiled Ltd"],
         "margin_growth": ["No Growth Ltd"], "valuation": ["Lossy Ltd", "Unlisted"], "time_lines": ["P/E FY25", "Stub"],
         "waterfall": ["Exceptional items"], "who_sells_what": ["Nothing Ltd", "Water heaters"], "icons": ["item 5"], "lanes": [],
         "nodes": ["item 5"],
         "value_map": [], "profit_pool": ["Loss makers"], "year_bubbles": [], "part_share": [], "price_profit": [], "parts_flow": [], "hundred_note": [],
         "year_dial": [],
         "coins": [], "peer_circles": ["No Return Ltd"], "face_bars": []}


def table(n: int, short: bool = False, name: str = "Company number {i} Limited") -> TableSpec:
    rows = [[name.format(i=i), f"{1000 + i * 37:,}", f"{10 + i * 0.37:.1f}%", f"{0.5 + i / 10:.1f}x"] for i in range(n)]
    sh = {r[0]: f"Co {i}" for i, r in enumerate(rows)} if short else {}
    return TableSpec(["Company", "Revenue ₹ cr", "EBITDA margin", "Debt/EBITDA"], rows, [False, True, True, True], short=sh)


def stress_sections(rows: int = 40) -> list[SectionSpec]:
    v = VISUALS
    return [
        SectionSpec("cover", "Air conditioners", "Twenty-three listed makers; margins steady.", [
            LayoutBlock("tiles", kind="tiles", priority=1, min_h=1.7, build=v["kpi_tiles"]),     # round 2: room for its "No value" line
            LayoutBlock("chain", min_h=2.2, ideal_h=3, build=v["value_chain"])]),
        SectionSpec("share", "Who sells most", "The top eight hold most sales.", [
            LayoutBlock("share", priority=1, span="wide", min_h=3, ideal_h=4, build=v["share_bars"]),
            LayoutBlock("layers", span="narrow", min_h=3, build=v["layer_bars"])]),
        SectionSpec("season", "Seasonality", "Summer quarters lead.", [
            LayoutBlock("season", priority=1, min_h=2.5, build=v["seasonality"]),
            LayoutBlock("tbl", kind="table", table=table(rows))]),
        SectionSpec("money", "Money flow", "Who pays whom.", [LayoutBlock("mf", priority=1, min_h=4, build=v["money_flow"])]),
    ]
