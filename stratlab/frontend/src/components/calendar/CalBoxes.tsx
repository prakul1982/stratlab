import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import type { CalRow, CalType } from "../../lib/calendarRows";
import { CAL_SHOWS, type CalShow } from "../../lib/calendarShow";
import { windowOf } from "../../lib/calendarWeeks";
import { istToday } from "../../lib/format";
import type { IpoList } from "../../lib/ipo";
import { ipoRows } from "../../lib/calendarRows";
import type { Region } from "../../lib/research";
import { inMarket, loadEvents, usClock } from "../../lib/marketEvents";
import { usePhone } from "../kit";
import { DATED, DATED_ICON, IconSquare, type IconName, type Tint } from "../kit/blocks";
import { Pick } from "../viz";
import "./calendar.css";

/* The one Calendar's eight kinds of date as boxes with how many there are (picture 48, approved 29 Dec 2026), on each of its three pages. On a phone they stay one drop-down in the row
 * of filters, so the first dates are on the first screen. */
export const KIND_LOOK: Record<CalType, { icon: IconName; tint: Tint }> = { event: { icon: DATED_ICON.market, tint: DATED.market }, action: { icon: DATED_ICON.dividend, tint: DATED.dividend }, results: { icon: DATED_ICON.result, tint: DATED.result }, ipo: { icon: DATED_ICON.ipo, tint: DATED.ipo }, call: { icon: DATED_ICON.call, tint: DATED.call }, money: { icon: DATED_ICON.own, tint: DATED.own } };
const LOOK: Record<CalShow, { icon: IconName; tint: Tint }> = { all: { icon: "calendar", tint: "grey" }, mine: { icon: "book", tint: "blue" }, events: KIND_LOOK.event, results: KIND_LOOK.results, actions: KIND_LOOK.action, ipos: KIND_LOOK.ipo, calls: KIND_LOOK.call, money: KIND_LOOK.money };
export type CalCounts = Partial<Record<CalShow, number>>;

/** Every box's count from the rows of every kind; `more`: results days not read yet. */
export function countsOf(rows: CalRow[], more = 0): CalCounts {
  const n = (t: CalType) => rows.filter((r) => r.type === t).length;
  const c = { events: n("event"), results: n("results") + more, actions: n("action"), ipos: n("ipo"), calls: n("call"), money: n("money") };
  return { ...c, all: Object.values(c).reduce((a, b) => a + b, 0), mine: rows.filter((r) => r.mine && ["results", "action", "call"].includes(r.type)).length };
}

export function CalBoxes({ show, counts, onPick }: { show: CalShow | null; counts: CalCounts; onPick: (v: string) => void }) {
  const phone = usePhone();
  if (phone) return <span className="viz-pick-box" data-testid="cal-show"><Pick label="Which dates" value={show ?? "all"} options={CAL_SHOWS} onChange={onPick} /></span>;
  return (
    <div className="cal-boxes" role="group" aria-label="Which dates" data-testid="cal-show">
      {CAL_SHOWS.map((s) => { const n = counts[s.value]; return (
        <button key={s.value} type="button" className="cal-kind" aria-label={s.label} aria-pressed={s.value === show} title={n == null ? undefined : `${n.toLocaleString("en-IN")} date${n === 1 ? "" : "s"}`} onClick={() => onPick(s.value)}>
          <IconSquare {...LOOK[s.value]} size={36} /><b>{s.label}</b>{n != null && <span>{n.toLocaleString("en-IN")}</span>}
        </button>); })}
    </div>);
}

// ---------- the counts of the boxes not on show ----------
type Kept = { key: string; at: number; counts: Promise<CalCounts> };
let kept: Kept | null = null;
const FRESH = 10 * 60_000;
/** The counts a page of every date has just worked out, for the page a box leads to. */
export const keepCounts = (region: string, span: string, counts: CalCounts) => { kept = { key: `${region}|${span}`, at: Date.now(), counts: Promise.resolve(counts) }; };

/** Each kind's count over the days, with no filter on: a list's own total where the server says it, so no list is read whole for its length. A kind that can't be read has no count. */
async function readCounts(region: Region, span: string): Promise<CalCounts> {
  const today = istToday(), { to } = windowOf(today, span);
  const get = <T,>(path: string) => api<T>(path).catch(() => null);
  const [res, corp, calls, ipos, ev, money] = await Promise.all([
    get<{ today: string; weeks: { rows: { date: string; mine?: boolean }[]; days?: { date: string; count: number }[] }[]; later?: { rows: { date: string; mine?: boolean }[] } }>(`/research/results?region=${region}&scope=all&later=3000`),
    get<{ ahead: { ex_date: string; mine?: boolean }[]; ahead_total?: number }>(`/research/corp-actions?region=${region}&scope=all`),
    region === "IN" ? get<{ rows: { date: string; mine?: boolean }[]; more: number }>(`/research/earnings-calls?region=${region}&scope=all`) : Promise.resolve({ rows: [], more: 0 }),
    get<IpoList>(`/invest/ipos?market=${region}`), loadEvents(), get<{ events: { date: string; cat: string }[] }>(`/money/calendar?start=${today}&end=${to}&cats=tax,money,custom`)]);
  const from = res?.today ?? today;      // the market's own day
  const inside = (d: string) => d.slice(0, 10) >= from && d.slice(0, 10) <= to, c: CalCounts = {};
  // a list read in part whose last row is still inside the days has no whole count: it says none, never a part as the whole
  const whole = <T,>(rows: T[], more: boolean, day: (r: T) => string) => (more && rows.length && day(rows[rows.length - 1]) <= to ? undefined : rows.filter((r) => inside(day(r))).length);
  if (res) c.results = res.weeks.flatMap((w) => w.days ?? []).filter((d) => inside(d.date)).reduce((a, d) => a + d.count, 0) + (res.later?.rows ?? []).filter((r) => inside(r.date)).length;
  if (corp) c.actions = whole(corp.ahead, (corp.ahead_total ?? 0) > corp.ahead.length, (r) => r.ex_date);
  if (calls) c.calls = whole(calls.rows, calls.more > 0, (r) => r.date);
  if (ipos) c.ipos = ipoRows([...(ipos.tabs.upcoming ?? []), ...(ipos.tabs.open ?? []), ...(ipos.tabs.closed ?? [])], from, to).length;
  if (ev) c.events = ev.events.filter((e) => inMarket(e, region)).map((e) => (region === "US" ? usClock(e) : e)).filter((e) => inside(e.date)).length;
  if (money) c.money = money.events.filter((e) => inside(e.date) && (region !== "US" || e.cat !== "tax")).length;
  const all = [c.results, c.actions, c.calls, c.ipos, c.events, c.money];
  if (all.every((n) => n != null)) c.all = (all as number[]).reduce((a, b) => a + b, 0);
  if (res && corp && calls && c.actions != null && c.calls != null) c.mine = [...res.weeks.flatMap((w) => w.rows), ...(res.later?.rows ?? [])].filter((r) => r.mine && inside(r.date)).length + corp.ahead.filter((r) => r.mine && inside(r.ex_date)).length + calls.rows.filter((r) => r.mine && inside(r.date)).length;
  return c;
}

/** The boxes' counts on a page that reads only its own kind: read once the page's own dates are in, kept ten minutes for the next box pressed. */
export function useCalCounts(region: Region, span: string, on: boolean): CalCounts {
  const [got, setGot] = useState<{ key: string; counts: CalCounts } | null>(null), key = `${region}|${span}`;
  useEffect(() => {
    if (!on) return;
    let live = true;
    if (!kept || kept.key !== key || Date.now() - kept.at > FRESH) kept = { key, at: Date.now(), counts: readCounts(region, span) };
    kept.counts.then((counts) => { if (live) setGot({ key, counts }); });
    return () => { live = false; };
  }, [key, on]);   // eslint-disable-line react-hooks/exhaustive-deps
  return got?.key === key ? got.counts : {};
}
