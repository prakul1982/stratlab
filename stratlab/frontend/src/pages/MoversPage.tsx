import { sectorName } from "../lib/sectorName";
import { useEffect, useMemo, useRef, useState } from "react";
import { useOrder } from "../lib/kept";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { bigMoney, fmtDate, pct, price } from "../lib/format";
import { eyebrowOf } from "../lib/eyebrow";
import { useRegion, type Region } from "../lib/research";
import { LISTS, LIST_META, MOVES, VOLUMES, WEEKS, countLine, everyOf, filterMovers, WITHIN, listFor, listOf, offHigh, offLow, pickList, shortName, times, type EveryRow, type ListId, type MoverRow, type MoversView } from "../lib/movers";
import { OWN, overWords, PERIOD_ALLOWED, PERIOD_OPTIONS, periodCustom, periodNames, placeOf, useOwnMoves } from "../lib/ownPeriod";
import { TYPED, useViewState } from "../lib/viewState";
import "./movers.css";
import { useApp } from "../lib/app";
import { marketState } from "../lib/marketHours";
import { groupFor } from "../lib/breadthPick";
import { dayLine } from "../lib/heatmap";
import { Card, ChipBar, DataTable, EmptyState, ErrorState, PlanNote, Seg, Signed, Working, usePhone, type Column } from "../components/kit";
import { Behind, BehindPart, CalmHead, filterChips, FilterBar, FindBox, holdsOf, HowMade, Lead, parseCustom, Pick, PickMany } from "../components/viz";
import { COLOURS, HEIGHTS, MoversPicture, SIZES } from "./MoversPicture";
import { Figures } from "../components/invest/Figures";
import { DEMERGER_LINE } from "../components/DemergerNote";

/* /invest/movers: a group's biggest gainers and losers at the last close, the most traded by value, the volume spikes and the 52-week
 * highs and lows, India and the US. The figures are the daily closes the heatmap already stores (one read gives every company and every
 * list; the tabs and filters change what is shown without another). Release 241 (owner): a picture of every company leads the page, the lists
 * and the CSV under it, and one row of filters works on both. Basic and up get every row, any index, the filters and the CSV; Free gets the
 * picture and the top 5 of each list for the market's default index, and says which plan has the rest. Facts only: a list is sorted by a figure. */

const MIN_CAPS: Record<Region, { value: string; label: string }[]> = {
  IN: [{ value: "", label: "Any size" }, { value: "1000", label: "₹1,000 cr and up" }, { value: "5000", label: "₹5,000 cr and up" }, { value: "20000", label: "₹20,000 cr and up" }, { value: "100000", label: "₹1 lakh cr and up" }],
  US: [{ value: "", label: "Any size" }, { value: "2000", label: "$2B and up" }, { value: "10000", label: "$10B and up" }, { value: "50000", label: "$50B and up" }, { value: "200000", label: "$200B and up" }],
};
const UNIT: Record<Region, number> = { IN: 1e7, US: 1e6 };
const CCY: Record<Region, string> = { IN: "INR", US: "USD" };
/** The unit a market value is typed in under "Custom…". */
const CAP_IN: Record<Region, string> = { IN: "₹ cr", US: "$ million" };
const FILTERS = ["u", "min", "sec", "mv", "vol", "wk", "hi", "lo", "q", "p"] as const;
const DEFAULTS = { list: "gainers", u: "", min: "", sec: "", mv: "", vol: "", wk: "", hi: "", lo: "", q: "", p: "1d", y: "vol", r: "cap", c: "move", cols: "" };
const values = (o: { value: string }[]) => o.map((x) => x.value);
const ALLOWED = { list: LISTS, mv: [...values(MOVES), TYPED], vol: [...values(VOLUMES), TYPED], wk: [...values(WEEKS), "h5", "h10", "l5", "l10"], hi: [...values(WITHIN), TYPED], lo: [...values(WITHIN), TYPED], p: PERIOD_ALLOWED, y: values(HEIGHTS), r: values(SIZES), c: values(COLOURS) };
/** The columns a reader starts with; the list's own figure and the period's change are always there. */
const FIRST_COLS = ["sec", "px", "d0", "vx", "tv", "cap"];
/** Rows drawn at a time, a computer's and a phone's: the next come as the list is scrolled (every company of the market is over 1,000 rows). */
const STEPS = [120, 40];

export function MoversPage() {
  const [region, setRegion] = useRegion();
  const { view: v, set, reset } = useViewState(`movers.${region}`, DEFAULTS, ALLOWED);
  const phone = usePhone();
  const STEP = STEPS[phone ? 1 : 0];
  const list = listFor(v.list as ListId, v);
  const minCap = MIN_CAPS[region].some((o) => o.value === v.min) || parseCustom(v.min)?.kind === "range" ? v.min : "";
  // a link from before the distance from the high and the low were their own choices (wk=h5)
  const near = (side: "h" | "l") => (v.wk[0] === side ? v.wk.slice(1) : ""), wk = v.wk === "nh" || v.wk === "nl" ? v.wk : "", hi = v.hi || near("h"), lo = v.lo || near("l");
  const [view, setView] = useState<MoversView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [again, setAgain] = useState(0);
  const seq = useRef(0);
  const universe = groupFor(region, v.u);
  useEffect(() => {
    const mine = ++seq.current;
    setBusy(true); setError(null);
    setView((w) => (w && w.market === region ? w : null));      // another market's rows are not shown in this one's units
    const q = new URLSearchParams({ market: region, every: "1" });
    if (universe) q.set("universe", universe);
    api<MoversView>(`/invest/movers?${q}`)
      .then((w) => { if (mine === seq.current) setView(w); })
      .catch((e) => {
        if (mine !== seq.current) return;
        if (e instanceof ApiError && e.status === 404 && universe) { set({ u: "" }); return; }    // a group from an old link
        setError(e instanceof ApiError ? e.message : "The movers couldn't be read."); setView(null);
      })
      .finally(() => { if (mine === seq.current) setBusy(false); });
  }, [region, universe, again]);

  const ccy = CCY[region], unit = UNIT[region];
  const { markets, me } = useApp();
  // LIVE10A-030: during the session the lists are the last close's, said as the Heatmap says it
  const open = (() => { const m = markets.find((x) => x.id === region); return m ? marketState(m).open : false; })();
  // LIVE10A-041: a Free account's plan line is drawn while the first read is out, so the lists don't jump down when it arrives (CLS 0.186)
  const locked = !!view?.locked || (!view && (me?.paid_plan ?? me?.plan) === "free");
  const meta = LIST_META[list];
  // the period: one of the six every row carries, or the reader's own two days, whose moves the server works out from the stored daily closes
  const per = locked ? "1d" : v.p, p = placeOf(per), names = periodNames(per), mine = useOwnMoves(region, per);
  const every = useMemo(() => { const rows = everyOf(view); return rows && p === OWN ? (mine.wait ? null : rows.map((r) => ({ ...r, r: [...r.r, mine.moves?.stocks[r.s] ?? null] }))) : rows; }, [view, p, mine.wait, mine.moves]);
  const sectors = useMemo(() => [...new Set((every ?? []).map((r) => sectorName(r.sec)))].sort(), [every]);
  const picked = useMemo(() => v.sec.split("|").filter((s) => sectors.includes(s)), [v.sec, sectors]);
  // the rows the filters leave: what the picture draws, the figures count and the lists hold
  const kept = useMemo(() => every && (locked ? every : filterMovers(every, { sectors: picked, min: minCap, mv: v.mv, vol: v.vol, wk, hi, lo, q: v.q, p })), [every, locked, picked, minCap, v.mv, v.vol, wk, hi, lo, v.q, p]);
  const lst = view?.lists[list];
  const own = useMemo<MoverRow[]>(() => (kept && !locked ? listOf(kept, list, p) : mine.wait ? [] : (lst?.rows ?? []).map((r) => ({ ...every?.find((e) => e.s === r.s), ...r }))), [kept, locked, list, p, lst, every, mine.wait]);
  const total = kept && !locked ? own.length : lst?.total ?? 0;
  const asOf = view?.as_of ? fmtDate(view.as_of) : null;
  // LIVE13A-012/-029: the live round's prices in the session and the day's last trades after the bell, said as such
  const line = view ? dayLine(view, open, "lists", (d) => fmtDate(d), region === "IN" ? "IST" : "ET") : null;
  const over = overWords(per);
  const said = p && (list === "gainers" || list === "losers") ? `The largest ${list === "gainers" ? "rises" : "falls"} ${over}${p === OWN ? "" : " to the close"}.` : meta.what;
  const what = view?.live && !view.live.close ? said.replace("at the close", "so far today").replace("the closing price", "the latest price").replace("to the close", "to the latest price") : said;
  const pxHead = line?.price === "Last close" || !line ? "Close" : line.price;

  type Col = Column<MoverRow> & { get?: (r: MoverRow) => number | string | null };
  const change = (i: number): Col => ({ key: `d${i}`, header: names[i], numeric: true, brief: i === p, cell: (r) => { const c = i ? (r as EveryRow).r?.[i] ?? null : r.chg; return <Signed value={c} fmt={(x) => pct(x, i ? 1 : 2)} />; },
    get: (r) => (i ? (r as EveryRow).r?.[i] ?? null : r.chg), csv: (r) => (i ? (r as EveryRow).r?.[i] ?? null : r.chg), csvHeader: `${names[i]} (%)` });
  const figure = (key: string, header: string, get: (r: MoverRow) => number | null, say: (x: number) => string, csvHeader: string): Col =>
    ({ key, header, numeric: true, cell: (r) => { const x = get(r); return x == null ? "–" : say(x); }, get, csv: get, csvHeader });
  const own52 = list === "highs" || list === "lows";
  const all: Col[] = [
    { key: "sec", header: "Sector", wrap: true, phone: false, cell: (r) => sectorName((r as EveryRow).sec), get: (r) => sectorName((r as EveryRow).sec), csv: (r) => sectorName((r as EveryRow).sec) },
    figure("px", pxHead, (r) => r.px, (x) => price(x, ccy), `${pxHead} (${ccy})`),
    ...names.map((_, i) => change(i)),
    figure("vx", "Volume vs average", (r) => r.vx, times, "Volume vs 20-session average (×)"),
    figure("vol", "Volume", (r) => r.vol, (x) => Math.round(x).toLocaleString(region === "IN" ? "en-IN" : "en-US"), "Volume (shares)"),
    figure("avg", "Average volume", (r) => r.avg, (x) => Math.round(x).toLocaleString(region === "IN" ? "en-IN" : "en-US"), "20-session average volume (shares)"),
    figure("tv", "Value traded", (r) => r.tv, (x) => bigMoney(x, ccy), `Value traded (${ccy})`),
    figure("cap", "Market value", (r) => r.cap, (x) => bigMoney(x * unit, ccy), `Market value (${view?.cap_unit ?? ""})`),
    ...(locked && !own52 ? [] : [figure("hi", "52-week high", (r) => r.hi, (x) => price(x, ccy), `52-week high (${ccy})`), figure("offhi", "From the high", offHigh, (x) => (Math.round(x * 10) ? pct(x) : "At high"), "From the 52-week high (%)"),
      figure("lo", "52-week low", (r) => r.lo, (x) => price(x, ccy), `52-week low (${ccy})`), figure("offlo", "From the low", offLow, (x) => (Math.round(x * 10) ? pct(x) : "At low"), "From the 52-week low (%)")]),
  ];
  const must = [`d${p}`, ...(list === "highs" ? ["hi"] : list === "lows" ? ["lo"] : [])];
  // a link to one of the lists (?list=losers) opens the table it names
  const [params, setParams] = useSearchParams();
  useEffect(() => { if (params.get("list") && !params.has("open")) setParams((q) => { const n = new URLSearchParams(q); n.set("open", "lists"); return n; }, { replace: true, preventScrollReset: true }); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const chosen = v.cols ? v.cols.split(".").filter((k) => all.some((c) => c.key === k)) : FIRST_COLS;
  const on = all.filter((c) => chosen.includes(c.key) || must.includes(c.key)).map((c) => c.key);
  const drawnCols: Col[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (r) => <Link className="link" to={`/research/${region}/${encodeURIComponent(r.s)}`}><b>{r.s}</b>{r.n && r.n.replace(/\s/g, "").toUpperCase() !== r.s.toUpperCase() && <span className="k-sub-line k-muted">{r.n}</span>}</Link>,
      get: (r) => r.s, csv: (r) => r.n, csvHeader: "Company" },
    { key: "sym", header: "Symbol", csvOnly: true, cell: (r) => r.s, csv: (r) => r.s },
    ...all.filter((c) => on.includes(c.key)),
  ];
  const cols = drawnCols.map((x): Col => ({ ...x, sortable: true }));

  // the table's own order: the list's figure, until a header is pressed
  const listKey = list === "gainers" || list === "losers" || own52 ? `d${p}` : list === "traded" ? "tv" : "vx";
  const [sort, setSort] = useOrder<{ key: string; desc: boolean } | null>("companies", null);
  const sortedOf = useRef(`${list} ${v.p} ${region}`);
  useEffect(() => { const now = `${list} ${v.p} ${region}`; if (sortedOf.current !== now) { sortedOf.current = now; setSort(null); } }, [list, v.p, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const by = sort && cols.some((c) => c.key === sort.key) ? sort : { key: listKey, desc: list !== "losers" && list !== "lows" };
  const rows = useMemo(() => {
    const col = sort && cols.find((c) => c.key === by.key);
    if (!col?.get) return own;
    const get = col.get;
    return [...own].sort((a, b) => { const x = get(a), y = get(b); if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1; return (by.desc ? -1 : 1) * (typeof x === "string" ? x.localeCompare(String(y)) : x - (y as number)); });
  }, [own, by.key, by.desc, sort]); // eslint-disable-line react-hooks/exhaustive-deps
  const [drawn, setDrawn] = useState(STEP);
  useEffect(() => setDrawn(STEP), [own, STEP]);

  const name = view?.universe_name ?? "";
  const counted = lst ? countLine(own.length, total) : "";
  const tableLabel = `${name}: ${meta.label}, ${view?.live && line ? line.source : `close of ${asOf ?? "the last day"}`}`;
  const day = view ? fmtDate(view.live?.day ?? view.as_of, { year: false }) : "";
  // the figures under the picture count the companies in it; Free's 52-week lists come as counts only
  const c = (r: EveryRow) => r.r[p] ?? 0;
  const count = (ok: (r: EveryRow) => boolean) => (kept ?? []).filter(ok);
  const of = `of ${(kept?.length ?? 0).toLocaleString("en-IN")}`;
  const first = (l: MoverRow[]) => l.slice(0, 2).map((r) => r.s).join(", ") || "None that day";
  const highs = !kept || locked ? view?.lists.highs.rows ?? [] : listOf(kept, "highs", p), lows = !kept || locked ? view?.lists.lows.rows ?? [] : listOf(kept, "lows", p);
  const strip = kept ? [
    { label: "Rose", value: count((r) => c(r) > 0).length.toLocaleString("en-IN"), note: of, tone: "up" as const }, { label: "Fell", value: count((r) => c(r) < 0).length.toLocaleString("en-IN"), note: of, tone: "down" as const },
    { label: "Volume spikes", icon: "pulse" as const, tint: "orange" as const, value: count((r) => (r.vx ?? 0) > 1).length.toLocaleString("en-IN"), note: "above their 20-day average" },
    ...(view?.marks ? [{ label: "New 52-week highs", value: String(locked ? view.lists.highs.total : highs.length), note: first(highs) }, { label: "New 52-week lows", value: String(locked ? view.lists.lows.total : lows.length), note: first(lows) }] : []),
  ] : [];
  const lead = useMemo(() => {
    const all1 = every?.filter((r) => r.chg != null) ?? [];
    if (!all1.length) return null;
    const r = all1.reduce((a, b) => (Math.abs(b.chg!) > Math.abs(a.chg!) ? b : a));
    return `${shortName(r.n)} ${r.chg! > 0 ? "rose" : "fell"} ${Math.abs(r.chg!).toFixed(1)}%${r.vx != null && r.vx >= 1.5 ? ` on ${r.vx >= 10 ? Math.round(r.vx) : r.vx.toFixed(1)} times its usual volume` : ""}, the largest move of the day.`;
  }, [every]);
  const drop = (k: (typeof FILTERS)[number]) => () => set({ [k]: DEFAULTS[k] });
  const chips = locked ? [] : filterChips([
    { label: "Stocks", value: universe && view ? view.universe : "", fallback: region === "IN" ? "nifty500" : "sp500", options: view?.universes.map((u) => ({ value: u.id, label: u.name })), onRemove: drop("u") },
    { label: "Period", value: v.p, fallback: "1d", options: PERIOD_OPTIONS, onRemove: drop("p") },
    { label: "Sectors", value: picked, onRemove: drop("sec") }, { label: "Move", value: v.mv, options: MOVES, unit: "%", onRemove: drop("mv") }, { label: "Volume", value: v.vol, options: VOLUMES, unit: "×", onRemove: drop("vol") },
    { label: "Market value", value: minCap, options: MIN_CAPS[region], unit: CAP_IN[region], onRemove: drop("min") }, { label: "52 weeks", value: wk, options: WEEKS, onRemove: drop("wk") },
    { label: "From its 52-week high", value: hi, options: WITHIN, unit: "%", onRemove: () => set({ hi: "", wk }) }, { label: "From its 52-week low", value: lo, options: WITHIN, unit: "%", onRemove: () => set({ lo: "", wk }) }, { label: "Company", value: v.q, onRemove: drop("q") },
  ]);
  const changed = chips.length > 0, behindSet = locked ? 0 : [minCap, wk, hi, lo].filter(Boolean).length;
  // what each "Custom…" may be of: what the group's own rows hold
  const holds = useMemo(() => { const e = every ?? []; return { cap: holdsOf(e.map((r) => r.cap)), mv: holdsOf(e.map((r) => r.r[p])), vol: holdsOf(e.map((r) => r.vx)), hi: holdsOf(e.map((r) => Math.abs(offHigh(r) ?? 0))), lo: holdsOf(e.map((r) => Math.abs(offLow(r) ?? 0))) }; }, [every, p]);
  const off = locked || !view;
  const picks = every && <PickMany whole label="Columns" options={all.map((x) => ({ value: x.key, label: String(x.header) }))} on={on} onChange={(k) => set({ cols: k.filter((x) => !must.includes(x) || chosen.includes(x)).join(".") })} testId="mv-cols" />;
  return (
    <div className="k-page mv-page">
      <CalmHead eyebrow={eyebrowOf("/invest/movers")} title="Movers">
        <Seg label="Market" value={region} onChange={(x) => { if (x !== region) setRegion(x as Region, (q) => { for (const k of ["u", "min", "sec"]) q.delete(k); }); }} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
      </CalmHead>
      <Lead testId="mv-lead" ready={!!error || (!!view && !mine.wait)}>{lead}</Lead>
      {locked && <PlanNote plan="basic">Free shows every company in the picture and the top 5 of each list for the market's main index. Every row, any index, the filters and the CSV are on the {view?.plan ?? "Basic"} plan.</PlanNote>}
      {/* LIVE12A-005: the filters are drawn while the first read is out (disabled), so what is under them doesn't jump down when it comes */}
      <div data-testid="mv-controls">
        <FilterBar onReset={() => reset([...FILTERS])} chips={chips} moreSet={behindSet} more={[
          { name: "Size", children: <Pick label="Market value" value={locked ? "" : minCap} fallback="" disabled={off} onChange={(m) => set({ min: m })} options={MIN_CAPS[region]} custom={{ kind: "range", unit: CAP_IN[region], ...holds.cap }} testId="mv-min" /> },
          { name: "The year's range", children: <>
            <Pick label="52 weeks" value={locked ? "" : wk} fallback="" disabled={off || !view?.marks} onChange={(m) => set({ wk: m, hi, lo })} options={WEEKS} testId="mv-wk" />
            <Pick label="From its 52-week high" value={locked ? "" : hi} fallback="" disabled={off || !view?.marks} onChange={(m) => set({ hi: m, wk })} options={WITHIN} custom={{ kind: "range", unit: "%", ...holds.hi }} testId="mv-hi" />
            <Pick label="From its 52-week low" value={locked ? "" : lo} fallback="" disabled={off || !view?.marks} onChange={(m) => set({ lo: m, wk })} options={WITHIN} custom={{ kind: "range", unit: "%", ...holds.lo }} testId="mv-lo" /></> }]}>
          {!locked && <FindBox value={v.q} onChange={(q) => set({ q })} testId="mv-find" />}
          <Pick label="Stocks" value={view?.universe ?? ""} fallback={view?.universes.length ? (region === "IN" ? "nifty500" : "sp500") : undefined} disabled={off} onChange={(u) => set({ u })} options={view?.universes.length ? view.universes.map((u) => ({ value: u.id, label: u.name })) : [{ value: "", label: region === "IN" ? "NIFTY 500" : "S&P 500" }]} />
          <Pick label="Period" value={locked ? "1d" : v.p} fallback="1d" disabled={off} onChange={(x) => set({ p: x })} options={PERIOD_OPTIONS} custom={periodCustom(view?.held)} testId="mv-period" />
          <PickMany label="Sectors" options={sectors.map((s) => ({ value: s, label: s }))} on={picked} disabled={off || !sectors.length} onChange={(s) => set({ sec: s.join("|") })} testId="mv-sectors" />
          <Pick label="Move" value={locked ? "" : v.mv} fallback="" disabled={off} onChange={(m) => set({ mv: m })} options={MOVES} custom={{ kind: "range", unit: "%", ...holds.mv }} testId="mv-move" />
          <Pick label="Volume" value={locked ? "" : v.vol} fallback="" disabled={off} onChange={(m) => set({ vol: m })} options={VOLUMES} custom={{ kind: "range", unit: "×", ...holds.vol }} testId="mv-vol" />
        </FilterBar>
        {mine.why && <p className="k-note" role="status" data-testid="mv-days-off">{mine.why}</p>}
      </div>
      {error ? <ErrorState title="The movers couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : view?.pending ? (
          <Card><EmptyState title="The movers fill in after the next market close">Each stock's day is worked out once a day from its daily close, after the market shuts. The lists appear here on their own once that has run.</EmptyState></Card>
        ) : (
          <>
            {(!view || every || mine.wait) && (
              <Card label="Every company by its move" testId="mv-card" className="viz-card inv-board">
                <MoversPicture rows={kept} of={every?.length ?? 0} date={line && <span data-testid="mv-day">{line.lead}<b>{line.day}</b>{line.tail}</span>} region={region} ccy={ccy} unit={unit} p={p} names={names} over={over} locked={locked} day={p === OWN ? "" : day} view={v} set={set} />
                <Figures figures={strip} wait={view ? 0 : 5} label={`The day in figures, ${day}`} />
              </Card>)}
            {!view ? <Card className="mv-wait"><Working label="Reading the market's closes" /></Card> : (
              <Behind page="movers" rows={[
                { id: "lists", testId: "movers", name: `${name}: ${meta.label.toLowerCase()}`, count: rows.length, what: "and the other lists: gainers, losers, most traded, volume spikes, 52-week highs and lows",
                  csv: locked ? null : { name: `movers ${name} ${meta.label}`, label: tableLabel, columns: cols, rows },
                  body: () => (
                    <BehindPart label="The movers" info={`From each stock's ${view.live && line ? line.source : `daily close${asOf ? ` of ${asOf}` : ""}`}. A stock with no trade on that day is left out. ${what}`}>
                      <div className="mv-lists"><ChipBar label="List" wrap value={list} onChange={(k) => set(pickList(k as ListId, v))} options={LISTS.map((k) => ({ value: k, label: LIST_META[k].label }))} />{!phone && picks}</div>
                      <p className="mv-facts" data-testid="mv-facts">
                        {counted && <span>{counted}</span>}
                        <span><b>{(kept && !locked ? kept.length : view.matching).toLocaleString("en-IN")}</b> {(kept && !locked ? kept.length : view.matching) === 1 ? "company" : "companies"} {view.live ? "traded that day" : "with a close that day"}{changed ? " under these filters" : ""}</span>
                        {locked && lst && lst.total > own.length && <span>{(lst.total - own.length).toLocaleString("en-IN")} more on the {view.plan ?? "Basic"} plan.</span>}
                      </p>
                      {busy && <Working small label="Reading the new settings" />}
                      {phone && own.length > 0 && <div className="viz-filters"><Pick label="Sort by" value={`${by.key}:${by.desc ? "d" : "a"}`} onChange={(x) => { const [key, d] = x.split(":"); setSort({ key, desc: d === "d" }); }}
                        options={cols.filter((x) => x.get).flatMap((x) => (typeof x.header === "string" ? [true, false].map((d) => ({ value: `${x.key}:${d ? "d" : "a"}`, label: `${x.header}, ${x.numeric ? (d ? "high to low" : "low to high") : d ? "Z to A" : "A to Z"}` })) : []))} />{picks}</div>}
                      <DataTable label={tableLabel} columns={cols} rows={rows.slice(0, drawn)}
                        sort={{ key: by.key, desc: by.desc, onSort: (key) => setSort(by.key === key ? { key, desc: !by.desc } : { key, desc: !!cols.find((x) => x.key === key)?.numeric }) }}
                        more={rows.length > STEP ? { total: rows.length, load: () => setDrawn((n) => n + STEP), noun: "companies" } : undefined}
                        rowKey={(r) => r.s} stack compact
                        empty={changed ? "No company in this list matches these filters." : own52 && !view.marks ? "The 52-week highs and lows appear after the next daily close run." : "None at this close."} />
                    </BehindPart>) },
                { id: "made", name: "How these figures are made", what: "the closes read, the usual volume, and the 52-week marks", body: () => (
                  <HowMade>
                    <p>The biggest gainers and losers over the period you pick, the most traded, volume spikes and new 52-week highs and lows, from each stock's daily close.</p>
                    <p>A volume spike is a day above the stock's own average volume of its last 20 sessions. A 52-week high or low counts from the exchange's own day highs and lows of the past year.</p>
                    <p>{DEMERGER_LINE}</p>
                    <p><a className="link" href="/status">When each dataset was last updated</a></p>
                  </HowMade>) },
              ]} />
            )}
          </>
        )}
      <p className="k-note">The same top 5 lists are on the public pages for <a className="link" href="/stocks/in/movers">India</a> and <a className="link" href="/stocks/us/movers">the US</a>. Facts, not advice.</p>
    </div>
  );
}
