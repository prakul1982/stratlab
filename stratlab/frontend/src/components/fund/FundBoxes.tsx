import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { fmtDate, inrCompact, pct, price } from "../../lib/format";
import { periodDays } from "../../lib/fundBook";
import { eachMonth, yearMoves, yearWords } from "../../lib/fundYears";
import { monthName, periodName, type FundPlan, type SameShares as Same, type SameSharesRow } from "../../lib/funds";
import { BehindPart, Key, Lines, Pick } from "../viz";
import { DataTable, PlanNote, Skeleton, type Column } from "../kit";
import { FactBoxes, GainBars, PARTS, SplitBar } from "../kit/blocks";
import { BarCell } from "../invest/BarCell";
import { Figures } from "../invest/Figures";
import { useNavs } from "./useNavs";

/* What a fund's own page opens in its boxes (the redesign, 88): money put in each month, its good and bad years, the funds with the same shares, and where its money is. */

const per = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
const SUM = 10_000;
const dot = (i: number) => PARTS[i] ?? "grey";
export interface Place { id: string; name: string; pct: number; before: number | null; lines: number }
/** Where the money is: one bar of the whole, and a line for each part with the month before beside it. */
export function WhereMoney({ parts }: { parts: Place[] }) {
  const list = parts.filter((p) => p.pct > 0).sort((a, b) => b.pct - a.pct);
  return (
    <>
      <SplitBar label="Where the money is" parts={list.map((p, i) => ({ id: p.id, name: p.name, value: p.pct, tint: dot(i) }))} />
      <ul className="fund-where" aria-label="Where the money is">
        {list.map((p, i) => <li key={p.id} data-id={p.id}><i className="kb-dot" data-tint={dot(i)} aria-hidden="true" /><span>{p.name}<small>{p.lines.toLocaleString("en-IN")} {p.lines === 1 ? "line" : "lines"}</small></span>
          {p.before != null && <em>{per(p.before)} before</em>}<b>{per(p.pct)}</b></li>)}
      </ul>
    </>
  );
}

/** ₹10,000 put in on the first day of each month, from the plan's own NAVs. */
export function EachMonth({ fund, plan }: { fund: string; plan: FundPlan }) {
  const choices = ["1y", "3y", "5y", "10y"].filter((p) => !plan.launch || !plan.date || (periodDays(p, plan.date, null)?.start ?? "") >= plan.launch), first = choices.includes("5y") ? "5y" : plan.launch ? "since" : choices[choices.length - 1] ?? "1y";
  const [period, setPeriod] = useState(first);
  const span = useMemo(() => periodDays(period, plan.date ?? "", plan.launch ?? null), [period, plan.date, plan.launch]);
  const { got, word } = useNavs(fund, plan.code, span), m = useMemo(() => (got ? eachMonth(got.points, SUM) : null), [got]);
  const rs = (n: number) => inrCompact(n);
  return (
    <BehindPart testId="fund-monthly" label="₹10,000 put in each month" tools={<Pick label="Over" value={period} fallback={first} onChange={setPeriod} options={[...choices.map((p) => ({ value: p, label: periodName(p) })), ...(plan.launch ? [{ value: "since", label: "Since launch" }] : [])]} />}>
      {!m ? (word ? <p className="k-muted" role="status">{word}</p> : <p className="k-muted">No NAVs were published over these days.</p>) : <>
        <Figures testId="fund-monthly-figures" label="Money put in each month" cols={4} figures={[
          { label: "Put in", value: rs(m.in), note: `${m.times} times, from ${fmtDate(m.days[0])}` }, { label: "Worth", value: rs(m.now), note: `on ${fmtDate(m.days[m.days.length - 1])}` },
          { label: "Gain", value: `${m.gain < 0 ? "−" : "+"}${rs(Math.abs(m.gain))}`, note: `${pct((m.gain / m.in) * 100, 1)} of what went in`, tone: m.gain < 0 ? "down" : "up" },
          { label: "A year", value: m.yearly == null ? "–" : pct(m.yearly, 1), note: m.yearly == null ? "under a year of money" : "each sum from its own day", tone: m.yearly == null ? undefined : m.yearly < 0 ? "down" : "up" }]} />
        <div className="nav-box"><Lines days={m.days} lines={[{ id: "worth", name: "Worth", values: m.worth, tone: "s1", fill: true }, { id: "put", name: "Put in", values: m.put, tone: "muted", dash: true }]} fmt={(n) => price(n, "INR")} mark={rs} label="What the money put in each month was worth, day by day" testId="fund-monthly-lines" /></div>
        <Key items={[{ tone: "blue", shape: "bar", text: "What it was worth" }, { tone: "muted", shape: "mark", text: "What had been put in" }]} />
        <p className="k-note">₹10,000 on the first NAV of each month, {plan.plan} plan{plan.option ? `, ${plan.option.toLowerCase()} option` : ""}, before stamp duty, exit load and tax. It is what happened, not what comes next.{!/growth/i.test(plan.option) && " This option pays income out, which isn't counted here."}</p></>}
    </BehindPart>
  );
}

/** Each calendar year's change, a bar each. */
export function GoodYears({ fund, plan, index }: { fund: string; plan: FundPlan; index: string | null }) {
  const span = useMemo(() => periodDays(plan.launch ? "since" : "10y", plan.date ?? "", plan.launch ?? null), [plan.date, plan.launch]);
  const { got, word } = useNavs(fund, plan.code, span), moves = useMemo(() => (got ? yearMoves(got.points, plan.date ?? "") : []), [got, plan.date]);
  if (!moves.length) return <p className="k-muted" role="status">{word ?? "No NAVs were published over these days."}</p>;
  return (
    <div className="fund-years" data-testid="fund-years">
      <h3>{yearWords(moves)}</h3>
      <GainBars label="Change in each year" rows={moves.map((m) => ({ id: m.year, name: m.year, sub: m.part === "first" ? `from ${fmtDate(m.from)}` : m.part === "now" ? `to ${fmtDate(m.to)}` : undefined, value: m.pct, text: pct(m.pct, 1) }))} />
      <p className="k-note">From the last NAV of one year to the last of the next, {plan.plan} plan. {index ? `The daily figures of its index, ${index}, aren't read here, so the years stand alone: the fund against its index over 1, 3, 5 and 10 years is in the picture.` : ""}</p>
    </div>
  );
}

/** The funds that hold the same companies, the closest first. */
export function SameShares({ fund, name }: { fund: string; name: string }) {
  const [d, setD] = useState<Same | null>(null), [error, setError] = useState(false);
  useEffect(() => { let live = true; setD(null); setError(false); api<Same>(`/invest/funds/${encodeURIComponent(fund)}/same-shares`).then((x) => { if (live) setD(x); }).catch(() => { if (live) setError(true); }); return () => { live = false; }; }, [fund]);
  if (error) return <p className="k-muted" role="status">The other funds couldn't be read just now. Try again in a while.</p>;
  if (!d) return <Skeleton label="Reading the other funds" lines={5} />;
  if (!d.available || !d.rows.length) return <p className="k-muted">No fund read by StratLab holds a company this one holds. Portfolios are read for {d.coverage.houses.map((x) => x.name).join(", ")} funds so far.</p>;
  const cols: Column<SameSharesRow>[] = [
    { key: "f", header: "Fund", rowHeader: true, wrap: true, sortValue: (r) => r.fund, csv: (r) => r.fund, cell: (r) => <>{r.id ? <Link className="link" to={`/invest/funds/${r.id}`}>{r.fund}</Link> : r.fund}<span className="k-sub-line">{r.house}</span></> },
    { key: "c", header: "The same in both", numeric: true, sortValue: (r) => r.in_common, csv: (r) => r.in_common, csvHeader: "Share of the fund that is the same (%)", cell: (r) => <BarCell pct={d.equity_pct ? (r.in_common / d.equity_pct) * 100 : 0} tint="green">{per(r.in_common)}</BarCell> },
    { key: "n", header: "Companies in both", numeric: true, sortValue: (r) => r.companies, csv: (r) => r.companies, cell: (r) => r.companies.toLocaleString("en-IN") },
    { key: "o", header: "It holds", numeric: true, sortValue: (r) => r.its_companies, csv: (r) => r.its_companies, csvHeader: "Companies it holds", cell: (r) => `${r.its_companies.toLocaleString("en-IN")} ${r.its_companies === 1 ? "company" : "companies"}` },
    { key: "m", header: "At the end of", sortValue: (r) => r.month, csv: (r) => r.month, cell: (r) => monthName(r.month) },
  ];
  return (
    <div className="fund-same-list" data-testid="fund-same">
      <DataTable label="Funds with the same shares" rows={d.rows} rowKey={(r) => `${r.house}-${r.fund}`} columns={cols} stack />
      {!d.full && d.total_rows > d.rows.length && <PlanNote plan="basic">The {d.free_rows} closest are named of {d.total_rows.toLocaleString("en-IN")}. All of them are on the {d.plan_name} plan.</PlanNote>}
      <FactBoxes label="How to read it" facts={[
        { icon: "layers", tint: "blue", text: <>Of each company both funds hold, the smaller of the two shares counts, and they are added up: {per(d.rows[0].in_common)} of {name} is the same as in {d.rows[0].fund}.</> },
        { icon: "building", tint: "grey", text: `Listed Indian shares only, among the ${d.read!.toLocaleString("en-IN")} other funds read: those of ${d.coverage.houses.map((x) => x.name).join(", ")}.` }]} />
    </div>
  );
}
