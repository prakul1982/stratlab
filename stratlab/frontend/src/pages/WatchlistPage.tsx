import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TrendWords } from "../components/TrendWords";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { alertsApi } from "../lib/alerts";
import { checkCountsLine } from "../lib/checklistText";
import { eyebrowOf } from "../lib/eyebrow";
import { endLabel, dateOnly, fall, fmtDate, istToday, marketTz, pct, price, quoteAt } from "../lib/format";
import { quotesInBatches } from "../lib/investUi";
import { importWithRetry } from "../lib/lazyRetry";
import { liveQuote, useLiveRefresh } from "../lib/liveRefresh";
import { marketState } from "../lib/marketHours";
import { REGION_NAME, researchApi, screenCap, SETTLING, settlingNow, useRegion, useWatchlist, watchNote, watchTurns, type Quote, type Region, type WatchItem } from "../lib/research";
import { resultsFor } from "../lib/mineLayout";
import { useViewState } from "../lib/viewState";
import { labelOf, type WatchItem as ListItem, type WatchList } from "../lib/watch";
import { getLists, putItems, type WatchAnswer } from "../lib/watchApi";
import { FILE_LOCK } from "../lib/watchImport";
import { aheadKind, datesAhead, filterWatch, isDown, nextOrder, placeIn, priceOf, rowOf, sessionOf, sortWatch, standing, WATCH_ALLOWED, WATCH_FILINGS, WATCH_FILTERS, WATCH_NEXT, WATCH_SORTS, WATCH_TRENDS, WATCH_VIEW, type WatchFacts, type WatchRow } from "../lib/watchPage";
import { AlertButton, AlertDialog } from "../components/AlertForm";
import { FoBadges } from "../components/FoBadges";
import { Bell, Trash, Upload } from "../components/Icons";
import { DayList } from "../components/DayList";
import { RegionSwitch } from "../components/Research";
import { RouteSeg, WATCH_VIEWS } from "../components/RouteSeg";
import { SurvBadges } from "../components/Surveillance";
import { openMarkets } from "../components/watch/Launcher";
import { WatchPicture } from "../components/WatchPicture";
import { Card, CardHead, CsvButton, DataTable, EmptyState, ErrorState, PlanNote, Signed, Skeleton, Spark, TitleNote, usePhone, type Column } from "../components/kit";
import { BoxRow, FigureTiles, Rows, type Tint } from "../components/kit/blocks";
import { AddBox, Behind, CalmHead, ColumnPick, FilterBar, filterChips, HowMade, Pick, RangeMark, shownColumns } from "../components/viz";
import { DEMERGER_LINE } from "../components/DemergerNote";
import "./watchlist.css";

const ImportWatchlist = lazy(() => importWithRetry(() => import("../components/watch/ImportWatchlist")));

/* /research/watchlist: the companies a person watches (the owner's approval, 29 Dec 2026). Four figures, the picture (WatchPicture: the past month across, the past year up), then
 * every company's price, changes, year, place between its 52-week low and high and next date in the list, the dates ahead a day at a time, and the person's other lists. The choices and the arithmetic are lib/watchPage.ts. */

/** What At a glance knows of a company beyond the stored facts (GET /research/investor, Basic and up, the first 20 of the list). */
type Glance = { symbol: string; st_up: boolean | null; sector: { name: string; quadrant: string | null } | null; checks: { pass: number; watch: number; fail: number; na: number } | null; card: { met: number; missed: number } | null };
/** columns there to be added, off until picked; the last three are At a glance's own */
const EXTRA = ["pe", "cap", "sec", "stage", "red", "quad", "checks", "card"], GLANCE = ["quad", "checks", "card"];
/** the other lists, told apart by colour */
const LIST_TINTS: Tint[] = ["purple", "green", "gold", "blue", "orange", "teal"];
const QUAD: Record<string, string> = { leading: "Leading", improving: "Improving", weakening: "Weakening", lagging: "Lagging" };
const FLAGS = (n: number | null) => (n == null ? "–" : n ? `${n} red flag${n === 1 ? "" : "s"}` : "No red flags");

export function WatchlistPage() {
  const [region, setRegion] = useRegion();
  const { items, toggle, has, failed, retry, save } = useWatchlist();
  const { me, fail, notify, markets } = useApp();
  const phone = usePhone(), us = region === "US", cur = us ? "USD" : "INR", tz = marketTz(region);
  const { view: f, set } = useViewState("watch", WATCH_VIEW, WATCH_ALLOWED);
  const [importing, setImporting] = useState(false), [alertOn, setAlertOn] = useState<string | null>(null);
  // LIVE10A-014: the lists made in the Markets panel are here too: each can be picked, and opened there
  const [others, setOthers] = useState<WatchList[] | null>(null);
  useEffect(() => {
    let live = true;
    getLists().then((a) => { if (live) setOthers(a.lists.filter((l) => !l.default)); }).catch(() => { if (live) setOthers([]); });
    return () => { live = false; };
  }, []);
  const other = f.list ? others?.find((l) => l.id === f.list) ?? null : null;
  const mine = useMemo<{ symbol: string; name?: string | null }[] | null>(() => {
    if (f.list && others === null) return null;
    if (other) return other.items.filter((i) => i.market === region && (i.kind === "stock" || i.kind === "etf")).map((i) => ({ symbol: i.symbol, name: i.name === i.symbol ? null : i.name }));
    return items === null ? null : items.filter((w) => w.region === region);
  }, [f.list, others, other, items, region]);
  const key = mine?.map((w) => w.symbol).join(",") ?? "";

  // between the US close and its settle point the prices are the day's last prints, said as the company header says it (R13-005)
  const settling = settlingNow(markets.find((m) => m.id === region));
  // the market closed (a weekend, a holiday, after the bell): its prices are the last session's, whatever the date is in
  // its own time zone (R90-005: the US tab said "Price · today" on an Indian Saturday morning, still Friday in New York)
  const shut = (() => { const m = markets.find((x) => x.id === region); return m ? !marketState(m).open : false; })();
  const [quotes, setQuotes] = useState<Record<string, Quote | null> | null>(null);
  const [facts, setFacts] = useState<WatchFacts | "failed" | null>(null);
  const [alertCount, setAlertCount] = useState<Record<string, number>>({}), [saved, setSaved] = useState(0);
  // the server answers 24 symbols a request (each is a price read): a longer list is asked for 24 at a time, in turn, and each batch's rows fill in as it
  // comes (review 5c: every stock after the 24th showed "–"). A company added or removed keeps what is there while the list is read again.
  useEffect(() => { setQuotes(null); setFacts(null); }, [region, f.list]);
  useEffect(() => {
    let live = true;
    const syms = key ? key.split(",") : [];
    if (!syms.length) return;
    void quotesInBatches((s) => researchApi.quotes(region, s), syms, (soFar) => setQuotes((now) => ({ ...now, ...soFar })), () => live);
    api<WatchFacts>(`/research/watchlist/facts?region=${region}&symbols=${encodeURIComponent(syms.join(","))}`).then((r) => { if (live) setFacts(r); }).catch(() => { if (live) setFacts("failed"); });
    return () => { live = false; };
  }, [region, key]);
  // read again each minute while the prices are live, each row kept until its new price comes
  useLiveRefresh(!!quotes && Object.values(quotes).some((q) => liveQuote(q?.at)), () => {
    void quotesInBatches((s) => researchApi.quotes(region, s), key.split(","), (soFar) => setQuotes((now) => ({ ...now, ...Object.fromEntries(Object.entries(soFar).filter(([, q]) => q?.price != null)) })), () => true);
  });
  // how many of your alerts watch each company (DD-072)
  useEffect(() => {
    let live = true;
    alertsApi.list().then((r) => {
      const n: Record<string, number> = {};
      for (const x of r.active) if (x.region === region) n[x.symbol] = (n[x.symbol] ?? 0) + 1;
      if (live) setAlertCount(n);
    }).catch(() => undefined);
    return () => { live = false; };
  }, [region, key, saved]);

  const known = facts && facts !== "failed" ? facts : null, today = us ? new Date().toISOString().slice(0, 10) : istToday();
  const all = useMemo(() => (mine ?? []).map((w) => rowOf(w, known, quotes?.[w.symbol])), [mine, known, quotes]);
  // a filter on what is stored waits for it, rather than leaving nothing
  const left = useMemo(() => sortWatch(facts ? filterWatch(all, us ? { ...f, fil: "" } : f, today) : all, f.sort), [all, facts, f, us, today]);

  const listItem = (symbol: string, name?: string | null): ListItem => ({ id: `${region}:${symbol}`, market: region, symbol, name: name?.slice(0, 120) || symbol, kind: "stock" });
  // every change is made on the list as it is on the screen, shown at once and saved in turn (lib/saves.ts); a refused one brings the server's lists back
  const others$ = useRef(others); others$.current = others;
  const put = useCallback(async (l: WatchList, change: (xs: ListItem[]) => ListItem[]) => {
    const next = change(others$.current?.find((x) => x.id === l.id)?.items ?? l.items), take = (a: WatchAnswer) => { if (!watchTurns.due()) setOthers(others$.current = a.lists.filter((x) => !x.default)); };
    setOthers(others$.current = (others$.current ?? []).map((x) => (x.id === l.id ? { ...x, items: next } : x)));
    try { take(await putItems(l.id, next)); } catch (e) { if (!watchTurns.due()) void getLists().then(take, () => undefined); throw e; }
  }, []);
  const add = (symbol: string, r: Region, name?: string) => {
    if (other) {
      if (other.items.some((i) => i.id === `${r}:${symbol}`)) { notify(`${symbol} is already on ${other.name}.`); return; }
      put(other, (xs) => (xs.some((i) => i.id === `${region}:${symbol}`) ? xs : [...xs, listItem(symbol, name)])).then(() => notify(`${symbol} added to ${other.name}.`)).catch(fail);
      return;
    }
    if (has(r, symbol)) { notify(watchNote(symbol, true, false)); return; }
    toggle({ region: r, symbol, name: name?.slice(0, 120) ?? null }, true).then((changed) => notify(watchNote(symbol, true, changed))).catch(fail);
  };
  // a removal takes effect at once, with Undo in its message: it puts the company back where it was (DD-025)
  const remove = (symbol: string) => {
    if (other) {
      const at = other.items.findIndex((i) => i.id === `${region}:${symbol}`), it = other.items[at];
      if (!it) return;
      put(other, (xs) => xs.filter((i) => i.id !== it.id)).then(() => notify(`${symbol} removed from ${other.name}.`, { label: "Undo", run: () => { put(other, (xs) => (xs.some((i) => i.id === it.id) ? xs : [...xs.slice(0, at), it, ...xs.slice(at)])).then(() => notify(`${symbol} is back on ${other.name}.`)).catch(fail); } })).catch(fail);
      return;
    }
    const w = (items ?? []).find((x) => x.region === region && x.symbol === symbol);
    if (!w) return;
    const same = (x: WatchItem) => x.region === w.region && x.symbol === w.symbol, at = Math.max(0, (items ?? []).findIndex(same));
    toggle(w, false).then((changed) => {
      if (!changed) return;
      notify(`${w.symbol} removed from your watchlist.`, { label: "Undo", run: () => {
        save((now) => (now.some(same) ? now : [...now.slice(0, at), w, ...now.slice(at)])).then(() => notify(`${w.symbol} is back on your watchlist.`)).catch(fail);
      } });
    }).catch(fail);
  };

  // At a glance's own figures, read only once one of its columns is asked for
  const canGlance = !!me?.plan_info?.features?.investor_home, [glance, setGlance] = useState<Record<string, Glance> | "failed" | null>(null);
  const wantGlance = canGlance && !other && all.length > 0 && f.cols.split(",").some((c) => GLANCE.includes(c));
  useEffect(() => {
    setGlance(null);
    if (!wantGlance) return;
    let live = true;
    api<{ rows: Glance[] }>(`/research/investor?region=${region}`).then((x) => { if (live) setGlance(Object.fromEntries(x.rows.map((r) => [r.symbol, r]))); }).catch(() => { if (live) setGlance("failed"); });
    return () => { live = false; };
  }, [wantGlance, region, key]);
  const ofGlance = (r: WatchRow, cell: (g: Glance) => string | null | undefined): string => (!canGlance && me ? "Basic plan" : glance === null && wantGlance ? "…" : (glance !== "failed" && glance?.[r.symbol] && cell(glance[r.symbol])) || "–");

  const old = shut || Object.values(quotes ?? {}).some((q) => sessionOf(q, tz)), dayName = old ? "Last session" : "Today";
  const move = (v: number | null) => (v == null ? (facts ? "–" : "…") : <Signed value={v}>{pct(v)}</Signed>);
  const change = (r: WatchRow) => {
    const q = quotes?.[r.symbol], x = q?.change_pct, d = sessionOf(q, tz);
    // out of hours the change is the last completed session's, and says its day (R41A); a quote of an earlier day in the market's own zone is that session's too (R42-004)
    return x == null ? (quotes == null || !(r.symbol in quotes) ? "…" : "–") : <><Signed value={x}>{pct(x, 2)}</Signed>{d && <span className="k-sub-line" data-testid="watch-change-day">{fmtDate(d, { weekday: true, year: false })}</span>}</>;
  };
  const underHigh = (r: WatchRow) => (r.high == null ? null : r.high > -0.5 ? "Near its 52-week high" : `${fall(r.high).replace("−", "")} below its 52-week high`);
  const spark = (r: WatchRow) => { const c = r.line; return c.length > 20 ? <span className="hold-year"><Spark values={c} height={24} tone={c[c.length - 1] >= c[0] ? "up" : "down"} label={`${r.symbol}, the past year: ${pct((c[c.length - 1] / c[0] - 1) * 100)}`} /></span> : <span className="k-muted">{facts ? "–" : "…"}</span>; };
  const range = (r: WatchRow) => {
    const at = placeIn(r, priceOf(r));
    return at == null ? <span className="k-muted">{facts ? "–" : "…"}</span> : <RangeMark value={at} tick={placeIn(r, r.avg)} label={`${r.symbol}: ${price(priceOf(r)!, cur)}, between ${price(r.lo!, cur)} and ${price(r.hi!, cur)} in the past year${r.avg == null ? "" : `, 200-day average ${price(r.avg, cur)}`}`} />;
  };
  const next = (r: WatchRow) => (r.ahead[0] ? <>{r.ahead[0].text}<span className="k-sub-line">{fmtDate(r.ahead[0].date, { year: false })}{r.ahead.length > 1 ? ` + ${r.ahead.length - 1} more` : ""}</span></> : <span className="k-muted">{facts ? "Nothing dated" : "…"}</span>);
  const cols: Column<WatchRow>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, sortable: true, csv: (r) => r.symbol, cell: (r) => (
      // the flags sit under the name, not in a column of their own, so a phone fits the row (R63-003)
      <><Link className="link watch-name" title={r.full ?? undefined} to={`/research/${region}/${encodeURIComponent(r.symbol)}`}><b>{r.name ?? r.symbol}</b></Link>
        <span className="k-sub-line watch-sym"><span data-testid="watch-symbol">{r.symbol}</span><span className="watch-flags"><SurvBadges region={region} symbol={r.symbol} /><FoBadges region={region} symbol={r.symbol} plain /></span></span>
        {phone && underHigh(r) && <span className="k-sub-line k-muted" data-testid="watch-facts">{underHigh(r)!.replace("52-week ", "")}</span>}
        {alertCount[r.symbol] ? <span className="k-sub-line"><Link className="link" to="/alerts">{alertCount[r.symbol]} alert{alertCount[r.symbol] === 1 ? "" : "s"} on</Link></span> : null}</>) },
    { key: "full", header: "Name", csvOnly: true, csv: (r) => r.full ?? r.name, cell: () => null },
    ...(phone ? [{ key: "spark", header: "Past year", brief: true, sortable: false, csv: null, cell: spark }] as Column<WatchRow>[] : []),
    { key: "price", header: "Price", numeric: true, brief: true, sortable: true, csvHeader: `Price (${us ? "$" : "₹"})`, csv: (r) => r.price, cell: (r) => {
      const q = quotes?.[r.symbol];
      if (quotes == null || !(r.symbol in quotes)) return "…";       // its batch hasn't come yet
      if (q?.price == null) return "–";
      // LIVE20B-006: once the market has shut the price is the session's close: "Close", not the time it was last read; its day is on the change's line
      const at = shut ? "Close" : quoteAt(q.at, tz);
      const kept = q.kept ? `Last price we have, ${q.at ? fmtDate(q.at, { year: false }) : "no date"}` : null;       // Release 242: its source isn't answering
      return <>{price(q.price, cur)}{phone && <span className="k-sub-line">{change(r)}</span>}{(kept ?? at) && <span className="k-sub-line">{kept ?? at}</span>}{settling && <span className="k-sub-line" data-testid="watch-settling">{SETTLING}</span>}</>;
    } },
    { key: "day", header: dayName, numeric: true, phone: false, sortable: true, csvHeader: `${dayName} (%)`, csv: (r) => r.day, cell: change },
    { key: "m1", header: "1 month", numeric: true, phone: false, sortable: true, csvHeader: "1 month (%)", csv: (r) => r.m1, cell: (r) => move(r.m1) },
    { key: "m3", header: "3 months", numeric: true, phone: false, narrow: false, sortable: true, csvHeader: "3 months (%)", csv: (r) => r.m3, cell: (r) => move(r.m3) },
    { key: "y1", header: "1 year", numeric: true, phone: false, tight: false, sortable: true, csvHeader: "1 year (%)", csv: (r) => r.y1, cell: (r) => move(r.y1) },
    ...(phone ? [] : [{ key: "spark", header: "Past year", narrow: false, sortable: false, csv: null, cell: spark }] as Column<WatchRow>[]),
    { key: "high", header: "52-week range", phone: false, tight: false, sortable: true, csvHeader: "From the 52-week high (%)", csv: (r) => r.high,
      cell: (r) => <>{range(r)}{underHigh(r) && <span className="k-sub-line k-muted" data-testid="watch-facts">{underHigh(r)!.replace(r.high! > -0.5 ? "52-week " : "its 52-week ", "")}</span>}</> },
    { key: "next", header: "Coming up", phone: false, tight: false, sortable: true, csv: (r) => (r.ahead[0] ? `${r.ahead[0].text}, ${r.ahead[0].date}` : ""), cell: next },
    { key: "pe", header: "P/E", numeric: true, phone: false, sortable: true, cell: (r) => (r.pe == null ? "–" : r.pe.toFixed(2)) },
    { key: "cap", header: "Market value", numeric: true, phone: false, sortable: true, csvHeader: us ? "Market value ($ million)" : "Market value (₹ crore)", csv: (r) => r.cap, cell: (r) => screenCap(r.cap, region) },
    { key: "sec", header: "Sector", phone: false, sortable: true, cell: (r) => r.sector ?? "–" },
    { key: "stage", header: "Trend", phone: false, sortable: true, cell: (r) => (r.stage == null ? "–" : <>Stage {r.stage}{glance && glance !== "failed" && glance[r.symbol]?.st_up != null && <span className="k-sub-line">Supertrend {glance[r.symbol].st_up ? "up" : "down"}</span>}</>) },
    ...(us ? [] : [{ key: "red", header: "Filings, 3 months", phone: false, sortable: true, csv: (r) => r.red, cell: (r) => FLAGS(r.red) }] as Column<WatchRow>[]),
    { key: "quad", header: "Sector's place in the rotation", phone: false, cell: (r) => ofGlance(r, (g) => g.sector && (g.sector.quadrant ? QUAD[g.sector.quadrant] : g.sector.name)) },
    { key: "checks", header: "Checklist", phone: false, wrap: true, cell: (r) => ofGlance(r, (g) => g.checks && checkCountsLine(g.checks)) },
    { key: "card", header: "Management report card", phone: false, wrap: true, cell: (r) => ofGlance(r, (g) => (g.card ? `${g.card.met} of ${g.card.met + g.card.missed} targets met` : "Not checked yet")) },
    { key: "act", header: "", action: true, phone: false, cell: (r) => <span className="watch-acts">
      <button type="button" className="btn quiet sm icon-only" aria-label={`Set an alert on ${r.symbol}`} title="Set an alert" onClick={() => setAlertOn(r.symbol)}><Bell size={16} /></button>
      <button type="button" className="btn quiet sm icon-only" aria-label={`Remove ${r.symbol} from ${other ? other.name : "your watchlist"}`} title="Remove" onClick={() => remove(r.symbol)}><Trash size={16} /></button></span> },
  ];
  const shown = shownColumns(cols, f.cols, EXTRA);
  // a phone's row opens on everything the wider table has
  const rest = (r: WatchRow) => <dl className="watch-rest">{cols.filter((c) => c.phone === false && c.key !== "day" && c.key !== "act" && (canGlance || !GLANCE.includes(c.key)) && (!GLANCE.includes(c.key) || wantGlance))
    .map((c) => <div key={c.key} data-wide={c.key === "high" || c.wrap ? "" : undefined}><dt>{c.cardLabel ?? c.header}</dt><dd>{c.cell(r)}</dd></div>)}<div data-wide=""><dd>{cols[cols.length - 1].cell(r)}</dd></div></dl>;

  const sectors = useMemo(() => [{ value: "", label: "All" }, ...[...new Set(all.flatMap((r) => (r.sector ? [r.sector] : [])))].sort().map((x) => ({ value: x, label: x }))], [all]);
  const clear = () => set({ sec: "", trend: "", fil: "", next: "" });
  const drop = (k: (typeof WATCH_FILTERS)[number]) => () => set({ [k]: "" });
  const chips = filterChips([
    { label: "Sector", value: f.sec, options: sectors, onRemove: drop("sec") }, { label: "Trend", value: f.trend, options: WATCH_TRENDS, onRemove: drop("trend") },
    !us && { label: "Filings", value: f.fil, options: WATCH_FILINGS, onRemove: drop("fil") }, { label: "Coming up", value: f.next, options: WATCH_NEXT, unit: "days", onRemove: drop("next") }]);
  const sorts = WATCH_SORTS.some((o) => o.value === f.sort) ? WATCH_SORTS : [...WATCH_SORTS, { value: f.sort, label: `${cols.find((c) => c.key === f.sort.replace("-", ""))?.header ?? ""}${f.sort.startsWith("-") ? ", turned round" : ""}` }];
  const lists = [{ value: "", label: "Main list" }, ...(others ?? []).map((l) => ({ value: l.id, label: l.name }))];
  const listName = other ? other.name : `Your ${REGION_NAME[region]} watchlist`, dates = datesAhead(left), now = standing(left), many = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
  const day = (d: string) => fmtDate(d, { year: false });
  const change0 = (r: Region) => { set({ sec: "" }); setRegion(r, (p) => p.delete("sec")); };

  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/watchlist")} title="Companies you're watching" lede="Where each one stands, and what is next." infoLabel="About your watchlist"
        info={<><p>Press Watch on any company page to add it, or add one here. Saved to your account, so it's here on every device.</p><TrendWords /></>}>
        <RegionSwitch region={region} setRegion={change0} short /><RouteSeg label="Watchlist view" views={WATCH_VIEWS} />
        <span className="calm-slot" data-testid="watch-import-line"><button type="button" className="viz-pick pop-btn" aria-label="Import a watchlist" title="Import a watchlist" onClick={() => setImporting(true)}><Upload size={16} />Import</button></span>
        <AlertButton region={region} choices={(mine ?? []).map((w) => ({ region, symbol: w.symbol }))} />
      </CalmHead>
      {importing && <Suspense fallback={null}><ImportWatchlist initialList={other?.id} onClose={() => setImporting(false)} onDone={(a) => setOthers(a.lists.filter((l) => !l.default))} lock={<PlanNote plan="basic">{FILE_LOCK}</PlanNote>} /></Suspense>}
      {alertOn && <AlertDialog region={region} symbol={alertOn} onClose={() => { setAlertOn(null); setSaved((n) => n + 1); }} />}
      <FilterBar chips={chips} onReset={clear} more={[]}>
        <Pick label="List" value={other ? f.list : ""} fallback="" options={lists} onChange={(list) => set({ list, sec: "" })} testId="watch-list" />
        {/* an empty list has nothing to narrow */}
        {mine?.length !== 0 && <><Pick label="Trend" value={f.trend} fallback="" options={WATCH_TRENDS} onChange={(trend) => set({ trend })} />
        <Pick label="Sector" value={f.sec} fallback="" options={sectors} onChange={(sec) => set({ sec })} />
        {!us && <Pick label="Filings" value={f.fil} fallback="" options={WATCH_FILINGS} onChange={(fil) => set({ fil })} />}
        <Pick label="Coming up" value={f.next} fallback="" options={WATCH_NEXT} custom={{ kind: "days", min: 1, max: 365 }} onChange={(v) => set({ next: v })} /></>}
        <AddBox key={region} market={region} onAdd={add} placeholder={us ? "Add a company, like AAPL" : undefined} testId="watch-add" />
      </FilterBar>
      {mine === null ? (failed
        ? <Card><ErrorState title="Your watchlist couldn't be opened" action={{ label: "Try again", onClick: retry }}>Nothing was changed. Adding or removing a company waits until it opens.</ErrorState></Card>
        : <Card className="viz-card"><div className="watch-opening"><Skeleton label="Opening your watchlist" lines={5} /></div></Card>)
        : mine.length === 0 ? <Card><EmptyState title={other ? `No ${REGION_NAME[region]} companies on ${other.name}` : `Nothing in your ${REGION_NAME[region]} watchlist yet`}>Add a company above, or press Watch on a company page.</EmptyState></Card>
        : facts && left.length === 0 ? <Card><EmptyState title="No company matches these filters" action={{ label: "Clear filters", onClick: clear }}>{all.length} {all.length === 1 ? "company is" : "companies are"} on this list; none meets every filter.</EmptyState></Card>
        : <><FigureTiles label="Where your list stands" testId="watch-tiles" cols={4} tiles={[
            { label: dayName, icon: "list", tint: "blue", testId: "watch-today", value: now.up + now.down + now.flat === 0 ? (quotes ? "–" : "…") : <><span className="k-up">{now.up} up</span>, <span className="k-down">{now.down} down</span></>, note: now.flat ? `${now.flat} unchanged` : "against the close before" },
            { label: endLabel("Best", "in a month", now.best?.v, "in a month", "move"), icon: "upload", tint: "green", value: now.best ? now.best.r.name ?? now.best.r.symbol : facts ? "–" : "…", note: now.best ? move(now.best.v) : facts ? null : "\u00a0" },
            /* its place and every note's line are held until the prices come, so the tiles under a finger do not move */
            !facts && left.length > 1 && !now.worst ? { label: endLabel("Worst", "in a month", null, "in a month"), icon: "pulse", tint: "red", value: "…", note: "\u00a0" } : now.worst && { label: endLabel("Worst", "in a month", now.worst.v, "in a month", "move"), icon: "pulse", tint: "red", value: now.worst.r.name ?? now.worst.r.symbol, note: move(now.worst.v) },
            { label: "Next", icon: "calendar", tint: "gold", value: now.next ? many(now.next.n, "date", "dates") : facts ? "Nothing dated" : "…", note: now.next ? `on ${day(now.next.date)}` : !facts ? "\u00a0" : "no results day or ex-date announced" }]} />
          <WatchPicture rows={left} view={f} set={set} days={known?.days ?? []} region={region} wait={facts === null} failed={facts === "failed"} /></>}
      {left.length > 0 && <Card id="list" testId="watch-list-row">
        <CardHead title={<>{listName} <TitleNote>{many(left.length, "company", "companies")}</TitleNote></>} actions={<>
          <Pick label="Sort" value={f.sort} fallback="list" options={sorts} onChange={(sort) => set({ sort })} testId="watch-sort" />
          {!phone && <ColumnPick all={cols} extra={EXTRA} value={f.cols} onChange={(c) => set({ cols: c })} />}
          <CsvButton name="watchlist" label="Your watchlist" columns={shown} rows={left} text="CSV" /></>} />
        {/* cards on a phone from the start: the badges under a name arrive after the first draw (UI checker R18) */}
        <div className="watch-table"><DataTable label="Your watchlist" stack compact tap rows={left} rowKey={(r) => r.symbol} columns={phone ? cols.filter((c) => c.phone !== false) : shown} detail={phone ? { label: "More", render: rest } : undefined}
          sort={{ key: f.sort.replace("-", ""), desc: isDown(f.sort), onSort: (k) => set({ sort: nextOrder(f.sort, k) }) }} /></div>
        {!canGlance && me && f.cols.split(",").some((c) => GLANCE.includes(c)) && <PlanNote>The sector's place, the checklist and the report card are on the Basic plan.</PlanNote>}
      </Card>}
      {dates.length > 0 && <Card id="dates" testId="watch-dates">
        <CardHead title={<>Coming up <TitleNote>{many(dates.length, "date", "dates")} for {left.length === 1 ? "this company" : "these companies"}</TitleNote></>} actions={<>
          <Link className="btn quiet sm" to="/calendar">Calendar</Link><CsvButton name="watchlist dates" label="Dates ahead" columns={DATES} rows={dates} text="CSV" /></>} />
        <DayList two label="Dates ahead" today={today} rowId="watch-date" rows={dates.map((d) => ({ id: `${d.symbol}:${d.date}:${d.text}`, date: d.date, kind: aheadKind(d), title: d.name ?? d.symbol, line: d.kind === "results" && !us ? `Results, ${resultsFor("", d.date, false).replace("Q", "q")}` : d.text, to: `/research/${region}/${encodeURIComponent(d.symbol)}` }))} />
      </Card>}
      {others && others.length > 0 && <Card id="lists" testId="watch-other-lists">
        <CardHead title={<>Your other lists <TitleNote>made in the Markets panel</TitleNote></>} info="The lists made in the Markets panel. Each opens there, with its prices and charts." />
        <div className="watch-lists"><Rows label="Your other lists">
          {others.map((l, i) => <BoxRow key={l.id} icon="book" tint={LIST_TINTS[i % LIST_TINTS.length]} name={l.name} actions={<button type="button" className="btn quiet sm" aria-label={`Open ${l.name} in the Markets panel`} onClick={() => openMarkets({ open: true, list: l.id })}>Open</button>}>
            {many(l.items.length, "symbol", "symbols")}{l.items.length ? `: ${l.items.slice(0, 6).map(labelOf).join(", ")}${l.items.length > 6 ? ", …" : ""}` : ""}</BoxRow>)}
        </Rows></div>
      </Card>}
      <Behind page="watch" rows={[
        { id: "made", name: "How these figures are made", what: "where each figure comes from, in plain words", body: () => <HowMade>
          <p className="k-note">The price is the latest one, read again each minute while the market is open, or the last close. The changes over a month, three months and a year run from the last close on or before that day to the newest close, as on the Screener{known?.as_of ? ` (${dateOnly(known.as_of)})` : ""}; your own dates work the same way.</p>
          <p className="k-note">The 52-week range runs from the lowest to the highest daily close of the past year, with a tick at the average of the last 200 closes. “Below its high” is measured from the highest price of the past 52 weeks, not the highest close.</p>
          <p className="k-note">{DEMERGER_LINE}</p>
          <p className="k-note">Coming up lists the results days and ex-dates companies have announced. {us ? "Red-flag filings are counted for Indian companies only." : "Red flags are counted from the exchange filings of the last three months."} Facts to read, not advice.</p></HowMade> },
      ]} />
    </div>
  );
}

type Date1 = ReturnType<typeof datesAhead>[number];
/** what the file of dates holds */
const DATES: Column<Date1>[] = [
  { key: "co", header: "Company", csv: (d) => d.symbol, cell: () => null }, { key: "what", header: "What", csv: (d) => d.text, cell: () => null }, { key: "date", header: "Date", csv: (d) => d.date, cell: () => null },
];
