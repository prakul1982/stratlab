import { useMemo } from "react";
import { flowFacts, flowTurn, type FlowRow, type FlowStep } from "../lib/flows";
import { crore, dayName, WHO_COLOUR, type CashPoint, type Summary } from "../lib/positioning";
import { arrowOf, fmtDate } from "../lib/format";
import { Card, Signed } from "../components/kit";
import { DayPlot, Facts, Pick, ViewControls } from "../components/viz";
import "./flows.css";
import { Figures } from "../components/invest/Figures";
import { IconSquare, SplitBar } from "../components/kit/blocks";

/* Flows' picture (Release 241): what foreign and Indian funds bought and sold, added up from the first day shown; each day, week or month as a pair of bars. */

type Cash = Summary["cash"];
export const FLOWS_VIEW = { range: "", kind: "all", min: "0", by: "day", who: "both" };
export type FlowsChoices = typeof FLOWS_VIEW;
const STEPS: { value: FlowStep; label: string }[] = [{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }];
const WHO = [{ value: "both", label: "Both" }, { value: "f", label: "Foreign funds" }, { value: "i", label: "Indian funds" }];
export const FLOWS_ALLOWED = { by: STEPS.map((s) => s.value), who: WHO.map((s) => s.value) };

const short = (iso: string) => fmtDate(iso.slice(0, 10)).replace(/ \d{4}$/, "");
/** A row's own name: its day, its week, or its month. */
export function stepName(r: FlowRow, by: FlowStep): string {
  return by === "day" ? dayName(r.day) : by === "month" ? new Date(`${r.day.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }) : r.first === r.day ? dayName(r.day) : `${short(r.first)} to ${dayName(r.day)}`;
}

/** The days shown in one sentence. */
export function flowsLead(points: CashPoint[], picked: boolean): string | null {
  if (points.length < 2) return null;
  const x = flowFacts(points), side = (v: number) => `${v < 0 ? "sold" : "bought"} ${crore(Math.abs(v))}`, turn = picked ? null : flowTurn(points);
  const over = picked ? `Over the ${points.length} days that match, foreign funds ${side(x.fii)} of Indian shares, net, and Indian funds ${side(x.dii)}.` : `Since ${short(points[0].day)} they ${side(x.fii)} of Indian shares, net, and Indian funds ${side(x.dii)}.`;
  return turn ? `Foreign funds ${turn}. ${over}` : picked ? over : over.replace(" they ", " foreign funds have ");
}

/** The latest day in one sentence, when there are too few days to say more: a plan without the recorded days, or the first of them. */
export function latestLead(c: Cash): string | null {
  if (c.fii?.net == null || c.dii?.net == null) return null;
  const f = c.fii.net, d = c.dii.net, did = (v: number) => (v < 0 ? "sold" : "bought");
  return `${c.as_of ? `On ${short(c.as_of)}` : "On the latest day"} foreign funds ${did(f)} ${crore(Math.abs(f))} of Indian shares, net, and Indian funds ${did(d)} ${crore(Math.abs(d))}.`;
}

export function FlowsPicture({ points, of, rows, view, set, picked, off }: { /** the days that match, oldest first; null while they load */ points: CashPoint[] | null; /** how many days the time range has */ of: number; rows: FlowRow[]; view: FlowsChoices; set: (v: Partial<FlowsChoices>) => void;
  /** a filter leaves days out */ picked: boolean; /** the days couldn't be read */ off?: string }) {
  const by = view.by as FlowStep, f = view.who !== "i", i = view.who !== "f";
  const x = useMemo(() => flowFacts(points ?? []), [points]);
  const run = useMemo(() => {
    let a = 0, b = 0;
    return (points ?? []).map((p) => ({ day: p.day, a: (a += p.fii ?? 0), b: (b += p.dii ?? 0), p }));
  }, [points]);
  const lines = useMemo(() => [...(f ? [{ values: run.map((r) => r.a), tone: WHO_COLOUR.fii.tone, area: true, end: "Foreign funds", sub: crore(run[run.length - 1]?.a, true) }] : []), ...(i ? [{ values: run.map((r) => r.b), tone: WHO_COLOUR.dii.tone, area: true, end: "Indian funds", sub: crore(run[run.length - 1]?.b, true) }] : [])], [run, f, i]);
  const bars = useMemo(() => [...(i ? [{ values: rows.map((r) => r.dii), tone: WHO_COLOUR.dii.tone }] : []), ...(f ? [{ values: rows.map((r) => r.fii), tone: WHO_COLOUR.fii.tone }] : [])], [rows, f, i]);
  const days = useMemo(() => (points ? run.map((r) => r.day.slice(0, 10)) : null), [points, run]), steps = useMemo(() => (points ? rows.map((r) => r.day.slice(0, 10)) : null), [points, rows]);
  const from = points?.length ? short(points[0].day) : "";
  const way = (v: number) => (v > 0 ? "up" : v < 0 ? "down" : undefined) as "up" | "down" | undefined;
  const wait = points === null;
  return (
    <Card label="What foreign and Indian funds bought and sold" testId="flows-picture" className="viz-card inv-board">
      {!off && <Figures label="The days in figures" wait={wait ? 4 : 0} figures={[
        { label: "Foreign funds, net", value: crore(x.fii, true), tone: way(x.fii), note: `${x.n} ${x.n === 1 ? "day" : "days"}${from ? `, since ${from}` : ""}`, icon: "wallet", tint: x.fii < 0 ? "red" : "green" }, { label: "Indian funds, net", value: crore(x.dii, true), tone: way(x.dii), note: `over ${x.n} days`, icon: "wallet", tint: x.dii < 0 ? "red" : "green" },
        { label: "Both together", value: crore(x.fii + x.dii, true), tone: way(x.fii + x.dii), note: `over ${x.n} days`, icon: "pulse", tint: "blue" },
        { label: "Days foreign funds sold", value: <span data-testid="fl-sold">{x.sold} of {x.n}</span>, note: <>Indian funds bought it all on <span data-testid="fl-covered">{x.covered}</span></>, icon: "calendar", tint: "orange" },
      ]} />}
      <div className="viz-part">
        <div className="viz-headline"><h2>{wait ? "Added up" : <><span data-testid="fl-count">{picked ? `${points.length} of ${of} days` : `${of} days`}</span> added up{picked ? "" : ` since ${from}`}</>}</h2>
          <ViewControls><Pick label="Show" value={view.who} fallback="both" options={WHO} onChange={(who) => set({ who })} testId="fl-who" /></ViewControls></div>
        {off ? <p className="k-note fl-sum">{off}</p> : <DayPlot testId="fl-sum" className="fl-sum" days={days} lines={lines} label={`Net buying added up day by day${from ? ` since ${from}` : ""}: foreign funds ${crore(x.fii, true)}, Indian funds ${crore(x.dii, true)}`}
          tip={(n) => <Facts name={dayName(run[n].day)} rows={[["Foreign funds, so far", crore(run[n].a, true)], ["Indian funds, so far", crore(run[n].b, true)], ["Foreign funds that day", crore(run[n].p.fii, true)], ["Indian funds that day", crore(run[n].p.dii, true)]]} />} />}
      </div>
      {!off && <div className="viz-part">
        <div className="viz-headline"><h2>Every {by}</h2><span className="k-note">{i && <span className={`viz-key box ${WHO_COLOUR.dii.tone}`}>Indian funds</span>}{f && <span className={`viz-key box ${WHO_COLOUR.fii.tone}`}>Foreign funds</span>}<span className="fl-way">Above the line bought, below sold</span></span>
          <ViewControls label="How the days are added up"><Pick label="A bar for each" value={view.by} fallback="day" options={STEPS} onChange={(v) => set({ by: v })} testId="fl-by" /></ViewControls></div>
        <DayPlot testId="fl-bars" className="fl-bars" days={steps} bars={bars} label={`Net buying for each ${by}: Indian funds and foreign funds, ${rows.length} ${by}s`}
          tip={(n) => <Facts name={stepName(rows[n], by)} rows={[["Foreign funds", crore(rows[n].fii, true)], ["Indian funds", crore(rows[n].dii, true)], ["Both", crore(rows[n].both, true)], ...(by === "day" ? [] : [["Trading days", String(rows[n].days)] as [string, string]])]} />} />
        <Figures label="The largest days and the latest run" testId="fl-days-figures" cols={3} wait={wait ? 3 : 0} figures={[
          { label: "Largest day of buying", value: x.most && x.most.fii! > 0 ? crore(x.most.fii) : "–", tone: x.most && x.most.fii! > 0 ? "up" : undefined, note: x.most && x.most.fii! > 0 ? `foreign funds, ${dayName(x.most.day)}` : "none in these days", icon: "upload", tint: "green" },
          { label: "Largest day of selling", value: x.least && x.least.fii! < 0 ? crore(-x.least.fii!) : "–", tone: x.least && x.least.fii! < 0 ? "down" : undefined, note: x.least && x.least.fii! < 0 ? `foreign funds, ${dayName(x.least.day)}` : "none in these days", icon: "download", tint: "red" },
          { label: "Foreign funds, latest run", value: x.run ? `${x.run.n} ${x.run.n === 1 ? "day" : "days"}` : "–", note: x.run ? `of ${x.run.sold ? "selling" : "buying"}${picked ? ", of these days" : " in a row"}` : "", icon: "list", tint: "blue" },
        ]} />
      </div>}
    </Card>
  );
}

/** The latest day: what each side bought and sold as the two parts of one bar, with the net beside its name. */
export function LatestDay({ cash }: { cash: Cash }) {
  const side = (id: "fii" | "dii", name: string, short: string, n: NonNullable<Cash["fii"]>) => {
    const t = n.net == null ? "–" : crore(n.net, true), a = n.net == null ? "" : arrowOf(n.net, t);
    return (
      <section key={id} className="fl-side" data-testid={`fl-${id}`} aria-label={`${name} (${short})`}>
        <header><IconSquare icon={id === "fii" ? "globe" : "bank"} tint={id === "fii" ? "orange" : "blue"} /><h3>{name} <small>{short}</small></h3><p><small>Net</small> <Signed value={n.net ?? 0}>{`${a ? `${a} ` : ""}${t}`}</Signed></p></header>
        <SplitBar label={`${name}, bought and sold`} parts={[{ id: "buy", name: "Bought", value: n.buy ?? 0, tint: "green" }, { id: "sell", name: "Sold", value: n.sell ?? 0, tint: "red" }]} />
        <p className="fl-ends"><span><small>Bought</small> <b>{crore(n.buy)}</b></span><span><small>Sold</small> <b>{crore(n.sell)}</b></span></p>
      </section>);
  };
  return <div className="fl-sides">{cash.fii && side("fii", "Foreign funds", "FII/FPI", cash.fii)}{cash.dii && side("dii", "Indian funds", "DII", cash.dii)}</div>;
}
