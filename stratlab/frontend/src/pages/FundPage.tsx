import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { bigMoney, fmtDate, inrCompact, pct, price, safeHref } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { aboutUsdBig, changeSign, changeWords, fromCrore, fromLakh, leadPlan, monthName, periodName, type FundPage as Fund, type FundPlan,
  type Holding, type ReturnRow } from "../lib/funds";
import { Card, CardHead, CardNote, DataTable, ErrorState, FactTable, PageHeader, PlanNote, Seg, Signed, Skeleton, Stat, StatRow,
  type Column } from "../components/kit";

/* One mutual fund (feat207mf): its category, size and costs, each plan's NAV, its returns against its benchmark and the average
 * of its SEBI category, and the stocks it held at the last month-end with the change in shares since the month before (every
 * holding on Basic and Pro; the largest five on Free). Facts as filed; never a view on the fund. */

const pts = (v: number | null | undefined) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)} pts`);

export function FundPage() {
  const { id = "" } = useParams();
  const [v, setV] = useState<Fund | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [side, setSide] = useState<"direct" | "regular">("direct");

  useEffect(() => {
    let live = true;
    setV(null); setError(null);
    api<Fund>(`/invest/funds/${encodeURIComponent(id)}`)
      .then((x) => { if (live) setV(x); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "This fund couldn't be read."); });
    return () => { live = false; };
  }, [id, tries]);

  const back = <p className="k-small"><Link className="link" to="/invest/funds">← All funds</Link></p>;
  if (error) return <div className="k-page fund-page">{back}<ErrorState title="This fund couldn't be opened" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState></div>;
  if (!v) return <div className="k-page fund-page">{back}<Card><Skeleton label="Reading the fund" lines={6} /></Card></div>;

  const rate = v.usd_inr?.rate ?? null;
  const aum = fromCrore(v.aum_cr);
  const lead = leadPlan(v.plans, side) ?? leadPlan(v.plans, side === "direct" ? "regular" : "direct");
  const launch = v.plans.map((p) => p.launch).filter(Boolean).sort()[0] ?? null;
  const ter = v.ter;

  return (
    <div className="k-page fund-page">
      <PageHeader eyebrow={v.amc || "Mutual fund"} title={v.name} asOf={v.report} asOfLabel="Returns as of"
        lede={<>{v.category || "Open-ended fund"}{v.benchmark ? <> · measured against the <b>{v.benchmark}</b></> : null}</>}
        info={<>{v.method} {v.disclaimer}</>} infoLabel="Where the figures come from" />
      {back}

      <StatRow label="The fund at a glance">
        <Stat label="Size (AUM)" value={aum == null ? "–" : bigMoney(aum, "INR")} note={aum != null && rate ? `${aboutUsdBig(aum, rate)}, on ${fmtDate(v.perf_date)}` : v.perf_date ? `on ${fmtDate(v.perf_date)}` : "not in AMFI's table"} />
        <Stat label="Expense ratio, direct" value={ter?.direct == null ? "–" : `${ter.direct.toFixed(2)}%`} note={ter ? `a year · regular ${ter.regular == null ? "–" : `${ter.regular.toFixed(2)}%`}` : "not matched in the TER disclosure"} />
        <Stat label={`NAV, ${lead?.plan || side} ${lead && /growth/i.test(lead.option) ? "growth" : lead?.option?.toLowerCase() || ""}`.trim()} value={lead ? price(lead.nav, "INR") : "–"}
          note={lead?.date ? `on ${fmtDate(lead.date)}` : undefined} />
        <Stat label="Riskometer" value={v.risk || "–"} note={v.risk_benchmark ? `benchmark: ${v.risk_benchmark}` : undefined} />
      </StatRow>

      {v.returns.length > 0 ? (
        <Card id="fund-returns">
          <CardHead title="Returns against the benchmark and the category"
            info={`A year, compounded, for periods over a year. The category average is the plain average of the ${v.sub?.funds ?? ""} ${v.sub?.name ?? ""} funds in AMFI's table with a figure for that period; how many is under each.`}
            actions={<Seg label="Plan" value={side} onChange={(x) => setSide(x as "direct" | "regular")}
              options={[{ value: "direct", label: "Direct plan", short: "Direct" }, { value: "regular", label: "Regular plan", short: "Regular" }]} />} />
          <ReturnsTable rows={v.returns} side={side} />
          <CardNote><p>Past returns, as published; they don't say what comes next. The regular plan's return is lower than the direct plan's by about the gap in their expense ratios.</p></CardNote>
        </Card>
      ) : (
        <Card><CardHead title="Returns" /><p className="k-small k-muted">This fund isn't in AMFI's fund performance table{v.reading ? " yet (it is being read for the first time)" : ""}, so its returns aren't shown.</p></Card>
      )}

      {/* Release 227: the size says dollars once; a row for each holding does so only for a US reader */}
      <HoldingsCard v={v} rate={homeRegion() === "US" ? rate : null} />

      <Card id="fund-plans">
        <CardHead title="Plans and options" info="Each plan and option of the fund as AMFI's daily NAV file lists it, with its scheme code and launch date from AMFI's scheme list." />
        <PlansTable plans={v.plans} />
        {ter && <FactTable label="Expense ratios" rows={[
          { id: "d", k: "Direct plan", v: ter.direct == null ? "–" : `${ter.direct.toFixed(2)}% a year` },
          { id: "r", k: "Regular plan", v: ter.regular == null ? "–" : `${ter.regular.toFixed(2)}% a year` },
          { id: "w", k: "In force from", v: fmtDate(ter.date), n: `TER disclosure, as “${ter.matched}”` }]} />}
        <CardNote><p>{launch ? `The oldest plan was launched on ${fmtDate(launch)}. ` : ""}{v.nav_read ? `NAVs read ${fmtDate(v.nav_read)}. ` : ""}
          <a className="link" href={safeHref(v.source)} target="_blank" rel="noopener noreferrer">AMFI fund performance ↗</a></p></CardNote>
      </Card>
    </div>
  );
}

function ReturnsTable({ rows, side }: { rows: ReturnRow[]; side: "direct" | "regular" }) {
  const mine = (r: ReturnRow) => (side === "direct" ? r.direct : r.regular);
  const cat = (r: ReturnRow) => (side === "direct" ? r.cat_direct : r.cat_regular);
  const catN = (r: ReturnRow) => (side === "direct" ? r.cat_direct_n : r.cat_regular_n);
  const bm = (r: ReturnRow) => (r.period === "since" ? (side === "direct" ? r.benchmark_direct : r.benchmark_regular) : r.benchmark);
  const vsBm = (r: ReturnRow) => (r.period === "since" ? null : side === "direct" ? r.vs_bench_direct : r.vs_bench_regular);
  const vsCat = (r: ReturnRow) => (side === "direct" ? r.vs_cat_direct : r.vs_cat_regular);
  const cols: Column<ReturnRow>[] = [
    { key: "p", header: "Period", rowHeader: true, cell: (r) => periodName(r.period) },
    { key: "f", header: "This fund", numeric: true, cell: (r) => <Signed value={mine(r)} fmt={(x) => pct(x, 2)} /> },
    { key: "b", header: "Benchmark", numeric: true, cell: (r) => <><Signed value={bm(r)} fmt={(x) => pct(x, 2)} />{r.period !== "since" && vsBm(r) != null && <span className="k-sub-line"><Signed value={vsBm(r)}>{pts(vsBm(r))}</Signed> to it</span>}</> },
    { key: "c", header: "Category average", numeric: true, cell: (r) => (r.period === "since" ? "–" : <><Signed value={cat(r) ?? null} fmt={(x) => pct(x, 2)} />
      {vsCat(r) != null && <span className="k-sub-line"><Signed value={vsCat(r)}>{pts(vsCat(r))}</Signed> to it · {catN(r)} funds</span>}</>) },
  ];
  return <DataTable label="Returns by period" rows={rows} rowKey={(r) => r.period} columns={cols} sort={false} grid />;
}

function PlansTable({ plans }: { plans: FundPlan[] }) {
  const cols: Column<FundPlan>[] = [
    { key: "o", header: "Plan and option", rowHeader: true, wrap: true, cell: (p) => <>{p.plan ? `${p.plan[0].toUpperCase()}${p.plan.slice(1)}` : "–"}<span className="k-sub-line">{p.option || "–"}</span></> },
    { key: "n", header: "NAV", numeric: true, sortValue: (p) => p.nav, cell: (p) => <>{price(p.nav, "INR")}{p.date && <span className="k-sub-line">{fmtDate(p.date)}</span>}</> },
    { key: "c", header: "Scheme code", numeric: true, cell: (p) => p.code },
    { key: "l", header: "Launched", numeric: true, sortValue: (p) => p.launch, cell: (p) => (p.launch ? fmtDate(p.launch) : "–") },
  ];
  return <DataTable label="Plans and options" rows={plans} rowKey={(p) => p.code} columns={cols} stack />;
}

function HoldingsCard({ v, rate }: { v: Fund; rate: number | null }) {
  const h = v.holdings;
  const houses = v.coverage.houses.map((x) => x.name).join(", ");
  if (!h) {
    return (
      <Card id="fund-holdings">
        <CardHead title="Stocks the fund holds" />
        <p className="k-small k-muted">This fund house's monthly portfolio isn't read by StratLab yet. Portfolios are read for {houses} funds so far: each fund house publishes its own, in its own layout.</p>
      </Card>
    );
  }
  const cols: Column<Holding>[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, sortValue: (r) => r.name,
      cell: (r) => <>{r.symbol ? <Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}`}>{r.name}</Link> : r.name}<span className="k-sub-line">{r.industry || "–"}</span></> },
    { key: "p", header: "% of the fund", numeric: true, sortValue: (r) => r.pct, csv: (r) => r.pct, csvHeader: "% of net assets",
      cell: (r) => <>{`${r.pct.toFixed(2)}%`}{r.prev_pct != null && v.full && <span className="k-sub-line">was {r.prev_pct.toFixed(2)}%</span>}</> },
    ...(v.full ? [
      { key: "v", header: "Market value", numeric: true, sortValue: (r: Holding) => r.value_lakh ?? null, csv: (r: Holding) => r.value_lakh ?? null, csvHeader: "Market value (₹ lakh)",
        cell: (r: Holding) => (r.value_lakh == null ? "–" : <>{inrCompact(fromLakh(r.value_lakh))}{rate ? <span className="k-sub-line">{aboutUsdBig(fromLakh(r.value_lakh), rate)}</span> : null}</>) },
      { key: "q", header: "Shares", numeric: true, sortValue: (r: Holding) => r.qty ?? null, cell: (r: Holding) => (r.qty == null ? "–" : Math.round(r.qty).toLocaleString("en-IN")) },
      { key: "c", header: `Since ${monthName(h.prev_month)}`, numeric: true, sortValue: (r: Holding) => r.qty_change ?? null, csv: (r: Holding) => r.qty_change ?? null, csvHeader: "Change in shares",
        cell: (r: Holding) => <><Signed value={changeSign(r.change)}>{changeWords(r.change, r.qty_change)}</Signed>{r.restated && <span className="k-sub-line">after a bonus or split</span>}</> },
    ] : []),
  ];
  return (
    <Card id="fund-holdings">
      <CardHead title={`Stocks the fund held at the end of ${monthName(h.month)}`}
        info="From the fund house's monthly portfolio: listed Indian shares only, each as a % of the fund's net assets. A change is in shares, not in %, since a % moves with the price." />
      <p className="k-small"><b>{h.equity_pct.toFixed(2)}%</b> of the fund in {h.total_rows} listed Indian companies on {fmtDate(h.as_of)}; the rest is in other assets (cash, bonds, shares listed abroad).
        {h.url && <> <a className="link" href={safeHref(h.url)} target="_blank" rel="noopener noreferrer">{h.house}'s file ↗</a></>}</p>
      {v.full && h.counts && h.prev_month && <p className="k-small k-muted">Since {monthName(h.prev_month)}: {h.counts.added ?? 0} added shares, {h.counts.cut ?? 0} cut, {h.counts.new ?? 0} new, {h.counts.exited ?? 0} no longer held, {h.counts.same ?? 0} unchanged.</p>}
      <DataTable csv={v.full ? { name: `${v.name} holdings` } : undefined} label="Holdings" rows={h.rows} rowKey={(r) => r.isin} columns={cols} stack />
      {v.full && h.exited.length > 0 && <p className="k-small"><span className="k-muted">Held at the end of {monthName(h.prev_month)}, not at the end of {monthName(h.month)}:</span>{" "}
        {h.exited.map((x) => `${x.name} (${x.prev_pct.toFixed(2)}%)`).join("; ")}</p>}
      {!v.full && <PlanNote plan="basic">The largest {v.free_rows} of {h.total_rows} holdings are shown. Every holding, with the change in shares since the month before, is on the {v.plan_name} plan.</PlanNote>}
      <CardNote><p>{v.coverage.note}</p></CardNote>
    </Card>
  );
}

export default FundPage;
