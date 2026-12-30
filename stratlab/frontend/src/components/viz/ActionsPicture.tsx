import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { shortName } from "../../lib/ipoView";
import { KIND_ORDER, actionDays, means, type ActionMark } from "../../lib/actionsLine";
import { fmtDate } from "../../lib/format";
import { ActionFigure, KIND_NAME, actionAside, exDay, type ActionKind, type CorpAction } from "../CorpActions";
import { Card } from "../kit";
import { BoxRow, DateTile, Tag, type Tint } from "../kit/blocks";
import { EvenGrid } from "../invest/EvenGrid";
import { ScrollList } from "../kit";
import { Key, Scroller, ViewControls, useSize } from "./index";
import "./actionsPicture.css";

/** A colour a kind, the same on the days, the date tiles and the key. */
const TINT: Record<ActionKind, Tint> = { dividend: "green", bonus: "blue", split: "purple", buyback: "gold", rights: "orange", demerger: "teal" };
const SIGN: Record<ActionKind, string> = { dividend: "₹", bonus: "+", split: "÷", buyback: "B", rights: "R", demerger: "D" };
const to = (region: string, symbol: string) => `/research/${region}/${encodeURIComponent(symbol)}`;
const across = (n: number) => ({ "--n": n } as CSSProperties);

export interface AheadCard extends CorpAction { /** the payment over the price now, in words */ pct: string | null; now: string | null }

/** The corporate actions page's picture (the redesign, 93): a box a day with a mark an action, and a card an action ahead with its exact terms. */
export function ActionsPicture({ marks, ahead, aheadTotal, onMore, today, region, cur, count, note, controls }: { /** every action the filters leave */ marks: ActionMark[]; /** the ones ahead read so far, in the page's order */ ahead: AheadCard[];
  aheadTotal: number; onMore: () => void; today: string; region: "IN" | "US"; cur: string; /** how many of all are shown, when a filter is set */ count?: ReactNode; /** why nothing is ahead */ note?: ReactNode; controls: ReactNode }) {
  const kinds = KIND_ORDER.filter((k) => marks.some((m) => m.kind === k));
  return (
    <Card className="viz-card inv-board" label="Ex-dates, gone by and ahead" testId="actions-picture">
      {marks.length > 0 && <section className="viz-part" aria-label="The ex-dates day by day">
        <header className="viz-headline"><h2>{span(marks, today)} at a glance</h2><span className="k-note">today is outlined; press a day to see its companies{count && <>. {count}</>}</span></header>
        <Days marks={marks} today={today} region={region} />
        <Key items={kinds.map((k) => ({ tint: TINT[k], shape: "bar" as const, text: KIND_NAME[k] }))} />
      </section>}
      <section className="viz-part" aria-label="What is ahead">
        <header className="viz-headline"><h2>Own the share before its ex-date to get it</h2><span className="k-note">{aheadTotal.toLocaleString("en-IN")} ahead</span><ViewControls label="The order of what is ahead">{controls}</ViewControls></header>
        {ahead.length > 0 && <ScrollList label="What is ahead" onEnd={ahead.length < aheadTotal ? onMore : undefined}>
          <EvenGrid cols={3} label="What is ahead" testId="act-cards">{ahead.map((a) => <Ahead key={a.id} a={a} today={today} cur={cur} />)}</EvenGrid></ScrollList>}
        {note && <p className="k-note">{note}</p>}
      </section>
    </Card>
  );
}

/** "Three weeks", "Six weeks": how long the days drawn run. */
const COUNT = ["", "One week", "Two weeks", "Three weeks", "Four weeks", "Five weeks", "Six weeks", "Seven weeks", "Eight weeks"];
function span(marks: ActionMark[], today: string): string {
  const at = [today, ...marks.map((m) => m.ex_date.slice(0, 10))].sort(), days = Math.round((Date.parse(at[at.length - 1]) - Date.parse(at[0])) / 864e5) + 1;
  return COUNT[Math.max(1, Math.round(days / 7))] ?? `${fmtDate(at[0], { year: false })} to ${fmtDate(at[at.length - 1], { year: false })}`;
}

function Ahead({ a, today, cur }: { a: AheadCard; today: string; cur: string }) {
  const aside = actionAside(a, cur), said = aside && !a.text.includes(aside.replace(/\.00$/, ""));
  return (
    <article className="act-card" data-id={a.id}>
      <BoxRow lead={<DateTile date={a.ex_date} tint={TINT[a.kind]} />} name={shortName(a.name ?? a.symbol)} to={to(a.region, a.symbol)} tags={a.mine ? <Tag tint="blue">Yours</Tag> : undefined}
        below={<div className="act-pay"><b><ActionFigure a={a} cur={cur} /></b><span>{means(a.kind, a.pct)}{a.now ? (a.pct ? `, ${a.now}` : `, share at ${a.now}`) : ""}</span></div>}>
        <span title={a.purpose ? `As the company filed it: ${a.purpose}` : undefined}>{a.text}{a.ex_date === today ? ", today" : ""}</span>
        {said && <span className="act-said">{aside}</span>}{a.now_note && <span className="act-said">{a.now_note}</span>}
        <span className="act-said">{a.record_date ? (a.record_date === a.ex_date ? "Record date the same day" : `Record date ${exDay(a.record_date)}`) : "Record date not given"}{a.pay_date ? `, paid ${exDay(a.pay_date)}` : ""}</span>
      </BoxRow>
    </article>
  );
}

const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
/** A box a day, its actions as marks in their kind's colour; a day with actions is a button that lists them under the days. */
function Days({ marks, today, region }: { marks: ActionMark[]; today: string; region: "IN" | "US" }) {
  const [box, { w }] = useSize<HTMLDivElement>(), [on, setOn] = useState<string | null>(null);
  const got = useMemo(() => actionDays(marks, today, Math.floor(w / 48)), [marks, today, w]), hit = got?.days.find((d) => d.date === on && d.acts.length);
  const sign = (k: ActionKind) => (k === "dividend" && region === "US" ? "$" : SIGN[k]);
  return (
    <div className="act-days" ref={box} data-testid="actions-line" data-n={got ? marks.length : 0}>
      {got && <div className="act-grid" data-weeks={got.weeks ? "" : undefined} style={across(got.cols)}>
        {got.weeks && Array.from({ length: got.cols }, (_, i) => <span key={i} className="act-wd" aria-hidden="true">{WEEK[i % 7]}</span>)}
        {got.days.map((d) => {
          const inside = <><span>{d.month ? fmtDate(d.date, { year: false }) : d.day}</span>{d.marks.map((m, i) => <i key={i} data-tint={TINT[m.kind]} data-n={m.n}>{sign(m.kind)}{m.n > 1 && <b>{m.n}</b>}</i>)}</>;
          const state = { "data-today": d.date === today ? "" : undefined, "data-off": d.weekend || d.out ? "" : undefined, "data-on": hit === d ? "" : undefined };
          return d.acts.length ? <button key={d.date} type="button" className="act-day" {...state} aria-expanded={hit === d} aria-label={`${exDay(d.date)}: ${d.acts.length} action${d.acts.length === 1 ? "" : "s"}`} onClick={() => setOn(hit === d ? null : d.date)}>{inside}</button>
            : <div key={d.date} className="act-day" {...state}>{inside}</div>;
        })}
      </div>}
      {hit && <div className="act-hit" role="status"><h3>{exDay(hit.date)}{hit.date === today ? ", today" : ""}</h3>
        <Scroller high={300} label={`Ex-date ${exDay(hit.date)}`}><EvenGrid cols={3} label={`Ex-date ${exDay(hit.date)}`}>{hit.acts.map((m) => (
          <BoxRow key={m.id} lead={<span className="act-sign" data-tint={TINT[m.kind]} aria-hidden="true">{sign(m.kind)}</span>} name={m.name ? shortName(m.name) : m.symbol} to={to(region, m.symbol)} tags={m.mine ? <Tag tint="blue">Yours</Tag> : undefined}>
            {m.text}{m.record_date && m.record_date !== m.ex_date ? `, record date ${exDay(m.record_date)}` : ""}</BoxRow>))}</EvenGrid></Scroller></div>}
    </div>
  );
}
