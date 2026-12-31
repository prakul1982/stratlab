import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { factWords, TYPES, type CalRow, type CalType } from "../../lib/calendarRows";
import { CAL_ORDER, dayLines, KIND, KIND_MANY, spanName, type DayCell, type Grid } from "../../lib/calendarWeeks";
import { fmtDate } from "../../lib/format";
import { shortName } from "../../lib/ipoView";
import { CardHead, TitleNote } from "../kit";
import { BoxRow, EmptyBox, Tag } from "../kit/blocks";
import { useScrolls } from "../kit/blocks/parts";
import { DayRows, type DayRow } from "../DayList";
import { Pick } from "../viz";
import { KIND_LOOK } from "./CalBoxes";

/* The days ahead as boxes, and one day read under them (picture 48, approved 29 Dec 2026). */
export const KIND_LONG: Record<CalType, string> = { event: "Market events and expiries", results: "Results", action: "Dividends and splits", ipo: "IPOs", call: "Company calls and meets", money: "My money dates" };
const KIND_LINE: Record<CalType, string> = { event: "Market event", results: "Results day", action: "Corporate action", ipo: "IPO", call: "Company call", money: "My money date" };
const said = (name: string) => shortName(name).replace(/^Index changes take effect:/, "Index changes:");
const vars = (o: Record<string, number>) => o as CSSProperties;
const at = (d: string) => new Date(`${d}T12:00:00Z`);
const part = (d: string, o: Intl.DateTimeFormatOptions) => at(d).toLocaleDateString("en-GB", { ...o, timeZone: "UTC" }).replace("Sept", "Sep");

/** The two weeks: a box a day with its count, a bar of the kinds in it and its first lines. */
export function CalDays({ missed, grid, today, span, order, onOrder, picked, onPick, types }: { /** some dates couldn't be read: an empty day is then not said to have none */ missed?: boolean; grid: Grid; today: string; span: string; order: string; onOrder: (v: string) => void; picked: string | null; onPick: (day: string) => void; /** the kinds this view can hold */ types: CalType[] }) {
  return (
    <>
      <CardHead title={<>{spanName(today, span)} <TitleNote>press a day to read it below</TitleNote></>} actions={<Pick label="Order in a day" value={order} fallback="kind" onChange={onOrder} options={CAL_ORDER} />} />
      <div data-testid="cal-weeks" className="cal-weeks">
        {grid.lead.length > 0 && <ol className="cal-lead">{grid.lead.map((c) => <Day key={c.date} {...{ c, today, order, onPick, missed }} on={c.date === picked} />)}</ol>}
        <ol className="cal-grid" style={vars({ "--cols": grid.cols })}>{grid.cells.map((c) => <Day key={c.date} {...{ c, today, order, onPick, missed }} on={c.date === picked} />)}</ol>
      </div>
      {grid.left > 0 && <p className="k-note">{grid.left} week{grid.left === 1 ? "" : "s"} with nothing on file {grid.left === 1 ? "is" : "are"} left out.</p>}
      <ul className="cal-key" data-testid="viz-key" aria-label="What the colours mean">{TYPES_IN(types).map((k) => <li key={k}><i data-tint={KIND_LOOK[k].tint} aria-hidden="true" />{KIND_LONG[k]}</li>)}</ul>
    </>);
}
const TYPES_IN = (types: CalType[]) => KIND.filter((k) => TYPES.includes(k) && types.includes(k));

function Day({ c, today, order, on, onPick, missed }: { missed?: boolean; c: DayCell; today: string; order: string; on: boolean; onPick: (day: string) => void }) {
  const unread = c.count - c.rows.length, bar = KIND.map((k) => ({ k, n: c.rows.filter((r) => r.type === k).length + (k === "results" ? unread : 0) })).filter((x) => x.n > 0);
  return (
    <li>
      <button type="button" className="cal-day" data-day={c.date} data-none={c.count ? undefined : ""} aria-pressed={on} onClick={() => onPick(c.date)}
        aria-label={`${fmtDate(c.date, { weekday: true, year: false })}${c.date === today ? ", today" : ""}: ${c.count ? `${c.count.toLocaleString("en-IN")} date${c.count === 1 ? "" : "s"}, ${bar.map((x) => `${x.n} ${KIND_MANY[x.k][x.n === 1 ? 0 : 1]}`).join(", ")}` : missed ? "not all of it was read" : "nothing on file yet"}`}>
        <span className="cal-wd">{part(c.date, { weekday: "short" })}{c.date === today && <i>, today</i>}</span>
        <span className="cal-dn"><span><b>{Number(c.date.slice(8))}</b> <i>{part(c.date, { month: "short" })}</i></span>{c.count > 0 && <span className="cal-n">{c.count.toLocaleString("en-IN")}</span>}</span>
        <span className="cal-bar">{bar.map((x) => <i key={x.k} data-tint={KIND_LOOK[x.k].tint} style={vars({ flexGrow: x.n })} />)}</span>
        <span className="cal-lines">{c.count === 0 ? <span className="cal-nil">{missed ? "Not read" : "Nothing on file yet"}</span> : dayLines(c, order).map((l) => ("row" in l
          ? <span key={l.row.id} data-mine={l.row.mine ? "" : undefined}><i data-tint={KIND_LOOK[l.row.type].tint} /><span>{said(l.row.name)}</span>{l.row.tag ? <em>{l.row.tag}</em> : l.row.type === "results" && <em>results</em>}</span>
          : <span key={l.type}><i data-tint={KIND_LOOK[l.type].tint} /><span>{l.n.toLocaleString("en-IN")} {KIND_MANY[l.type][l.n === 1 ? 0 : 1]}</span></span>))}</span>
      </button>
    </li>);
}

const BOXED: CalType[] = ["event", "action", "money"], MOST_BOXES = 12;
const KINDED = { event: "market", action: "dividend", money: "own", results: "result", ipo: "ipo", call: "call" } as const;
/** One day, nothing cut: what moves the market, the dividends and the reader's own dates a box each, the companies' results, IPO steps and calls as rows with their time. Past a
 * dozen boxes a kind is rows too; a long day scrolls in its own block. */
export function CalDay({ cell, busy, missed }: { missed?: boolean; cell: DayCell; /** how many of the day are still being read */ busy: number }) {
  const scroll = useScrolls<HTMLDivElement>(), rows = cell.rows;
  useEffect(() => { scroll.current?.scrollTo({ top: 0 }); }, [cell.date]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!cell.count && missed) return <EmptyBox icon="calendar" tint="grey" name="Nothing was read for this day">Some dates couldn't be read just now. Press Try again above.</EmptyBox>;
  if (!cell.count) return <EmptyBox icon="calendar" tint="grey" name="Nothing on file yet for this day">A date further out is fuller as it comes nearer: most companies announce a results day one to three weeks before it.</EmptyBox>;
  const boxes = rows.filter((r) => BOXED.includes(r.type)), asBoxes = boxes.length <= MOST_BOXES, groups = KIND.filter((k) => (asBoxes ? !BOXED.includes(k) : true) && (rows.some((r) => r.type === k) || (k === "results" && busy > 0)));
  const yours = (r: CalRow): ReactNode => (r.mine ? <Tag tint="blue">Yours</Tag> : undefined);
  const line = (r: CalRow): DayRow => ({ id: r.id, date: r.date, kind: KINDED[r.type], ...KIND_LOOK[r.type], title: said(r.name), to: r.to, line: [r.line || r.detail || KIND_LINE[r.type], factWords(r)].filter(Boolean).join(", "), value: (r.value ?? r.fact?.[1]) && <span className="cal-at" data-none={r.value === "no time given" ? "" : undefined}>{r.value ?? r.fact![1]}</span>, tag: r.mine ? "Yours" : undefined });
  return (
    <div className="cal-one" ref={scroll} tabIndex={0} role="group" aria-label={`The dates of ${fmtDate(cell.date, { weekday: true, year: false })}`} data-testid="cal-day">
      {asBoxes && boxes.length > 0 && <div className="cal-facts">{boxes.map((r) => (
        <BoxRow key={r.id} {...KIND_LOOK[r.type]} name={said(r.name)} to={r.to} tags={yours(r)} below={r.fact && <span className="cal-fact"><span>{r.fact[0]}</span><b>{r.fact[1]}</b></span>}>{r.line || r.detail || KIND_LINE[r.type]}</BoxRow>))}</div>}
      {groups.map((k) => { const list = rows.filter((r) => r.type === k), n = list.length + (k === "results" ? busy : 0); return (
        <section key={k} className="cal-group" aria-label={KIND_LONG[k]}><header><h3>{KIND_LONG[k]}</h3><span>{n.toLocaleString("en-IN")}</span></header>
          <DayRows two rows={list.map(line)} label={KIND_LONG[k]} />{k === "results" && busy > 0 && <p className="k-note" role="status">Reading {busy.toLocaleString("en-IN")} more…</p>}</section>); })}
    </div>);
}

/** Brings the day's own card into sight when a press on a box above filled it below the screen. */
export function useShowBelow<T extends HTMLElement>(day: string | null) {
  const ref = useRef<T>(null), was = useRef(day);
  useEffect(() => {
    if (was.current === day || was.current === null) { was.current = day; return; }
    was.current = day;
    const top = ref.current?.getBoundingClientRect().top;
    if (top != null && top > window.innerHeight - 260) window.scrollBy({ top: top - window.innerHeight + 320, behavior: "smooth" });
  }, [day]);
  return ref;
}
