import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { bigMoney, dayIn, fmtDate, marketTz, pct, price } from "../lib/format";
import { groupFor } from "../lib/breadthPick";
import { dayLine, type HeatView } from "../lib/heatmap";
import { overWords, PERIOD_ALLOWED, PERIOD_OPTIONS, periodCustom, periodNames, placeOf } from "../lib/periods";
import { useTilesOver } from "../lib/ownPeriod";
import { dayBox, homeDays, homeLead, type DayLine, type DayPart, type DaySources } from "../lib/homeDays";
import { countsFigure, countsOn, half50Figure, indexFigures } from "../lib/moodDays";
import { crore } from "../lib/positioning";
import { signedPoints } from "../lib/pulseMood";
import { comingMarketEvents, istHm, useEventsRead } from "../lib/marketEvents";
import { addDaysIso } from "../lib/mine";
import { calHref } from "../lib/calendarShow";
import { withRegion } from "../lib/investUi";
import { researchApi, type IndexLevel, type Region } from "../lib/research";
import { useLiveRefresh } from "../lib/liveRefresh";
import { sectorsOf, tileSector } from "../lib/tiles";
import { evenScale, swarmSpots } from "../lib/vizMarks";
import { useViewState } from "../lib/viewState";
import { shortCo, type Figure } from "../lib/viz";
import { Card } from "../components/kit";
import { AxisBars, circleName, Facts, filterChips, FilterBar, FindBox, fits, holdsOf, Lead, parseCustom, Pick, PickMany, Plot, useCompaniesRow, ViewControls, type Drawn, type Mark } from "../components/viz";
import { moodOldTime, usePulseMood } from "./PulseMood";
import { DATED, DateTile, BoxRow, Rows } from "../components/kit/blocks";
import { Figures, upDown, type InvestFigure } from "../components/invest/Figures";
import "../components/invest/invest.css";
import "./home.css";

/* The Invest home's picture (Release 241): every company of the market's index a circle at its own move, the day's figures, what moved the index, and the days
 * ahead. Its figures are the Heatmap's, Market mood's and the calendars' own reads. The table of the same companies is under the picture at the page's end. */

const VIEW = { u: "", p: "1d", sec: "", min: "", q: "", r: "cap", mv: "", cols: "" };
const FILTERS = ["u", "p", "sec", "min", "q"] as const;
const SIZES = [{ value: "cap", label: "Market value" }, { value: "tv", label: "Value traded" }, { value: "same", label: "All the same" }];
const CAP_IN: Record<Region, string> = { IN: "₹ cr", US: "$ million" };
const ALLOWED = { p: PERIOD_ALLOWED, r: SIZES.map((x) => x.value) };
const MINS: Record<Region, { value: string; label: string }[]> = {
  IN: [{ value: "", label: "Any size" }, { value: "5000", label: "₹5,000 cr and up" }, { value: "20000", label: "₹20,000 cr and up" }, { value: "100000", label: "₹1 lakh cr and up" }],
  US: [{ value: "", label: "Any size" }, { value: "10000", label: "$10B and up" }, { value: "50000", label: "$50B and up" }, { value: "200000", label: "$200B and up" }],
};
const day = (iso: string | null | undefined) => (iso ? fmtDate(iso, { year: false }) : "");


/** The home's picture's state: one for the picture at the top and the table at the foot. */
export function useInvestPicture(region: Region) {
  const { view, set, reset } = useViewState(`home.${region}`, VIEW, ALLOWED);
  const { heat: got, why } = useTilesOver(region, view.u, view.p), heat = got === "error" ? null : got;
  const sectors = useMemo(() => sectorsOf(heat?.tiles ?? []), [heat]), picked = useMemo(() => view.sec.split("|").filter((s) => sectors.includes(s)), [view.sec, sectors]);
  const min = MINS[region].some((m) => m.value === view.min) || parseCustom(view.min)?.kind === "range" ? view.min : "";
  const kept = useMemo(() => { const q = view.q.trim().toLowerCase(); return (heat?.tiles ?? []).filter((t) => (!picked.length || picked.includes(tileSector(t))) && fits(min, t.cap) && (!q || t.s.toLowerCase().startsWith(q) || t.n.toLowerCase().includes(q))); }, [heat, picked, min, view.q]);
  return { view, set, reset, heat, failed: got === "error", sectors, picked, min, kept, p: placeOf(view.p), names: periodNames(view.p), why };
}
export type InvestState = ReturnType<typeof useInvestPicture>;

/** The market's index levels, again each minute while they are live. */
/** The indices' levels; null only while they are still being read, none once a read ends without them. */
function useLevels(region: Region): IndexLevel[] | null {
  const [got, setGot] = useState<{ region: Region; v: IndexLevel[] } | null>(null);
  const read = useCallback(() => researchApi.pulse(region).then((d) => { if (d.indices.length) setGot({ region, v: d.indices }); return !!d.pending; }).catch(() => false), [region]);
  const none = useCallback(() => setGot((cur) => (cur?.region === region ? cur : { region, v: [] })), [region]);
  useEffect(() => {
    let live = true, n = 0, t = 0;
    const ask = () => void read().then((pending) => { if (!live) return; if (pending && n++ < 6) t = window.setTimeout(ask, 3000); else none(); });
    ask();
    return () => { live = false; window.clearTimeout(t); };
  }, [read, none]);
  const v = got?.region === region ? got.v : null;
  useLiveRefresh(!!v?.some((i) => i.live || i.delayed), () => void read());
  return v;
}

/** The days ahead from the calendars' own answers, each left out when it can't be read; `missing`: one of them couldn't, so none listed is not "nothing dated". */
function useDays(region: Region): { list: DayLine[]; missing: boolean } | null {
  const [got, setGot] = useState<{ region: Region; s: DaySources; missing: boolean } | null>(null);
  const { ev, failed } = useEventsRead();
  useEffect(() => {
    let live = true;
    const get = <T,>(path: string) => api<T>(path).catch(() => null);
    Promise.all([
      get<{ weeks: { rows: { date: string; symbol: string }[] }[] }>(`/research/results?region=${region}&scope=all`), get<{ rows: { date: string; symbol: string }[] }>(`/research/earnings-calls?region=${region}&scope=all&when=upcoming&kind=all`),
      get<{ tabs: Record<string, NonNullable<DaySources["ipos"]>> }>(`/invest/ipos?market=${region}`), get<{ ahead: NonNullable<DaySources["actions"]> }>(`/research/corp-actions?region=${region}&scope=all`),
    ]).then(([res, calls, ipos, corp]) => { if (live) setGot({ region, missing: !res || !calls || !ipos || !corp, s: { results: res?.weeks.flatMap((w) => w.rows), calls: calls?.rows, ipos: Object.values(ipos?.tabs ?? {}).flat(), actions: corp?.ahead } }); });
    return () => { live = false; };
  }, [region]);
  return useMemo(() => {
    if (got?.region !== region || (!ev && !failed)) return null;
    const today = ev?.today ?? dayIn(new Date(), marketTz(region)) ?? "";
    const events = ev ? comingMarketEvents(ev.events, { today, nowHm: istHm(), end: addDaysIso(today, 30), weekEnd: addDaysIso(today, 7), region }) : [];
    return { list: homeDays({ ...got.s, events }, { today, most: 6, region }), missing: got.missing || (!ev && failed) };
  }, [got, ev, failed, region]);
}

export function InvestPicture({ region, st }: { region: Region; st: InvestState }) {
  const { view, set, reset, heat, kept, p, picked, sectors, min, names, why } = st;
  const { mood, error: moodOff } = usePulseMood(region), levels = useLevels(region), days = useDays(region);
  const ccy = region === "IN" ? "INR" : "USD", unit = region === "IN" ? 1e7 : 1e6;
  const drawn = useMemo(() => kept.filter((t) => t.r[p] != null), [kept, p]);
  const rose = drawn.filter((t) => t.r[p]! > 0).length, fell = drawn.filter((t) => t.r[p]! < 0).length;
  const on = heat ? (p === 0 ? `on ${day(heat.live?.day ?? heat.as_of)}` : p === 4 ? "this year so far" : overWords(view.p)) : "";
  const draw = useCallback((w: number, h: number): Drawn => {
    const foot = 26, H = h - foot, scale = evenScale(drawn.map((t) => t.r[p]), 0.06), pad = w < 600 ? 14 : 30, X = (v: number) => pad + (Math.max(-scale.end, Math.min(scale.end, v)) + scale.end) / (2 * scale.end) * (w - 2 * pad);
    const spots = swarmSpots(drawn.map((t) => ({ x: X(t.r[p]!), size: view.r === "same" ? 1 : Math.max(1e-6, (view.r === "tv" ? t.tv : t.cap) ?? 0) })), w, H, { big: view.r === "same" ? 7 : w < 600 ? 22 : 30, small: 2.2, pad: 1 });
    const marks = spots.map((s): Mark => { const t = drawn[s.i], v = t.r[p]!; return { id: t.s, x: s.x, y: s.y, r: s.r, tone: v > 0 ? "up" : v < 0 ? "down" : "flat", o: s.r > 9 ? "name" : 0.62, href: `/research/${region}/${encodeURIComponent(t.s)}`, text: circleName(t.s, t.n, s.r) }; });
    const ticks = scale.ticks.filter((v) => w >= 600 || !v || Math.abs(v) === scale.end);
    return { marks, under: <><line className="viz-grid zero" x1={X(0)} x2={X(0)} y1="0" y2={H + 4} />{ticks.map((v) => <text key={v} x={v === scale.end ? w - 2 : v === -scale.end ? 2 : X(v)} y={h - 5} textAnchor={v === scale.end ? "end" : v === -scale.end ? "start" : "middle"}>{v ? `${pct(v, Number.isInteger(v) ? 0 : 1)}${(v === scale.end && scale.over) || (v === -scale.end && scale.under) ? " or more" : ""}` : "No change"}</text>)}</> };
  }, [drawn, p, view.r, region]);
  const tip = useCallback((id: string) => {
    const t = drawn.find((x) => x.s === id);
    return t ? <Facts name={<>{t.s} <span className="k-muted">{t.n}</span></>} rows={[["Sector", tileSector(t)], ["Price", t.px == null ? "–" : price(t.px, ccy)], ...names.map((k, i): [string, string] => [k, pct(t.r[i], i ? 1 : 2)]), ["Volume against its average", t.vx == null ? "–" : `${t.vx.toFixed(1)}×`], ["Market value", t.cap == null ? "–" : bigMoney(t.cap * unit, ccy)]]} /> : null;
  }, [drawn, ccy, unit, names.join()]); // eslint-disable-line react-hooks/exhaustive-deps

  const oldAt = moodOldTime(mood, region);
  const lead = mood ? homeLead({ when: oldAt ? `At ${oldAt}` : mood.session ? `${mood.is_open ? "So far on" : "On"} ${day(mood.session)}` : "At the last close", index: mood.compare?.index ?? null, usual: mood.compare?.avg_abs ?? null,
    move: mood.moves?.find((m) => m.name === mood.compare?.index)?.change_pct ?? null, counts: countsOn(mood.breadth, mood.session) }) : null;
  const flow = mood?.flows?.rows.find((r) => r.day === mood.flows?.as_of) ?? mood?.flows?.rows[mood.flows.rows.length - 1], b = mood?.breadth;
  const counts = mood && countsFigure(b, mood.today), half = mood && half50Figure(b, mood.session);
  const net = (label: string, v: number): Figure => ({ label, value: crore(Math.abs(v)), note: `net ${v < 0 ? "sold" : "bought"} on ${day(flow!.day)}`, tone: v > 0 ? "up" : v < 0 ? "down" : undefined });
  const figures: InvestFigure[] = [...indexFigures(levels, region), ...(counts ? [upDown(counts)] : [])];
  // under what moved the index: the day's money where the market publishes it, else how wide the move was
  const more: Figure[] = flow ? [net("Foreign funds", flow.fii), net("Indian funds", flow.dii)] : [...(half ? [half] : []),
    ...(mood?.compare ? [{ label: `${mood.compare.index}'s usual day`, value: `${mood.compare.avg_abs.toFixed(2)}%`, note: `up or down, over ${mood.compare.days} sessions` }] : [])];
  const lists = mood?.movers ?? [], mv = lists.find((m) => m.index === view.mv) ?? lists[0];
  const pts = mv ? [...[...mv.taking].sort((x, y) => (x.points ?? 0) - (y.points ?? 0)), ...[...mv.adding].sort((x, y) => (x.points ?? 0) - (y.points ?? 0))] : [];
  const line = heat ? dayLine(heat, false, "map", (d) => fmtDate(d), region === "IN" ? "IST" : "ET") : null;
  const drop = (k: (typeof FILTERS)[number]) => () => set({ [k]: VIEW[k] });
  const chips = filterChips([{ label: "Period", value: view.p, fallback: "1d", options: PERIOD_OPTIONS, onRemove: drop("p") }, { label: "Companies", value: groupFor(region, view.u) && heat ? heat.universe ?? "" : "", fallback: region === "IN" ? "nifty500" : "sp500", options: heat?.universes.map((u) => ({ value: u.id, label: u.name })), onRemove: drop("u") },
    { label: "Sectors", value: picked, onRemove: drop("sec") }, { label: "Market value", value: min, options: MINS[region], unit: CAP_IN[region], onRemove: drop("min") }, { label: "Company", value: view.q, onRemove: drop("q") }]);
  const caps = useMemo(() => holdsOf((heat?.tiles ?? []).map((t) => t.cap)), [heat]);
  return (
    <>
      <Lead testId="home-lead" ready={!!mood || !!moodOff}>{lead}</Lead>
      <FilterBar label="What to show" onReset={() => reset([...FILTERS])} chips={chips}>
        <FindBox value={view.q} onChange={(q) => set({ q })} testId="home-find" />
        <Pick label="Period" value={view.p} fallback="1d" options={PERIOD_OPTIONS} custom={periodCustom(heat?.held)} onChange={(x) => set({ p: x })} testId="home-period" />
        <Pick label="Companies" value={heat?.universe ?? view.u} fallback={region === "IN" ? "nifty500" : "sp500"} disabled={!heat} options={heat?.universes.length ? heat.universes.map((u) => ({ value: u.id, label: u.name })) : [{ value: view.u, label: region === "IN" ? "NIFTY 500" : "S&P 500" }]} onChange={(u) => set({ u })} testId="home-universe" />
        <PickMany label="Sectors" options={sectors.map((s) => ({ value: s, label: s }))} on={picked} disabled={!sectors.length} onChange={(s) => set({ sec: s.join("|") })} testId="home-sectors" />
        <Pick label="Market value" value={min} fallback="" options={MINS[region]} custom={{ kind: "range", unit: CAP_IN[region], ...caps }} onChange={(m) => set({ min: m })} testId="home-min" />
      </FilterBar>
      {why && <p className="k-note" role="status">{why}</p>}
      <Card label="The market in a picture" testId="home-picture" className="viz-card inv-board">
        <div className="viz-part">
          <div className="viz-headline"><h2>{heat ? `Every ${groupName(heat)} company, by its move ${on}` : "Every company, by its move"}{heat && <span className="viz-count-of" data-testid="home-count">{drawn.length < heat.tiles.length ? `${drawn.length.toLocaleString("en-IN")} of ${heat.tiles.length.toLocaleString("en-IN")}` : drawn.length.toLocaleString("en-IN")}</span>}</h2><span className="k-note">{view.r === "same" ? "" : `A bigger circle ${view.r === "tv" ? "traded more" : "is worth more"}. `}{line && <>{line.lead}{line.day}{line.tail}</>}</span>
            <ViewControls><Pick label="Size by" value={view.r} fallback="cap" options={SIZES} onChange={(r) => set({ r })} testId="home-size" /></ViewControls></div>
          {st.failed ? <p className="k-note home-swarm">The companies couldn't be read just now. The rest of the page doesn't depend on them.</p>
            : heat && !drawn.length ? <p className="k-note home-swarm">No company matches these filters.</p>
            : <Plot testId="home-swarm" className="home-swarm" draw={heat ? draw : null} tip={tip} label={`${heat ? groupName(heat) : "The market"}: ${drawn.length} companies by their move ${on}. ${fell} fell and ${rose} rose.`} />}
          <Figures figures={figures} label="The day's figures" wait={(mood || moodOff) && levels ? 0 : 4} />
        </div>
        <div className="viz-sides even home-two">
          <div className="viz-part">
            <div className="viz-headline"><h2>What moved the {mv?.index ?? (region === "IN" ? "NIFTY 50" : "S&P 500")}</h2><span className="k-note">{mv ? `Points${mv.actual != null ? `, out of ${signedPoints(mv.actual)}` : ""}` : ""}</span>
              {lists.length > 1 && <ViewControls><Pick label="Index" value={mv!.index} fallback={lists[0].index} options={lists.map((m) => ({ value: m.index, label: m.index }))} onChange={(x) => set({ mv: x === lists[0].index ? "" : x })} testId="home-mv" /></ViewControls>}</div>
            {!mv ? <p className="k-note home-wait">{mood ? "Which companies moved the index comes with the day's own read." : moodOff ? "What moved the index couldn't be read just now." : ""}</p> : <AxisBars testId="home-movers" label={`Points each company added to or took from the ${mv.index}`} rows={pts.map((m) => ({ id: m.symbol, name: shortCo(m.name ?? m.symbol), value: m.points ?? null, text: signedPoints(m.points) }))}
              tip={(id) => { const m = pts.find((x) => x.symbol === id)!; return <Facts name={m.name ?? m.symbol} rows={[["Points", signedPoints(m.points)], ["Its own move", pct(m.change_pct, 2)], ["Symbol", m.symbol]]} />; }} />}
            <Figures figures={more} label={flow ? "What the funds did" : "How wide the move was"} testId="home-funds" />
          </div>
          <div className="viz-part">
            <div className="viz-headline"><h2>The days ahead</h2><Link className="btn quiet sm" to={withRegion(calHref("all"), region)}>Calendar</Link></div>
            {!days ? <p className="k-note home-wait" /> : !days.list.length ? <p className="k-note">{days.missing ? "The days ahead couldn't be read just now. Nothing was changed; the Calendar reads them again." : "Nothing dated in the days ahead."}</p> : <Rows label="The days ahead" testId="home-days">{days.list.map((d) => { const x = dayBox(d);
              return <BoxRow key={d.date} testId="home-day" lead={<DateTile date={d.date} tint={DATED[x.kind]} />} name={<>{d.events.map((e, i) => <span key={e.text} title={e.title}>{i > 0 && ", "}{e.text}</span>)}{parts(x.lead)}</>}>{x.rest.length > 0 ? parts(x.rest) : fmtDate(d.date, { weekday: true, year: false })}</BoxRow>; })}</Rows>}
          </div>
        </div>
      </Card>
    </>
  );
}
/** A day's counts, each a link to the page that lists them, the names behind it in its title. */
const parts = (list: DayPart[]) => list.map((x, i) => <span key={x.text}>{i > 0 && " "}<span className="nowrap"><Link to={x.to} title={x.names}>{x.text}</Link>{i < list.length - 1 && ","}</span></span>);
const groupName = (h: HeatView) => h.universes.find((u) => u.id === h.universe)?.name ?? h.index.name;

/** Every company the picture draws, as a part at the foot of the page. */
export function useInvestCompanies(region: Region, st: InvestState) {
  const { heat, kept, view, set, p, names } = st, title = heat ? `Every company of ${groupName(heat)}` : "";
  const row = useCompaniesRow({ testId: "home-companies", title, name: heat ? `${groupName(heat)} companies` : "", tiles: heat?.tiles.length ? kept : null, market: region, unit: heat?.cap_unit ?? "", index: heat?.index.r, first: `d${p}`, names, cols: view.cols, onCols: (c) => set({ cols: c }) });
  return row && { ...row, open: "wide" as const };
}
