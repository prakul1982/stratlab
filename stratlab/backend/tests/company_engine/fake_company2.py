"""cdeck2b: hand-made CompanyModels with phase 2's parts (company plan 3.3), on fake_company's: segments by period, the industry's measures
over eight quarters with family medians, the multiple at each month end with its band, the reverse-valuation grid, the promises from the
calls and the officer changes, two years of trades, a year of daily closes against the index with the results days, and the risks the
company names. Every figure is made up and round; the shapes are the contracts' (what builder A's model fills)."""
from __future__ import annotations

from datetime import date, timedelta

from app.company_engine import contracts as K
from tests.company_engine import fake_company as F

SRC = F.SRC
DOC = K.SourceRef(kind="presentation", ref="https://example.com/acme/q2-presentation.pdf", hash="sha256:doc", as_of="2026-11-05")
QS8 = F.QUARTERS[-8:]


def month_ends(n: int, last: date = date(2026, 11, 30)) -> list[date]:
    out, y, m = [], last.year, last.month
    for _ in range(n):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        out.append(nxt - timedelta(days=1))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return list(reversed(out))


def segments() -> K.Segments:
    periods = []
    for k, lab in enumerate(["Mar 2024", "Mar 2025", "Mar 2026"]):
        grey, white, rmc = 80.0 - k, 12.0 + k * 0.5, 8.0 + k * 0.5
        sales = 13000.0 + 1300 * k
        periods.append(K.SegmentPeriod(period_end=F.end_of(lab), source_ref=DOC, segments=[
            K.SegmentRow(name="Grey cement", share_pct=grey, revenue=round(sales * grey / 100), ebit=round(sales * grey / 100 * 0.18)),
            K.SegmentRow(name="White cement and putty", share_pct=white, revenue=round(sales * white / 100), ebit=round(sales * white / 100 * 0.22)),
            K.SegmentRow(name="Ready-mix concrete", share_pct=rmc, revenue=round(sales * rmc / 100), ebit=round(sales * rmc / 100 * 0.05))]))
    return K.Segments(periods=periods, state="ok")


def cement_lens() -> K.CompanyLens:
    return K.CompanyLens(family="cement", valuation_basis="ev_ebitda", kpis=[
        F.kpi("cem_ebitda_t", "EBITDA per tonne", "₹ a tonne", [950, 1010, 1080, 1150, 990, 1040, 1120, 1210], QS8, median=900),
        F.kpi("cem_volume", "Sales volume", "million tonnes", [24.1, 25.0, 27.3, 30.2, 25.9, 26.8, 29.5, 32.6], QS8, median=8.5),
        F.kpi("cem_util", "Capacity use", "%", [72.0, 70.0, 78.0, 84.0, 74.0, 71.0, 80.0, 86.0], QS8, median=68.0),
        F.kpi("cem_capacity", "Capacity", "MTPA", [140.0, 145.0, 150.0, 152.7, 156.0, 160.0, 165.0, 171.0], QS8)])


def valuation(m: K.CompanyModel) -> K.Valuation:
    ends = month_ends(60)
    series = [K.FigureValue(key="ev_ebitda", value=round(16.0 + 4.0 * ((i % 12) / 12) + i * 0.05, 2), unit="x", source=SRC,
                            period=K.Period(label=f"{d.strftime('%b')} {d.year}", end=d.isoformat(), months=1)) for i, d in enumerate(ends)]
    last = series[-1].period
    band = K.ValuationBand(series=series, state="ok", metric="ev_ebitda", median=F.fv("ev_ebitda", 18.6, unit="x").model_copy(update={"period": last}),
                           p10=F.fv("ev_ebitda", 16.4, unit="x").model_copy(update={"period": last}),
                           p90=F.fv("ev_ebitda", 21.0, unit="x").model_copy(update={"period": last}))
    grid = [K.AssumeRow(discount_rate=r, exit_multiple=x, implied_growth_10y=round(g, 1))
            for r, base in ((10.0, 9.0), (12.0, 11.5), (14.0, 14.0)) for x, g in ((15.0, base + 3.0), (18.6, base + 1.5), (22.0, base))]
    assumes = K.Assumes(grid=grid, inputs_named=["today's market value and net debt", "the latest year's EBITDA",
                                                 "exit multiples: the family's median and the company's own over the years drawn"],
                        company_history={"3y": F.fv("profit_cagr_3y", 12.1, unit="%"), "5y": F.fv("profit_cagr_5y", 10.0, unit="%"),
                                         "10y": F.fv("profit_cagr_10y", 9.4, unit="%")},
                        family_median=F.fv("profit_cagr_5y", 8.2, unit="%"))
    return m.valuation.model_copy(update={"history": {"ev_ebitda": band}, "assumes": assumes})


def management() -> K.Management:
    said = ["2025-05-20", "2025-08-01", "2025-10-28", "2026-01-25", "2026-05-18", "2026-10-30"]
    rows = [("Capacity of 175 million tonnes by March 2027", "175 mtpa", "171 mtpa", "pending"),
            ("Cost savings of ₹200 a tonne over two years", "₹200 a tonne", "₹230 a tonne", "met"),
            ("Net debt to come down to zero by March 2026", "zero net debt", "₹1,200 cr net debt", "missed"),
            ("Volume growth above the industry in the year", "above industry", "11% against 8%", "met"),
            ("Green power share of 60% by 2027", "60%", "", "unchecked"),
            ("EBITDA a tonne above ₹1,100 in the second half", "₹1,100", "₹1,210", "met")]
    promises = [K.Promise(what=w, target=t, actual=a, result=r, quote=f"We said that {w.lower()}.", said_on=d, source_ref=DOC)
                for (w, t, a, r), d in zip(rows, said)]
    changes = [K.ManagementChange(date="2026-07-15", role="CFO", kind="resigned", reason_quote="to pursue opportunities outside the group",
                                  url="https://example.com/acme/cfo.pdf"),
               K.ManagementChange(date="2026-08-01", role="CFO", kind="appointed", url="https://example.com/acme/cfo2.pdf"),
               K.ManagementChange(date="2025-09-30", role="independent director", kind="term_ended")]
    return K.Management(promises=promises, changes=changes)


def trades(m: K.CompanyModel) -> K.Ownership:
    rows = [("2026-11-20", "insider", "Rakesh Mehta", "promoter", "bought", 120000, 14.5, 60.1),
            ("2026-10-02", "block", "Global Fund LP", "fii", "sold", 900000, 98.2, None),
            ("2026-08-14", "insider", "Acme Holdings Pvt Ltd", "promoter", "pledged", 2000000, None, 59.9),
            ("2026-05-09", "bulk", "Domestic MF Scheme", "dii", "bought", 400000, 42.0, None),
            ("2026-02-01", "sast", "Acme Holdings Pvt Ltd", "promoter", "released", 1500000, None, 60.0),
            ("2025-12-12", "insider", "S. Rao", "director", "sold", 5000, 0.6, 0.01)]
    ts = [K.Trade(date=d, kind=k, who=w, category=c, side=s, qty=q, value=v, pct_after=p, url=f"https://example.com/acme/t{i}.pdf")
          for i, (d, k, w, c, s, q, v, p) in enumerate(rows)]
    return m.ownership.model_copy(update={"trades": ts, "trade_summary": K.TradeSummary(window="24 months", promoter_net_value=14.5,
                                                                                       insider_net_value=13.9, pledges=1, releases=1)})


def price() -> K.Price:
    start = date(2025, 12, 1)
    days = [start + timedelta(days=i) for i in range(0, 380) if (start + timedelta(days=i)).weekday() < 5][:250]
    closes = [K.Close(price=round(10000 + 6 * i + (150 if i % 20 < 10 else -150), 2), date=d.isoformat()) for i, d in enumerate(days)]
    index = [K.Close(price=round(10000 + 4 * i, 2), date=d.isoformat()) for i, d in enumerate(days)]
    month_end = [K.Close(price=round(8000 + 50 * i, 2), date=d.isoformat()) for i, d in enumerate(month_ends(60))]
    moves = [K.ResultsMove(results_date=d, move_pct=mv, index_move_pct=ix) for d, mv, ix in
             (("2025-01-20", 2.1, 0.4), ("2025-04-28", -3.4, -0.2), ("2025-07-21", 1.2, 0.8), ("2025-10-27", 4.6, 1.1),
              ("2026-01-19", -1.5, 0.3), ("2026-04-27", 0.8, -0.6), ("2026-07-20", 3.3, 0.2), ("2026-11-05", -2.2, -0.9))]
    return K.Price(closes=closes, closes_month_end=month_end, index_name="Nifty 50", index_rebased=index,
                   range_52w=K.Range52w(low=9800.0, high=12800.0, last=closes[-1].price), results_moves=moves)


def risks() -> list[K.Quoted]:
    return [K.Quoted(text="Fuel and power costs move with imported coal and pet coke prices.", quote="fuel prices", source_ref=DOC),
            K.Quoted(text="Demand follows house building and government spending on roads.", quote="demand", source_ref=DOC),
            K.Quoted(text="New capacity in the industry can push prices down in some regions.", quote="capacity", source_ref=DOC)]


def cement_full() -> K.CompanyModel:
    """The cement maker with every phase 2 part: its deck reaches 16-26 body pages."""
    m = F.cement()
    return m.model_copy(update={"segments": segments(), "lens": cement_lens(), "valuation": valuation(m), "management": management(),
                                "ownership": trades(m), "price": price(),
                                "business": m.business.model_copy(update={"risks_named": risks()})})


def conglomerate() -> K.CompanyModel:
    """A diversified company: five segments, the latest drawn by area too."""
    m = cement_full()
    p = K.SegmentPeriod(period_end=F.end_of("Mar 2026"), source_ref=DOC, segments=[
        K.SegmentRow(name="Cigarettes", share_pct=40.0, revenue=8000.0), K.SegmentRow(name="Packaged foods", share_pct=25.0, revenue=5000.0),
        K.SegmentRow(name="Hotels", share_pct=10.0, revenue=2000.0), K.SegmentRow(name="Paperboards", share_pct=15.0, revenue=3000.0),
        K.SegmentRow(name="Agri business", share_pct=10.0, revenue=2000.0)])
    p0 = p.model_copy(update={"period_end": F.end_of("Mar 2025"), "segments": [s.model_copy(update={"share_pct": s.share_pct, "revenue": s.revenue * 0.9})
                                                                             for s in p.segments]})
    return m.model_copy(update={"header": m.header.model_copy(update={"symbol": "CONGLO", "name": "Conglo Industries Ltd", "family": "fmcg",
                                                                     "diversified": True}),
                                "segments": K.Segments(periods=[p0, p], state="ok"), "lens": K.CompanyLens(family="fmcg")})


def bank_full() -> K.CompanyModel:
    """A bank with its asset quality, funding and capital measures over eight quarters."""
    m = F.bank()
    kp = [F.kpi("gnpa", "Gross NPA", "%", [1.5, 1.45, 1.4, 1.36, 1.33, 1.3, 1.24, 1.2], QS8, median=2.1),
          F.kpi("nnpa", "Net NPA", "%", [0.45, 0.43, 0.42, 0.4, 0.39, 0.37, 0.36, 0.34], QS8, median=0.6),
          F.kpi("credit_cost", "Credit cost", "%", [0.6, 0.55, 0.5, 0.52, 0.48, 0.47, 0.45, 0.44], QS8),
          F.kpi("pcr", "Provision coverage", "%", [70.0, 71.0, 72.0, 73.0, 73.5, 74.0, 74.5, 75.0], QS8),
          F.kpi("casa", "CASA ratio", "%", [41.0, 40.2, 39.5, 38.8, 38.0, 37.5, 37.0, 36.6], QS8, median=34.0),
          F.kpi("deposit_growth", "Deposit growth", "% chg", [18.0, 17.5, 16.0, 15.2, 14.8, 15.5, 16.1, 17.0], QS8),
          F.kpi("advances_growth", "Loan growth", "% chg", [16.0, 15.0, 14.2, 13.5, 13.0, 12.5, 12.8, 13.4], QS8),
          F.kpi("nim", "Net interest margin", "%", [3.6, 3.55, 3.5, 3.45, 3.42, 3.4, 3.38, 3.35], QS8, median=3.1),
          F.kpi("cet1", "CET1 ratio", "%", [16.0, 16.2, 16.5, 16.4, 16.8, 17.0, 17.2, 17.4], QS8, median=14.0),
          F.kpi("crar", "Capital adequacy (CRAR)", "%", [18.5, 18.7, 19.0, 18.9, 19.2, 19.4, 19.6, 19.8], QS8),
          F.kpi("roa", "ROA", "%", [1.8, 1.85, 1.9, 1.88, 1.92, 1.95, 1.97, 2.0], QS8)]
    return m.model_copy(update={"lens": K.CompanyLens(family="banks", valuation_basis="pb", kpis=kp), "management": management(),
                                "ownership": trades(m), "price": price(), "segments": segments()})


def insurer_full() -> K.CompanyModel:
    m = F.bank()
    kp = [F.kpi("solvency", "Solvency ratio", "x", [1.9, 1.88, 1.85, 1.86, 1.84, 1.82, 1.8, 1.8], QS8, median=1.95),
          F.kpi("claims_ratio", "Claims ratio", "%", [60.0, 61.0, 62.0, 60.5, 61.5, 62.5, 63.0, 62.0], QS8),
          F.kpi("expense_ratio", "Expense ratio", "%", [18.0, 17.8, 17.5, 17.2, 17.0, 16.8, 16.5, 16.4], QS8),
          F.kpi("persistency_13", "Thirteenth-month persistency", "%", [85.0, 85.5, 86.0, 86.2, 86.5, 86.8, 87.0, 87.2], QS8, median=84.0),
          F.kpi("persistency_61", "Sixty-first-month persistency", "%", [52.0, 53.0, 54.0, 55.0, 55.5, 56.0, 56.5, 57.0], QS8),
          F.kpi("vnb_margin", "VNB margin", "%", [26.0, 26.5, 25.8, 26.2, 26.8, 27.0, 27.4, 27.8], QS8),
          F.kpi("ape_growth", "APE growth", "% chg", [12.0, 14.0, 10.0, 15.0, 13.0, 16.0, 11.0, 14.5], QS8)]
    return m.model_copy(update={"header": m.header.model_copy(update={"symbol": "LIFEX", "name": "Lifex Insurance Ltd", "family": "insurance",
                                                                     "industry_path": ["Insurance", "Life Insurance"]}),
                                "lens": K.CompanyLens(family="insurance", valuation_basis="pb", kpis=kp), "management": management(),
                                "price": price(), "ownership": trades(m), "valuation": pb_history(m)})


def pb_history(m: K.CompanyModel) -> K.Valuation:
    """The P/B at each month end over five years, with its band."""
    ends = month_ends(60)
    series = [K.FigureValue(key="pb", value=round(3.0 + 0.5 * ((i % 10) / 10) + i * 0.01, 2), unit="x", source=SRC,
                            period=K.Period(label=f"{d.strftime('%b')} {d.year}", end=d.isoformat(), months=1)) for i, d in enumerate(ends)]
    last = series[-1].period
    band = K.ValuationBand(series=series, state="ok", metric="pb", **{k: F.fv("pb", v, unit="x").model_copy(update={"period": last})
                                              for k, v in (("median", 3.4), ("p10", 3.1), ("p90", 3.8))})
    return m.valuation.model_copy(update={"history": {"pb": band}})
