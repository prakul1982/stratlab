"""cdeck1b: hand-made CompanyModels for the company deck's documents, gates and serving tests (builder B's, phase 1), shaped as the
company engine's contracts say (company plan 3.3): a cement maker with ten years of figures and its peers, a bank (lender pages
deferred in phase 1), and a thin company (five years, no peers). Every figure is made up and round, so a hand check is easy."""
from __future__ import annotations

from app.company_engine import contracts as K

SRC = K.SourceRef(kind="page", ref="IN:ACME:consolidated", hash="sha256:acme", as_of="2026-11-20")
YEARS = [f"Mar {y}" for y in range(2017, 2027)]
QUARTERS = ["Sep 2023", "Dec 2023", "Mar 2024", "Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025",
            "Mar 2026", "Jun 2026", "Sep 2026"]
MONTH_END = {"Mar": "03-31", "Jun": "06-30", "Sep": "09-30", "Dec": "12-31"}


def end_of(label: str) -> str:
    m, y = label.split()
    return f"{y}-{MONTH_END[m]}"


def fv(key: str, value, label: str = "Mar 2026", unit: str = "₹ crore", state: str = "ok") -> K.FigureValue:
    return K.FigureValue(key=key, value=value, unit=unit, period=K.Period(label=label, end=end_of(label), months=12), source=SRC,
                         state=state)


def line(key: str, values, unit: str = "₹ crore", years=YEARS) -> list[K.FigureValue]:
    return [fv(key, v, y, unit) for v, y in zip(values, years)]


def statements(n: int = 10, lender: bool = False) -> K.Statements:
    years = YEARS[-n:]
    sales = [10000 * (1.1 ** i) for i in range(10)][-n:]
    sales = [round(s) for s in sales]
    exp = [round(s * 0.78) for s in sales]
    oi = [round(s * 0.02) for s in sales]
    dep = [round(s * 0.05) for s in sales]
    interest = [round(s * 0.02) for s in sales] if not lender else [round(s * 0.5) for s in sales]
    if lender:
        exp = [round(s * 0.25) for s in sales]
    pbt = [s - e + o - d - i for s, e, o, d, i in zip(sales, exp, oi, dep, interest)]
    profit = [round(p * 0.75) for p in pbt]
    nw = [round(s * 0.9) for s in sales]
    debt = [round(s * 0.3) for s in sales]
    other_l = [round(s * 0.25) for s in sales]
    fixed = [round(s * 0.8) for s in sales]
    cwip = [round(s * 0.1) for s in sales]
    inv = [round(s * 0.2) for s in sales]
    other_a = [n_ + d_ + o_ - f - c - i_ for n_, d_, o_, f, c, i_ in zip(nw, debt, other_l, fixed, cwip, inv)]
    cfo = [round(p * 1.1) for p in profit]
    capex = [round(s * 0.08) for s in sales]
    lines = {
        "sales": line("sales", sales, years=years), "expenses": line("expenses", exp, years=years),
        "ebitda": line("ebitda", [s - e for s, e in zip(sales, exp)], years=years),
        "opm": line("opm", [round(100 * (s - e) / s) for s, e in zip(sales, exp)], "%", years),
        "other_income": line("other_income", oi, years=years), "dep": line("dep", dep, years=years),
        "interest": line("interest", interest, years=years), "pbt": line("pbt", pbt, years=years),
        "tax_pct": line("tax_pct", [25.0] * n, "%", years), "profit": line("profit", profit, years=years),
        "eps": line("eps", [round(p / 100, 2) for p in profit], "₹", years),
        "net_worth": line("net_worth", nw, years=years), "borrowings": line("borrowings", debt, years=years),
        "other_liabilities": line("other_liabilities", other_l, years=years), "fixed_assets": line("fixed_assets", fixed, years=years),
        "cwip": line("cwip", cwip, years=years), "investments": line("investments", inv, years=years),
        "other_assets": line("other_assets", other_a, years=years),
        "cfo": line("cfo", cfo, years=years), "capex": line("capex", capex, years=years),
        "fcf": line("fcf", [c - x for c, x in zip(cfo, capex)], years=years),
        "roce": line("roce", [18.0 + (i % 3) for i in range(n)], "%", years), "roe": line("roe", [15.0 + (i % 4) for i in range(n)], "%", years),
    }
    if not lender:
        lines.update({"receivable_days": line("receivable_days", [30 + i for i in range(n)], "days", years),
                      "inventory_days": line("inventory_days", [60 - i for i in range(n)], "days", years),
                      "payable_days": line("payable_days", [45] * n, "days", years),
                      "ccc": line("ccc", [45 for _ in range(n)], "days", years)})
    return K.Statements(years=[K.YearCol(label=y, end=end_of(y), months=12) for y in years], lines=lines, capex_reported=[True] * n,
                        standalone={"sales": line("sales", [round(s * 0.95) for s in sales], years=years),
                                    "profit": line("profit", [round(p * 0.97) for p in profit], years=years)},
                        source=SRC)


def ratios(st: K.Statements) -> K.Ratios:
    """The ratios of the made-up company, from its own statements: they agree with the lines beside them, as a real company's must (app/adds_up)."""
    years = [y.label for y in st.years]
    at = lambda k: [v.value for v in st.lines[k]]          # noqa: E731
    over = lambda a, b, by=100.0: [round(by * x / y, 2) for x, y in zip(at(a), at(b))]          # noqa: E731
    all_years = lambda n: round(100.0 * sum(at("cfo")[-n:]) / sum(at("profit")[-n:]), 2)          # noqa: E731
    series = {"ebitda_margin": line("ebitda_margin", over("ebitda", "sales"), "%", years),
              "net_margin": line("net_margin", over("profit", "sales"), "%", years),
              "roe": line("roe", at("roe"), "%", years), "roce": line("roce", at("roce"), "%", years),
              "cfo_to_profit": line("cfo_to_profit", over("cfo", "profit"), "%", years),
              "debt_equity": line("debt_equity", over("borrowings", "net_worth", 1.0), "x", years),
              "interest_cover": line("interest_cover", [round((p + i) / i, 2) for p, i in zip(at("pbt"), at("interest"))], "x", years),
              "cwip_share": line("cwip_share", [12.5] * len(years), "%", years)}
    last = lambda k, unit="%": fv(k, series[k][-1].value, unit=unit)          # noqa: E731
    values = {"sales_cagr_3y": fv("sales_cagr_3y", 10.0, unit="%"), "sales_cagr_5y": fv("sales_cagr_5y", 10.0, unit="%"),
              "profit_cagr_5y": fv("profit_cagr_5y", 10.0, unit="%"), "roe": last("roe"), "roce": last("roce"),
              "ebitda_margin": last("ebitda_margin"), "net_margin": last("net_margin"),
              "cfo_to_profit_5y": fv("cfo_to_profit_5y", all_years(5), unit="%"), "debt_equity": last("debt_equity", "x"),
              "interest_cover": last("interest_cover", "x")}
    if len(years) >= 10:
        values["sales_cagr_10y"] = fv("sales_cagr_10y", 10.0, unit="%")
        values["cfo_to_profit_10y"] = fv("cfo_to_profit_10y", all_years(10), unit="%")
    return K.Ratios(values=values, series=series)


def quarters(n: int = 13) -> K.Quarterly:
    qs = []
    for i, lab in enumerate(QUARTERS[-n:]):
        qs.append(K.CompanyQuarter(period_end=end_of(lab), label=lab, sales=6000.0 + 100 * i, profit=700.0 + 10 * i, opm=21.0 + (i % 2),
                                   sales_yoy=round(100 * (6000 + 100 * i) / (5600 + 100 * i) - 100, 2),
                                   profit_yoy=round(100 * (700 + 10 * i) / (660 + 10 * i) - 100, 2)))
    return K.Quarterly(quarters=qs, seasonality=K.Seasonality(shares={"Q1": 24.0, "Q2": 23.0, "Q3": 25.0, "Q4": 28.0}, years=3))


def peers(n: int = 6) -> K.Peers:
    names = [("SHREECEM", "Shree Cement Ltd"), ("AMBUJACEM", "Ambuja Cements Ltd"), ("ACC", "ACC Ltd"), ("DALBHARAT", "Dalmia Bharat Ltd"),
             ("JKCEMENT", "JK Cement Ltd"), ("RAMCOCEM", "The Ramco Cements Ltd"), ("NUVOCO", "Nuvoco Vistas Corporation Ltd")][:n]
    members = []
    for i, (s, nm) in enumerate(names):
        members.append(K.PeerMember(symbol=s, name=nm, source=SRC, figures={
            "cap": fv("cap", 40000.0 + 5000 * i), "pe": fv("pe", 25.0 + i, unit="x"), "roce": fv("roce", 12.0 + i, unit="%"),
            "roe": fv("roe", 10.0 + i, unit="%"), "sales_cagr_5y": fv("sales_cagr_5y", 7.0 + i, unit="%"),
            "ebitda_margin": fv("ebitda_margin", 16.0 + i, unit="%"), "ev_ebitda": fv("ev_ebitda", 14.0 + i, unit="x"),
            "net_margin": fv("net_margin", 8.0 + i, unit="%"), "debt_equity": fv("debt_equity", 0.2 + 0.05 * i, unit="x")}))
    syms = [m.symbol for m in members]

    def agg(metric, vals, unit):
        vs = sorted(vals)
        med = vs[len(vs) // 2] if len(vs) % 2 else (vs[len(vs) // 2 - 1] + vs[len(vs) // 2]) / 2
        return K.Aggregate(id=f"peers:{metric}:median", metric=metric, method="median", value=med, n=len(vs), of=len(vs), members=syms,
                           scope="peers", unit=unit, extra={"p10": vs[0], "p90": vs[-1]})
    aggs = {}
    for metric, unit in (("pe", "x"), ("roce", "%"), ("roe", "%"), ("sales_cagr_5y", "%"), ("ebitda_margin", "%"), ("ev_ebitda", "x"),
                         ("net_margin", "%"), ("debt_equity", "x"), ("cap", "₹ crore")):
        aggs[metric] = agg(metric, [m.figures[metric].value for m in members], unit)
    return K.Peers(basis="industry:Cement & Cement Products", members=members, aggregates=aggs)


def ownership(n: int = 12) -> K.Ownership:
    qs = QUARTERS[-n:]
    return K.Ownership(quarters=[K.OwnershipQuarter(period_end=end_of(q), promoter=60.0, fii=15.0 + 0.1 * i, dii=14.0, govt=0.0,
                                                    public=round(11.0 - 0.1 * i, 2), others=0.0, holders_count=500000 + 1000 * i)
                                 for i, q in enumerate(qs)],
                       named=[K.NamedHolder(holder="Life Insurance Corporation Of India", pct=4.5, change_pts=0.2, quarter="Sep 2026",
                                            kind="Insurance company")])


def events() -> list[K.CompanyEvent]:
    src = K.SourceRef(kind="filing", ref="https://nsearchives.nseindia.com/corporate/ACME_1.pdf")
    return [K.CompanyEvent(kind="results_filed", date="2026-11-05", text="Financial results for the quarter ended September 2026",
                           label="Results", source=src),
            K.CompanyEvent(kind="action", date="2026-10-12", text="Board meeting intimation", label="Board meeting", source=src),
            K.CompanyEvent(kind="fund_raise", date="2026-08-02", text="Allotment of non-convertible debentures", label="Fund raise", source=src)]


def cement(**over) -> K.CompanyModel:
    st = statements()
    m = K.CompanyModel(
        header=K.CompanyHeader(symbol="ACME", region="IN", name="Acme Cement Ltd", exchange="NSE", industry_path=["Cement", "Cement & Cement Products"],
                               family="cement", family_evidence=[K.FamilyEvidence(kind="industry", text="Cement & Cement Products")],
                               basis="consolidated", fye_month=3, currency="INR", unit="₹ crore", engine_version="company-0.1.0",
                               built_at="2026-12-16T00:00:00+00:00", prices_as_of="2026-12-15", figures_as_of="2026-03-31",
                               latest_filing_at="2026-11-05"),
        statements=st, quarterly=quarters(), ratios=ratios(st),
        lens=K.CompanyLens(family="cement", valuation_basis="ev_ebitda"),
        peers=peers(),
        valuation=K.Valuation(close=K.Close(price=11250.5, date="2026-12-15"), cap=fv("cap", 325000.0), pe=fv("pe", 45.2, unit="x"),
                              pb=fv("pb", 4.8, unit="x"), ev_ebitda=fv("ev_ebitda", 21.3, unit="x"), div_yield=fv("div_yield", 0.6, unit="%")),
        themes=[K.ThemeLink(theme_id="cement", name="Cement", layer_id="grey-cement", layer_name="Grey cement makers", role="core", counted=True,
                            url="/themes/IN/cement")],
        ownership=ownership(), events=events(), next_results=K.NextResults(date="2027-01-20", purpose="Results"),
        business=K.Business(summary=K.AiText(text="Makes grey cement, white cement and ready-mix concrete, sold to builders and dealers across India.",
                                             source_ref=SRC)),
        price=K.Price(range_52w=K.Range52w(low=9800.0, high=12800.0, last=11250.5)),
    )
    return m.model_copy(update=over) if over else m


def bank() -> K.CompanyModel:
    st = statements(lender=True)
    m = cement()
    return m.model_copy(update={
        "header": m.header.model_copy(update={"symbol": "BANKX", "name": "Bankx Bank Ltd", "family": "banks", "industry_path": ["Banks", "Private Sector Bank"]}),
        "statements": st, "ratios": ratios(st), "lens": K.CompanyLens(family="banks", valuation_basis="pb"),
        "valuation": m.valuation.model_copy(update={"ev_ebitda": None})})


def thin() -> K.CompanyModel:
    st = statements(n=5)
    m = cement()
    return m.model_copy(update={"header": m.header.model_copy(update={"symbol": "THIN", "name": "Thin Industries Ltd"}),
                                "statements": st, "ratios": ratios(st), "peers": K.Peers(), "quarterly": quarters(8),
                                "ownership": K.Ownership(), "events": [], "themes": [], "business": K.Business()})


def kpi(kid: str, name: str, unit: str, values: list, labels: list[str], median=None, status: str = "populated") -> K.LensKpi:
    vals = [fv(kid, v, lab, unit) for v, lab in zip(values, labels)]
    return K.LensKpi(id=kid, name=name, unit=unit, values=vals, family_median=fv(kid, median, labels[-1], unit) if median is not None else None,
                     status=status)


def hospital() -> K.CompanyModel:
    """A hospital chain: ARPOB and occupancy over six quarters, beds in one, the length of stay not disclosed."""
    m = cement()
    qs = QUARTERS[-6:]
    lens = K.CompanyLens(family="hospitals", valuation_basis="ev_ebitda", kpis=[
        kpi("arpob", "ARPOB", "₹ a day", [52000, 53500, 55000, 56200, 57800, 59000], qs, median=48000),
        kpi("occupancy", "Bed occupancy", "%", [64.0, 66.0, 68.0, 65.0, 67.0, 69.0], qs, median=62.0),
        kpi("beds_op", "Operational beds", "beds", [7800], qs[-1:]),
        K.LensKpi(id="alos", name="Average length of stay", unit="days", status="not_disclosed")])
    return m.model_copy(update={"header": m.header.model_copy(update={"symbol": "HOSPX", "name": "Hospx Hospitals Ltd", "family": "hospitals",
                                                                     "industry_path": ["Healthcare", "Hospital"]}),
                                "lens": lens, "themes": [], "peers": K.Peers()})


def bank_with_measures() -> K.CompanyModel:
    """The bank with its CASA ratio and gross NPA over four quarters (the rest of the family's measures not disclosed)."""
    m = bank()
    qs = QUARTERS[-4:]
    lens = K.CompanyLens(family="banks", valuation_basis="pb", kpis=[
        kpi("casa", "CASA ratio", "%", [41.0, 40.2, 39.5, 38.8], qs),
        kpi("gnpa", "Gross NPA", "%", [1.4, 1.35, 1.3, 1.33], qs, median=2.1)])
    return m.model_copy(update={"lens": lens})
