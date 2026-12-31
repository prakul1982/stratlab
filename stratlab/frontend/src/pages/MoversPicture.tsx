import { sectorName } from "../lib/sectorName";
import { IconSquare } from "../components/kit/blocks";
import { useCallback, useMemo, type ReactNode } from "react";
import { bigMoney, pct, price } from "../lib/format";
import { offHigh, type EveryRow } from "../lib/movers";
import { evenScale, nameSpots, timesTicks } from "../lib/vizMarks";
import { Facts, MoveBars, Pick, Plot, ViewControls, type Drawn, type Mark } from "../components/viz";

/* The Movers picture (Release 241): every company across by its move and up by its volume (or by what the reader chooses), and beside it the six
 * that rose and fell most. It draws the rows the page's filters leave, as the table under it does. */

export const HEIGHTS = [{ value: "vol", label: "Volume against its average" }, { value: "tv", label: "Value traded" }, { value: "cap", label: "Market value" }, { value: "hi", label: "Distance from the 52-week high" }];
export const SIZES = [{ value: "cap", label: "Market value" }, { value: "tv", label: "Value traded" }, { value: "same", label: "All the same" }];
export const COLOURS = [{ value: "move", label: "Rise or fall" }, { value: "weeks", label: "New 52-week high or low" }, { value: "vol", label: "Volume above its average" }];
const HOW: Record<string, string> = { vol: "Height: the day's volume over its average of 20 days", tv: "Height: the value traded that day", cap: "Height: market value", hi: "Height: how close the price is to its 52-week high" };

export function MoversPicture({ rows, of, date, region, ccy, unit, p, names, over, locked, day, view, set }: { rows: EveryRow[] | null; /** how many there are without the filters */ of: number; /** the day the figures are of */ date?: ReactNode; region: string; ccy: string; unit: number; p: number; /** every period a row carries, by name */ names: string[]; /** the one drawn, in a sentence: "over 1 month" */ over: string; locked: boolean; day: string;
  view: { y: string; r: string; c: string }; set: (v: Partial<{ y: string; r: string; c: string }>) => void }) {
  const byId = useMemo(() => new Map((rows ?? []).map((r) => [r.s, r])), [rows]);
  const draw = useCallback((w: number, h: number): Drawn => {
    const phone = w < 520, left = 44, foot = 32, x0 = left + 6;
    const up = (r: EveryRow): number | null => (view.y === "vol" ? r.vx : view.y === "tv" ? r.tv : view.y === "cap" ? (r.cap == null ? null : r.cap * unit) : offHigh(r));
    const log = view.y !== "hi";
    const have = (rows ?? []).filter((r) => r.r[p] != null && up(r) != null && (!log || up(r)! > 0));
    const s = evenScale(have.map((r) => r.r[p]), 0.012);
    const X = (v: number) => x0 + (Math.max(-s.end, Math.min(s.end, v)) + s.end) / (2 * s.end) * (w - x0 - 14);
    const vals = have.map((r) => up(r)!).sort((a, b) => a - b), q = (k: number) => vals[Math.max(0, Math.min(vals.length - 1, Math.round(k * (vals.length - 1))))] ?? 1;
    let lo = 0, hi = 1, ticks: number[] = [];
    if (view.y === "vol") { lo = q(0.02) < 0.25 ? 0.125 : 0.25; hi = 2 ** Math.max(3, Math.ceil(Math.log2(q(1)))); ticks = timesTicks(lo, hi, 4).filter((t) => t >= 1); }
    else if (log) { lo = q(0.01) * 0.8; hi = q(1) * 1.2; ticks = timesTicks(lo, hi, 10, 10 ** Math.ceil(Math.log10(lo || 1))); }
    else { lo = Math.min(-10, Math.floor(q(0.01) / 10) * 10); hi = 0; const step = -lo > 50 ? 20 : 10; for (let t = 0; t >= lo; t -= step) ticks.push(t); }
    const f = (v: number) => (log ? Math.log(v / lo) / Math.log(hi / lo) : (v - lo) / (hi - lo));
    const Y = (v: number) => h - foot - 6 - Math.max(0, Math.min(1, f(v))) * (h - foot - 26);
    const big = view.r === "same" ? 1 : Math.max(1, ...have.map((r) => (view.r === "cap" ? r.cap : r.tv) ?? 0));
    const R = (r: EveryRow) => (view.r === "same" ? 4.5 : Math.max(phone ? 2.6 : 3, Math.sqrt(((view.r === "cap" ? r.cap : r.tv) ?? 0) / big) * (phone ? 14 : 19)));
    const tone = (r: EveryRow): Mark["tone"] => (view.c === "weeks" ? (r.nh ? "up" : r.nl ? "down" : "flat") : view.c === "vol" ? ((r.vx ?? 0) > 1 ? "blue" : "flat") : r.r[p]! > 0 ? "up" : r.r[p]! < 0 ? "down" : "flat");
    const marks: Mark[] = have.map((r) => ({ id: r.s, x: X(r.r[p]!), y: Y(up(r)!), r: R(r), tone: tone(r), o: 0.62, href: `/research/${region}/${encodeURIComponent(r.s)}` })).sort((a, b) => b.r - a.r);
    const mid = X(0), far = marks.map((m, i) => ({ i, k: Math.abs(m.x - mid) / (w / 2) * 1.5 + (1 - m.y / h) })).sort((a, b) => b.k - a.k).slice(0, 90).map((m) => m.i);
    const names = nameSpots(marks.map((m) => ({ x: m.x, y: m.y, r: m.r, text: m.id })), far, w, { most: phone ? 9 : 26, left });
    const say = (t: number) => (view.y === "vol" ? `${t}×` : view.y === "hi" ? (t ? pct(t, 0) : "At high") : bigMoney(t, ccy).replace(/\.0+(?=\D|$)/, ""));
    return {
      marks,
      under: <>{ticks.map((t) => <g key={t}><line className={`viz-grid${view.y === "vol" && t === 1 ? " zero" : ""}`} x1={left} x2={w} y1={Y(t)} y2={Y(t)} />
        <text x="0" y={view.y === "vol" || view.y === "hi" ? Y(t) + 4 : Y(t) - 5}>{say(t)}</text></g>)}
        <line className="viz-grid zero" x1={mid} x2={mid} y1="6" y2={h - foot} /></>,
      over: <>{names.map((n) => <text key={marks[n.i].id} className="viz-strong" x={n.x} y={n.y + 4} textAnchor={n.end ? "end" : "start"} pointerEvents="none">{marks[n.i].id}</text>)}
        {s.ticks.filter((_, i) => !phone || i % 2 === 0).map((t) => <text key={t} x={t === s.end ? w : t === -s.end ? left : X(t)} y={h - 8} textAnchor={t === s.end ? "end" : t === -s.end ? "start" : "middle"}>
          {t ? `${pct(t, Number.isInteger(t) ? 0 : 1)}${Math.abs(t) === s.end && (t > 0 ? s.over : s.under) ? " or more" : ""}` : "0%"}</text>)}</>,
    };
  }, [rows, p, view.y, view.r, view.c, region, ccy, unit]);
  const tip = useCallback((id: string) => {
    const r = byId.get(id);
    if (!r) return null;
    return <Facts name={<>{r.s} <span className="k-muted">{r.n}</span></>} rows={[
      ["Price", price(r.px, ccy)], ...names.map((k, i): [string, string] => [k, pct(r.r[i], i ? 1 : 2)]),
      ["Volume against its average", r.vx == null ? "–" : `${r.vx.toFixed(1)}×`], ["Value traded", r.tv == null ? "–" : bigMoney(r.tv, ccy)], ["Market value", r.cap == null ? "–" : bigMoney(r.cap * unit, ccy)],
      ...(r.hi != null ? [["52-week high", price(r.hi, ccy)] as [string, string]] : []), ...(r.lo != null ? [["52-week low", price(r.lo, ccy)] as [string, string]] : []), ["Sector", sectorName(r.sec)]]} />;
  }, [byId, ccy, unit, names.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const ranked = useMemo(() => [...(rows ?? [])].filter((r) => r.r[p]).sort((a, b) => b.r[p]! - a.r[p]!), [rows, p]);
  const rose = ranked.filter((r) => r.r[p]! > 0).slice(0, 6), fell = [...ranked].reverse().filter((r) => r.r[p]! < 0).slice(0, 6);
  const most = Math.max(1, ...[...rose, ...fell].map((r) => Math.abs(r.r[p]!)));
  const bars = (l: EveryRow[]) => l.map((r) => ({ id: r.s, name: r.s, title: r.n, value: r.r[p], text: pct(r.r[p], 1), href: `/research/${region}/${encodeURIComponent(r.s)}` }));
  const n = rows?.length ?? 0;
  const title = `${p ? `Move ${over}` : "Price move"} against ${{ vol: "volume", tv: "value traded", cap: "market value", hi: "its 52-week high" }[view.y] ?? "volume"}`;
  return (
    <div className="viz-sides">
      <div className="viz-part">
        <div className="viz-headline"><h2>{title}{day ? `, ${day}` : ""}{rows && <span className="viz-count-of" data-testid="mv-count">{rows.length < of ? `${rows.length.toLocaleString("en-IN")} of ${of.toLocaleString("en-IN")}` : of.toLocaleString("en-IN")} companies</span>}</h2>
          <ViewControls><Pick label="Place by" value={view.y} fallback="vol" options={locked ? HEIGHTS.filter((o) => o.value !== "hi") : HEIGHTS} onChange={(y) => set({ y })} testId="mv-y" />
            <Pick label="Size by" value={view.r} fallback="cap" options={SIZES} onChange={(r) => set({ r })} testId="mv-r" />
            <Pick label="Colour by" value={view.c} fallback="move" options={locked ? COLOURS.filter((o) => o.value !== "weeks") : COLOURS} onChange={(c) => set({ c })} testId="mv-c" /></ViewControls></div>
        <p className="k-note mv-how">{HOW[view.y] ?? HOW.vol}. A company's figures show as you point at it. {date}</p>
        <Plot className="mv-plot" testId="mv-picture" draw={rows ? draw : null} tip={tip}
          label={rows ? `${n} companies by their move ${over} and their volume: ${ranked.filter((r) => r.r[p]! > 0).length} rose, ${ranked.filter((r) => r.r[p]! < 0).length} fell. The table below has every figure.` : "every company's move and volume"} />
      </div>
      <div className="mv-most" data-testid="mv-most">
        <section><h3><IconSquare icon="upload" tint="green" size={30} />Rose most</h3>{rows && (rose.length ? <MoveBars rows={bars(rose)} most={most} label="The six that rose most" /> : <p className="k-note">None rose.</p>)}</section>
        <section><h3><IconSquare icon="download" tint="red" size={30} />Fell most</h3>{rows && (fell.length ? <MoveBars rows={bars(fell)} most={most} label="The six that fell most" /> : <p className="k-note">None fell.</p>)}</section>
      </div>
    </div>
  );
}
