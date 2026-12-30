import { useCallback, useMemo } from "react";
import { bigMoney, fmtDate, pct, price } from "../lib/format";
import { count, share, shortDay, type BreadthView, type History } from "../lib/breadth";
import { dayLine, type HeatView, type Tile } from "../lib/heatmap";
import { fullOf, overWords, PERIOD_ALLOWED, PERIOD_OPTIONS, periodCustom, periodNames, placeOf } from "../lib/periods";
import { sectorsOf, tileSector } from "../lib/tiles";
import { ringSeats } from "../lib/vizMarks";
import { Card } from "../components/kit";
import { DayPlot, Facts, Pick, PickMany, Plot, useCompaniesRow, ViewControls, type DayBar, type DayLine, type Drawn, type Mark } from "../components/viz";
import { Figures } from "../components/invest/Figures";

/* The Breadth picture (Release 241): a dot for each company of the group in a half ring, from the one that fell most to the one that rose most;
 * the share of the group above its averages, day by day; and every day's risers less fallers. The figures are the page's own (the counts of
 * the last close or the live round) and the Heatmap's closes, one read each. */

export type BreadthChoices = { p: string; o: string; c: string; sec: string; avg: string; d: string; cols: string; range: string };
export const BREADTH_VIEW: BreadthChoices = { p: "1d", o: "move", c: "move", sec: "", avg: "200.50", d: "net", cols: "", range: "" };
const ORDERS = [{ value: "move", label: "The move" }, { value: "sector", label: "Sector" }, { value: "cap", label: "Market value" }];
const COLOURS = [{ value: "move", label: "Rise or fall" }, { value: "vs", label: "Against the index" }, { value: "volume", label: "Volume above its average" }];
const AVERAGES = [{ value: "200", label: "200-day" }, { value: "50", label: "50-day" }, { value: "20", label: "20-day" }];
const EACH_DAY = [{ value: "net", label: "Rose less fell" }, { value: "hl", label: "New 52-week highs less lows" }, { value: "m4", label: "Up 4% or more less down 4% or more" }];
export const BREADTH_ALLOWED = { p: PERIOD_ALLOWED, o: ORDERS.map((x) => x.value), c: COLOURS.map((x) => x.value), d: EACH_DAY.map((x) => x.value) };
/** The tile of an average has the colour of its line above it. */
const AVG_TILE = { "20": { icon: "pulse", tint: "grey" }, "50": { icon: "pulse", tint: "orange" }, "200": { icon: "pulse", tint: "blue" } } as const;
const TONE: Record<string, DayLine["tone"]> = { "200": "blue", "50": "orange", "20": "flat" };

/** A dot's strength by the size of its move over the period: the day's steps are 3%, 1.5% and 0.6%. */
const strong = (v: number, p: string) => { const a = Math.abs(v) / fullOf(p) * 3; return a >= 3 ? 1 : a >= 1.5 ? 0.8 : a >= 0.6 ? 0.58 : 0.36; };

export function BreadthPicture({ data, tiles, view, set }: { data: BreadthView | null; tiles: HeatView | null | "error"; view: BreadthChoices; set: (v: Partial<BreadthChoices>) => void }) {
  const heat = tiles === "error" ? null : tiles, p = placeOf(view.p), period = view.p, names = periodNames(view.p);
  const region = data?.group.region ?? "IN", ccy = region === "IN" ? "INR" : "USD", unit = region === "IN" ? 1e7 : 1e6;
  const index = heat?.index.r?.[p] ?? null;
  const sectors = useMemo(() => sectorsOf(heat?.tiles ?? []), [heat]);
  const picked = useMemo(() => view.sec.split("|").filter((s) => sectors.includes(s)), [view.sec, sectors]);
  const value = useCallback((t: Tile): number | null => (view.c === "volume" ? t.vx : t.r[p] == null ? null : view.c === "vs" ? (index == null ? null : t.r[p]! - index) : t.r[p]!), [view.c, p, index]);
  const dots = useMemo(() => {
    const at = (t: Tile) => value(t)!, by = (a: Tile, b: Tile) => at(a) - at(b) || (a.s < b.s ? -1 : 1);
    const l = (heat?.tiles ?? []).filter((t) => value(t) != null && (!picked.length || picked.includes(tileSector(t))));
    return view.o === "cap" ? l.sort((a, b) => (b.cap ?? 0) - (a.cap ?? 0)) : view.o === "sector" ? l.sort((a, b) => tileSector(a).localeCompare(tileSector(b)) || by(a, b)) : l.sort(by);
  }, [heat, value, picked, view.o]);
  const split = view.c === "volume" ? 1 : 0, high = dots.filter((t) => value(t)! > split).length, low = dots.filter((t) => value(t)! < split).length;
  // the whole group on the day: the page's own count, which has every company (the picture draws the 600 largest of a longer group)
  const whole = !picked.length && view.c === "move" && p === 0 && heat != null && heat.members > heat.tiles.length && data?.today && !heat.live;
  const up = whole ? data!.today!.adv.value ?? high : high, down = whole ? data!.today!.dec.value ?? low : low;
  const [a, b] = view.c === "volume" ? ["over their usual volume", "under"] : view.c === "vs" ? ["beat the index", "trailed it"] : ["rose", "fell"];
  const draw = useCallback((w: number, h: number): Drawn => {
    const W = Math.min(w, (h - 10) * 2), left = (w - W) / 2, ring = ringSeats(dots.length, W, { hole: W < 380 ? 0.46 : 0.43 }), top = Math.max(0, h - ring.h - 8);
    const marks = dots.map((t, i): Mark => {
      const v = value(t)!, s = ring.seats[i];
      return { id: t.s, x: left + s.x, y: top + s.y, r: Math.min(ring.r, 13), href: `/research/${region}/${encodeURIComponent(t.s)}`, tone: view.c === "volume" ? (v > 1 ? "blue" : "flat") : v > 0 ? "up" : v < 0 ? "down" : "flat",
        o: view.c === "volume" ? (v >= 3 ? 1 : v >= 2 ? 0.8 : v >= 1.5 ? 0.62 : v > 1 ? 0.45 : 0.5) : strong(v, period) };
    });
    const main = down > up;
    return { marks, over: dots.length > 0 && <g pointerEvents="none"><text className="viz-big" x={w / 2} y={h - 34} textAnchor="middle">{count(main ? down : up)}</text>
      <text x={w / 2} y={h - 12} textAnchor="middle">{main ? `${b}, and ${count(up)} ${a}` : `${a}, and ${count(down)} ${b}`}</text></g> };
  }, [dots, value, region, view.c, period, up, down, a, b]);
  const byId = useMemo(() => new Map(dots.map((t) => [t.s, t])), [dots]);
  const tip = useCallback((id: string) => {
    const t = byId.get(id);
    return t ? <Facts name={<>{t.s} <span className="k-muted">{t.n}</span></>} rows={[["Price", price(t.px, ccy)], ...names.map((k, i): [string, string] => [k, pct(t.r[i], i ? 1 : 2)]),
      ["Volume against its average", t.vx == null ? "–" : `${t.vx.toFixed(1)}×`], ["Value traded", t.tv == null ? "–" : bigMoney(t.tv, ccy)], ["Market value", t.cap == null ? "–" : bigMoney(t.cap * unit, ccy)], ["Sector", tileSector(t)]]} /> : null;
  }, [byId, ccy, unit, names.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const line = heat ? dayLine(heat, false, "map", (d) => fmtDate(d, { year: false }), region === "IN" ? "IST" : "ET") : null;
  const t = data?.today ?? null, l = data?.live?.latest && (data.live.state === "live" || data.live.state === "final") ? data.live.latest : null;
  const was = (v: number | null | undefined, say: (v: number | null | undefined) => string) => (v == null ? undefined : `${say(v)} ${l ? "at the last close" : "the day before"}`);
  const strip = !t ? [] : l ? [
    { ...AVG_TILE["20"], label: "Above 20-day average", value: share(l.pct20), note: was(t.pct20.value, share) }, { ...AVG_TILE["50"], label: "Above 50-day average", value: share(l.pct50), note: was(t.pct50.value, share) },
    { ...AVG_TILE["200"], label: "Above 200-day average", value: share(l.pct200), note: was(t.pct200.value, share) },
    { label: "New 52-week highs", value: l.hi != null ? count(l.hi) : count(t.highs.value), note: l.hi != null ? was(t.highs.value, count) : `On ${shortDay(t.day)}` },
    { label: "New 52-week lows", value: l.lo != null ? count(l.lo) : count(t.lows.value), note: l.lo != null ? was(t.lows.value, count) : `On ${shortDay(t.day)}` },
  ] : [
    { ...AVG_TILE["20"], label: "Above 20-day average", value: share(t.pct20.value), note: was(t.pct20.prev, share) }, { ...AVG_TILE["50"], label: "Above 50-day average", value: share(t.pct50.value), note: was(t.pct50.prev, share) },
    { label: "New 52-week highs", value: count(t.highs.value), note: was(t.highs.prev, count) }, { label: "New 52-week lows", value: count(t.lows.value), note: was(t.lows.prev, count) },
    { label: "Up 4% or more", value: count(t.up4.value), note: was(t.up4.prev, count) }, { label: "Fell 4% or more", value: count(t.down4.value), note: was(t.down4.prev, count) },
  ];
  return (
    <Card label="Every company, risers and fallers" testId="breadth-picture" className="viz-card inv-board">
      <div className="viz-sides even">
        <div className="viz-part">
          <div className="viz-headline"><h2>Each dot is a company</h2><span className="k-note">{line ? <>{line.lead}{line.day}{line.tail}</> : "Brighter is a bigger move"}</span></div>
          <div className="viz-controls bx-draw" role="group" aria-label="How the dots are drawn">
            <Pick label="Over" value={view.p} fallback="1d" options={PERIOD_OPTIONS} custom={periodCustom(heat?.held)} onChange={(x) => set({ p: x })} testId="bx-period" />
            <PickMany label="Sectors" options={sectors.map((s) => ({ value: s, label: s }))} on={picked} disabled={!sectors.length} onChange={(s) => set({ sec: s.join("|") })} testId="bx-sectors" />
            <Pick label="Order by" value={view.o} fallback="move" options={ORDERS} onChange={(x) => set({ o: x })} testId="bx-order" />
            <Pick label="Colour by" value={view.c} fallback="move" options={index == null && heat ? COLOURS.filter((x) => x.value !== "vs") : COLOURS} onChange={(x) => set({ c: x })} testId="bx-colour" />
          </div>
          {tiles === "error" ? <div className="viz-plot bx-ring"><p className="k-note viz-none">The companies couldn't be read just now. The counts and the table below are whole.</p></div>
            : <Plot className="bx-ring" testId="bx-dots" draw={heat ? draw : null} tip={tip} reach={4} label={heat ? `${dots.length} companies, their move ${overWords(period)}: ${count(up)} ${a}, ${count(down)} ${b}.` : "every company of the group"} />}
          {heat && heat.members > heat.tiles.length && <p className="k-note">The dots are the {count(heat.tiles.length)} largest of {count(heat.members)} companies.</p>}
        </div>
        <Shares data={data} avg={view.avg} set={set} />
      </div>
      <Figures figures={strip} label="The day's counts" wait={data ? 0 : 5} />
      {data && !data.locked && data.history && <EachDay h={data.history} d={view.d} set={set} />}
    </Card>
  );
}

/** The companies the dots are, as a table: the same sectors, every figure a dot's card has. */
export function useBreadthCompanies({ data, tiles: got, view, set }: { data: BreadthView | null; tiles: HeatView | null | "error"; view: BreadthChoices; set: (v: Partial<BreadthChoices>) => void }) {
  const tiles = got && got !== "error" && data?.today && got.tiles.length ? got : null;
  const sectors = useMemo(() => sectorsOf(tiles?.tiles ?? []), [tiles]);
  const picked = view.sec.split("|").filter((s) => sectors.includes(s));
  const rows = useMemo(() => (!tiles ? null : picked.length ? tiles.tiles.filter((t) => picked.includes(tileSector(t))) : tiles.tiles), [tiles, view.sec]); // eslint-disable-line react-hooks/exhaustive-deps
  return useCompaniesRow({ testId: "breadth-companies", title: `Every company of ${data?.group.name ?? ""}`, name: `breadth ${data?.group.name ?? ""} companies`, tiles: rows, market: data?.group.region ?? "IN", unit: tiles?.cap_unit ?? "", index: tiles?.index.r, first: `d${placeOf(view.p)}`, names: periodNames(view.p),
    cols: view.cols, onCols: (c) => set({ cols: c }), note: picked.length ? <p className="k-note">{picked.length === 1 ? picked[0] : `${picked.length} sectors`}, as picked over the dots.</p> : undefined });
}

/** The share of the group above each average: day by day over the range chosen, or (with no history on the plan) the day's own as bars. */
function Shares({ data, avg, set }: { data: BreadthView | null; avg: string; set: (v: Partial<BreadthChoices>) => void }) {
  const on = AVERAGES.map((x) => x.value).filter((k) => avg.split(".").includes(k)), h = data?.history ?? null, t = data?.today ?? null;
  const get = (h: History, k: string) => (k === "200" ? h.pct200 : k === "50" ? h.pct50 : h.pct20);
  const lines = useMemo((): DayLine[] => (h ? on.map((k) => ({ values: get(h, k), tone: TONE[k], area: k === on[0] })) : []), [h, avg]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="viz-part bx-shares">
      <div className="viz-headline"><h2>Share of stocks above their average</h2></div>
      {!data || h ? (
        <>
          <ViewControls label="Which averages"><PickMany whole label="Averages" options={AVERAGES} on={on} disabled={!h} onChange={(k) => { if (k.length) set({ avg: k.join(".") }); }} testId="bx-averages" />{h && <span className="k-note bx-key">{on.map((k) => <span key={k} className={`viz-key ${TONE[k]}`}>{k}-day</span>)}</span>}</ViewControls>
          <DayPlot className="bx-ring" testId="bx-shares" days={h?.days ?? null} lines={lines} lo={0} hi={100} marks={HUNDRED}
            tip={(i) => h && <Facts name={shortDay(h.days[i])} rows={[...AVERAGES.map((x): [string, string] => [`Above ${x.label}`, share(get(h, x.value)[i])]), ["Rose / fell", `${count(h.adv[i])} / ${count(h.dec[i])}`]]} />}
            label={h ? `Share of ${data?.group.name} stocks above their averages, ${shortDay(h.days[0])} to ${shortDay(h.days[h.days.length - 1])}` : "the share above each average"} />
        </>
      ) : t && (
        <ul className="bx-bars" aria-label="Share of stocks above each average, on the day">
          {([["20-day average", t.pct20], ["50-day average", t.pct50], ["200-day average", t.pct200]] as const).map(([k, f]) => (
            <li key={k}><span>{k}</span><meter min={0} max={100} value={f.value ?? 0} aria-hidden="true" /><b>{share(f.value)}</b><span className="k-note">{f.prev == null ? "" : `${share(f.prev)} the day before`}</span></li>))}
        </ul>)}
    </div>
  );
}
const HUNDRED = [{ v: 100, label: "All stocks" }, { v: 50, label: "Half" }, { v: 0, label: "None" }];

function EachDay({ h, d, set }: { h: History; d: string; set: (v: Partial<BreadthChoices>) => void }) {
  const [up, down] = d === "hl" ? [h.highs, h.lows] : d === "m4" ? [h.up4, h.down4] : [h.adv, h.dec];
  const bars = useMemo((): DayBar[] => [{ values: up.map((v, i) => v - down[i]), tone: "sign" }], [up, down]);
  const [a, b] = d === "hl" ? ["new highs", "new lows"] : d === "m4" ? ["rose 4% or more", "fell 4% or more"] : ["rose", "fell"];
  const words = d === "hl" ? "Above the line: more new highs. Below: more new lows" : d === "m4" ? "Above the line: more rose 4% or more. Below: more fell that much" : "Above the line: more stocks rose. Below: more fell";
  return (
    <div className="viz-part">
      <div className="viz-headline"><h2>Every day, {fmtDate(h.days[0])} to {fmtDate(h.days[h.days.length - 1])}</h2>
        <ViewControls label="What each day shows"><Pick label="Show" value={d} fallback="net" options={EACH_DAY} onChange={(x) => set({ d: x })} testId="bx-each" /></ViewControls></div>
      <p className="k-note bx-how">{words}.</p>
      <DayPlot className="bx-days" testId="bx-days" days={h.days} bars={bars} clip={d !== "net"} label={`${words}, each day from ${shortDay(h.days[0])} to ${shortDay(h.days[h.days.length - 1])}`}
        tip={(i) => <Facts name={shortDay(h.days[i])} rows={[[a[0].toUpperCase() + a.slice(1), count(up[i])], [b[0].toUpperCase() + b.slice(1), count(down[i])], ["Unchanged", count(h.unch[i])], ["Above 50-day", share(h.pct50[i])], ["Above 200-day", share(h.pct200[i])]]} />} />
    </div>
  );
}

/** The day in one sentence. */
export function breadthLead(d: BreadthView | null): string | null {
  const t = d?.today;
  if (!d || !t) return null;
  const l = d.live?.latest && (d.live.state === "live" || d.live.state === "final") ? d.live.latest : null;
  const up = l ? l.adv : t.adv.value, down = l ? l.dec : t.dec.value, now = l ? l.pct200 : t.pct200.value, before = l ? t.pct200.value : t.pct200.prev;
  if (up == null || down == null) return null;
  const move = now == null ? "" : ` ${share(now)} ${l ? "are" : "closed"} above their 200-day average${before == null || share(before) === share(now) ? "" : `, ${now > before ? "up" : "down"} from ${share(before)} ${l ? `on ${shortDay(t.day)}` : "the day before"}`}.`;
  return `${d.group.name}: ${count(up)} stocks ${l && d.live!.state === "live" ? "are up and" : "rose and"} ${count(down)} ${l && d.live!.state === "live" ? `down at ${d.live!.as_of}` : `fell on ${shortDay(l ? d.live!.day : t.day)}`}.${move}`;
}
