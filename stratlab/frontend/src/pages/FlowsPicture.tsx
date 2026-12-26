import { useMemo } from "react";
import { flowFacts, flowTurn, type FlowRow, type FlowStep } from "../lib/flows";
import { crore, dayName, netWords, WHO_COLOUR, type CashPoint, type Summary } from "../lib/positioning";
import { fmtDate } from "../lib/format";
import { Card, Signed } from "../components/kit";
import { DayPlot, Facts, FigureStrip, Pick, SideBars, ViewControls } from "../components/viz";
import "./flows.css";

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

export function FlowsPicture({ points, of, rows, latest, view, set, picked, off }: { /** the days that match, oldest first; null while they load */ points: CashPoint[] | null; /** how many days the time range has */ of: number; rows: FlowRow[]; latest: Cash; view: FlowsChoices; set: (v: Partial<FlowsChoices>) => void;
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
  const net = (v: number | null | undefined) => (v == null ? "–" : <Signed value={v}>{crore(v, true)}</Signed>);
  const wait = points === null;
  return (
    <Card label="What foreign and Indian funds bought and sold" testId="flows-picture" className="viz-card">
      <div className="viz-sides">
        <div className="viz-part">
          <div className="viz-headline"><h2>{wait ? "Added up" : <><span data-testid="fl-count">{picked ? `${points.length} of ${of} days` : `${of} days`}</span> added up{picked ? "" : ` since ${from}`}</>}</h2>
            <ViewControls><Pick label="Show" value={view.who} fallback="both" options={WHO} onChange={(who) => set({ who })} testId="fl-who" /></ViewControls></div>
          {off ? <p className="k-note fl-sum">{off}</p> : <DayPlot testId="fl-sum" className="fl-sum" days={days} lines={lines} label={`Net buying added up day by day${from ? ` since ${from}` : ""}: foreign funds ${crore(x.fii, true)}, Indian funds ${crore(x.dii, true)}`}
            tip={(n) => <Facts name={dayName(run[n].day)} rows={[["Foreign funds, so far", crore(run[n].a, true)], ["Indian funds, so far", crore(run[n].b, true)], ["Foreign funds that day", crore(run[n].p.fii, true)], ["Indian funds that day", crore(run[n].p.dii, true)]]} />} />}
        </div>
        <div className="fl-facts">
          <div><small>{latest.as_of ? dayName(latest.as_of) : "The latest day"}</small><b>{net(latest.fii?.net)} and {net(latest.dii?.net)}</b><small>Foreign funds, Indian funds</small></div>
          <div><small>Days foreign funds sold</small><b data-testid="fl-sold">{wait || off ? "–" : `${x.sold} of ${x.n}`}</b></div>
          <div><small>Days Indian funds bought all they sold</small><b data-testid="fl-covered">{wait || off ? "–" : `${x.covered} of ${x.sold}`}</b></div>
        </div>
      </div>
      {!off && <div className="viz-part">
        <div className="viz-headline"><h2>Every {by}</h2><span className="k-note">{i && <span className={`viz-key box ${WHO_COLOUR.dii.tone}`}>Indian funds</span>}{f && <span className={`viz-key box ${WHO_COLOUR.fii.tone}`}>Foreign funds</span>}<span className="fl-way">Above the line bought, below sold</span></span>
          <ViewControls label="How the days are added up"><Pick label="A bar for each" value={view.by} fallback="day" options={STEPS} onChange={(v) => set({ by: v })} testId="fl-by" /></ViewControls></div>
        <DayPlot testId="fl-bars" className="fl-bars" days={steps} bars={bars} label={`Net buying for each ${by}: Indian funds and foreign funds, ${rows.length} ${by}s`}
          tip={(n) => <Facts name={stepName(rows[n], by)} rows={[["Foreign funds", crore(rows[n].fii, true)], ["Indian funds", crore(rows[n].dii, true)], ["Both", crore(rows[n].both, true)], ...(by === "day" ? [] : [["Trading days", String(rows[n].days)] as [string, string]])]} />} />
      </div>}
      {!off && <FigureStrip label="The days in figures" figures={[
        { label: "Foreign funds, net", value: wait ? "–" : crore(x.fii, true), note: `over ${x.n} days` }, { label: "Indian funds, net", value: wait ? "–" : crore(x.dii, true), note: `over ${x.n} days` }, { label: "Both, net", value: wait ? "–" : crore(x.fii + x.dii, true), note: `over ${x.n} days` },
        { label: "Foreign funds' largest day of buying", value: x.most && x.most.fii! > 0 ? crore(x.most.fii) : "–", note: x.most && x.most.fii! > 0 ? dayName(x.most.day) : "none in these days" }, { label: "Their largest day of selling", value: x.least && x.least.fii! < 0 ? crore(-x.least.fii!) : "–", note: x.least && x.least.fii! < 0 ? dayName(x.least.day) : "none in these days" },
        { label: "Foreign funds, latest run", value: x.run ? `${x.run.n} ${x.run.n === 1 ? "day" : "days"}` : "–", note: x.run ? `of ${x.run.sold ? "selling" : "buying"}${picked ? ", of these days" : " in a row"}` : "" },
      ]} />}
    </Card>
  );
}

/** The latest day alone, for a plan without the recorded days: what each side bought and sold, as bars on one scale. */
export function LatestDay({ cash }: { cash: Cash }) {
  if (!cash.fii || !cash.dii) return null;
  const side = (name: string, tone: "orange" | "blue", n: NonNullable<Cash["fii"]>) => ({ name, tone, note: n.net == null ? "" : <Signed value={n.net}>{netWords(n.net).replace(/^n/, "N")}</Signed>,
    bars: [{ name: "Bought", value: n.buy, text: crore(n.buy) }, { name: "Sold", value: n.sell, text: crore(n.sell), light: true }] });
  return (
    <Card label="The latest day, drawn" testId="flows-picture" className="viz-card">
      <div className="viz-part"><div className="viz-headline"><h2>{dayName(cash.as_of)}: bought and sold</h2></div>
        <SideBars sides={[side("Foreign funds", WHO_COLOUR.fii.tone, cash.fii), side("Indian funds", WHO_COLOUR.dii.tone, cash.dii)]} />
      </div>
    </Card>
  );
}
