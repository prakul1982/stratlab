import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { CAL_KEPT, askedShow, calDefault, calHref, keptShow, type CalKept, type CalShow } from "../lib/calendarShow";
import { fmtDate, istToday } from "../lib/format";
import { inMarket, loadEvents, usClock, type EventsView } from "../lib/marketEvents";
import { useMenuSpace } from "../lib/menuSpace";
import { usePersisted } from "../lib/persist";
import { useRegion, useWatchlist, type Region } from "../lib/research";
import { MINE_NAME, SPACES } from "../lib/spaces";
import type { IpoList } from "../lib/ipo";
import { TYPES, TYPE_NAME, actionRows, callRows, ipoRows, mergeRows, resultRows, type CalRow, type CalType } from "../lib/calendarRows";
import type { ResultRow, ResultDay } from "./ResultsPage";
import type { ActionRow } from "./CorpActionsPage";
import { RegionSwitch } from "../components/Research";
import { EventsPage } from "./trade/EventsPage";
import { MoneyCalendarPage } from "./money/MoneyCalendarPage";
import { indexChoices, SIZE_NAME, type Facets } from "../components/CalendarFilters";
import { Card, CardHead, CsvButton, DataTable, ErrorState, PageHeader, Seg, Skeleton, usePhone, type Column, TitleNote } from "../components/kit";
import { Behind, CalmHead, filterChips, FilterBar, FindBox, HowMade, Lead, Pick, PickMany, PictureWait } from "../components/viz";
import { CalBoxes, countsOf, keepCounts, useCalCounts, type CalCounts } from "../components/calendar/CalBoxes";
import { CalDay, CalDays, KIND_LONG, useShowBelow } from "../components/calendar/CalDays";
import { CAL_AHEAD, CAL_FILTERS, CAL_ORDER, CAL_SPANS, CAL_VIEW, firstDay, sizeChoices, spanTitle, weeksGrid, windowOf } from "../lib/calendarWeeks";
import { dayIso, dayNo } from "../lib/ipoView";
import { TYPED, useViewState } from "../lib/viewState";
import { callTime, type CallRow } from "./EarningsCallsPage";

/* The one Calendar (IA-1 item 3; cal94, owner 26 Nov: one Calendar, fixed in the sidebar). One row of filters switches what it shows:
 * every date, your stocks' results and ex-dates, the market's events and F&O expiries, results days, dividends and splits, IPO dates,
 * or the person's own money dates. It opens on the dates for where you are (lib/calendarShow); the filter is the address, and the last
 * one picked in each space is kept on this device. The market events and money dates are those pages' own full views (reminders, your
 * own dates, the calendar feed), at their old addresses; the others are a box a day (picture 48, approved 29 Dec 2026: a week to eight or any two days), one
 * day read in full under them, and every date as one table a switch away, read from the same answers as the research tables (Results, Corporate actions, IPOs), so the two never disagree. */

type ResultsView = { weeks: { from: string; to: string; rows: ResultRow[]; days?: ResultDay[] }[]; facets: Facets; today: string; later?: { total: number; rows: Later[] }; filters?: { sector: string; index: string } };
/** a company announced for after next week: its day and what the notice says */
interface Later { symbol: string; name: string | null; date: string; when?: string | null; purpose?: string; mine?: boolean }
type CorpView = { ahead: ActionRow[]; ahead_total?: number };
type CallsView = { rows: CallRow[]; more: number; full: boolean; plan_needed: string | null };
type MoneyView = { events: { id: string; date: string; title: string; cat: string; detail: string }[] };

// in this page's own download: loaded on their own after it, the title was drawn twice and the page moved (CLS)

/** Each table filter: the kinds of date it lists, its title and line, and the research table it links to for the full picture. */
const VIEWS: Record<Exclude<CalShow, "events" | "money">, { types: CalType[]; title: string; lede: string; full?: [string, string] }> = {
  all: { types: TYPES, title: "All dates", lede: "Results days, corporate actions, IPO dates, company calls, the market's own events and your money dates, day by day." },
  mine: { types: ["results", "action", "call"], title: "My stocks' dates", lede: "Results days, dividends, splits, other corporate actions and company calls of your holdings, watchlist, notebooks and paper sessions." },
  results: { types: ["results"], title: "Results days", lede: "The companies announcing results, day by day.", full: ["/research/results", "Results"] },
  actions: { types: ["action"], title: "Dividends and splits", lede: "Dividends, bonus issues, splits and other corporate actions by ex-date.", full: ["/research/corporate-actions", "Corporate actions"] },
  ipos: { types: ["ipo"], title: "IPO dates", lede: "IPO openings, closings, allotments and listings, India's or the US's.", full: ["/invest/ipos", "IPOs"] },
  calls: { types: ["call"], title: "Company calls", lede: "Results calls and meetings with analysts or investors, from the companies' own notices.", full: ["/research/earnings-calls", "Earnings calls"] },
};

export function CalendarPage() {
  const space = useMenuSpace();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const { me } = useApp();
  const { items: watching } = useWatchlist();
  const [kept, setKept] = usePersisted<CalKept>(CAL_KEPT, {});
  const asked = askedShow(pathname, search);
  const remembered = keptShow(kept, space);
  // My space and Invest open on your stocks' dates when you have a watchlist or holdings: decided once the watchlist is read
  const waiting = !asked && !remembered && space !== "trade" && space !== "money" && !me?.has_holdings && watching === null;
  const show: CalShow | null = asked ?? remembered ?? (waiting ? null : calDefault(space, !!me?.has_holdings || !!watching?.length));
  const pick = (v: string) => {
    const next = v as CalShow;
    setKept((cur) => ({ ...(cur && typeof cur === "object" ? cur : {}), [space]: next }));
    if (next !== show || !asked) navigate(calHref(next));
  };
  const eyebrow = `${space === "mine" ? MINE_NAME : SPACES[space].label} · Calendar`;
  if (show === "events" || show === "money") return show === "events" ? <EventsPage top={<Boxes show={show} onPick={pick} />} eyebrow={eyebrow} /> : <MoneyCalendarPage top={(own?: number) => <Boxes show={show} onPick={pick} own={own} />} eyebrow={eyebrow} />;
  if (!show) return <div className="k-page"><PageHeader eyebrow={eyebrow} title="Calendar" /><Card><Skeleton label="Reading the calendars" /></Card></div>;
  return <DatesTable key={show} show={show} eyebrow={eyebrow} onShow={pick} />;
}

/** The eight boxes on the two pages that read only their own dates; `own`: how many that page lists itself. */
function Boxes({ show, onPick, own }: { show: "events" | "money"; onPick: (v: string) => void; own?: number }) {
  const [region] = useRegion(), counts = useCalCounts(region, CAL_VIEW.span, true);
  return <CalBoxes show={show} counts={own == null ? counts : { ...counts, [show]: own }} onPick={onPick} />;
}

/** The lists the server gives a page at a time, read until the last day wanted (kept data, no outside read): at most `most` pages. */
async function untilDay<T extends { id: string }>(first: T[], more: boolean, day: (r: T) => string, until: string, next: (offset: number) => Promise<T[]>, most = 12): Promise<T[]> {
  let out = first;
  for (let k = 0; more && k < most && out.length && day(out[out.length - 1]) <= until; k++) {
    const page = await next(out.length), fresh = page.filter((r) => !out.some((x) => x.id === r.id));
    if (!fresh.length) break;
    out = [...out, ...fresh];
  }
  return out;
}

/** The dates of the kinds `show` lists, as a picture of the next weeks and as one table of the same dates under it; one row of filters moves both. */
function DatesTable({ show, eyebrow, onShow }: { show: Exclude<CalShow, "events" | "money">; eyebrow: string; onShow: (v: string) => void }) {
  const view = VIEWS[show];
  const types = view.types;
  const want = (t: CalType) => types.includes(t);
  const [region, setRegionKept] = useRegion();
  const scope = show === "mine" ? "mine" : "all";
  const { view: f, set, reset } = useViewState("calendar", CAL_VIEW, { span: [...CAL_SPANS.map((o) => o.value), TYPED], order: CAL_ORDER.map((o) => o.value), fo: ["", "1"] }, ["q", "day"]);
  const [params] = useSearchParams();
  // a sector or an index of one market is not the other's
  const setRegion = (r: Region) => { if (f.sector || f.index || f.fo) set({ sector: "", index: "", fo: "" }); setRegionKept(r, (p) => { for (const k of ["sector", "index", "fo"]) p.delete(k); }); };
  // AUTO-LOAD (site87, owner: no "Show all N on <day>"): a day of "every company" with more results than the first answer holds is read in
  // full on its own as the reader nears the end of the table or of that day's cell, one day at a time (DE-026); each day's whole list replaces its first rows
  const [fullDays, setFullDays] = useState<Record<string, ResultRow[]>>({});
  const dayBusy = useRef<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<ResultsView | null | "error">(null);
  const [corp, setCorp] = useState<CorpView | null | "error">(null);
  const [ipos, setIpos] = useState<IpoList | null | "error">(null);
  const [ev, setEv] = useState<EventsView | null | "error">(null);
  const [calls, setCalls] = useState<CallsView | null | "error">(null);
  const [money, setMoney] = useState<MoneyView | null | "error">(null);
  const [tries, setTries] = useState(0);
  // the words typed reach the server a moment after the last key
  const [q, setQ] = useState(f.q);
  useEffect(() => { const t = setTimeout(() => setQ(f.q.trim()), f.q ? 300 : 0); return () => clearTimeout(t); }, [f.q]);
  const narrowed: Record<string, string> = scope === "all" ? { size: f.size, sector: f.sector, index: f.index, fo: f.fo && region === "IN" ? "true" : "" } : {};
  const qs = (extra: Record<string, string> = {}) => {
    const p = new URLSearchParams({ region, scope, ...narrowed, q, ...extra });
    for (const [k, v] of [...p]) if (!v) p.delete(k);
    return p.toString();
  };
  const asked = qs();
  // the days: from today (Monday, on a weekend) for the weeks picked, or the two days typed; each filter reads only its own kinds of date, up to the last of them
  const guess = istToday();
  const today = res && res !== "error" ? res.today : guess;
  const { from: since, to: until } = windowOf(today, f.span), typed = f.span.startsWith("c:"), long = dayNo(until) - dayNo(today) > 21;
  const gen = useRef(0);
  useEffect(() => {
    let live = true;
    const ticket = ++gen.current;
    dayBusy.current = null; setBusy(false);
    setRes(null); setCorp(null); setCalls(null); setFullDays({});
    // the results calendar always, as it says the market's own day; past next week it gives every company it has announced
    api<ResultsView>(`/research/results?${qs({ later: want("results") ? "3000" : "0" })}`).then((x) => live && setRes(x)).catch(() => live && setRes("error"));
    const far = windowOf(guess, f.span).to;
    if (want("action")) api<CorpView>(`/research/corp-actions?${asked}`)
      .then(async (x) => ({ ...x, ahead: await untilDay(x.ahead, (x.ahead_total ?? 0) > x.ahead.length, (r) => r.ex_date, far, (o) => api<CorpView>(`/research/corp-actions?${qs({ part: "ahead", offset: String(o) })}`).then((y) => y.ahead)) }))
      .then((x) => live && setCorp(x)).catch(() => live && setCorp("error"));
    // India's calls and meets (the US's are its results days). A plan with this week's calls only is asked for those, and its own stocks are picked out here
    if (want("call") && region === "IN") {
      const path = (o = 0, own = scope === "mine") => { const p = new URLSearchParams(asked); p.delete("scope"); if (own) p.set("scope", "mine"); if (o) p.set("offset", String(o)); return `/research/earnings-calls?${p}`; };
      const free = async () => { const p = new URLSearchParams(asked); for (const k of ["scope", "q"]) p.delete(k); return api<CallsView>(`/research/earnings-calls?${p}`); };
      api<CallsView>(path()).catch((e) => { if (e instanceof ApiError && e.status === 402) return free(); throw e; })
        .then(async (x) => ({ ...x, rows: await untilDay(x.rows, x.more > 0, (r) => r.date, far, (o) => api<CallsView>(path(o)).then((y) => y.rows)) }))
        .then((x) => { if (live && ticket === gen.current) setCalls(scope === "mine" ? { ...x, rows: x.rows.filter((r) => r.mine) } : x); }).catch(() => live && setCalls("error"));
    }
    return () => { live = false; };
  }, [asked, f.span, tries]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!want("ipo")) return;
    let live = true;
    setIpos(null);
    api<IpoList>(`/invest/ipos?market=${region}`).then((x) => live && setIpos(x)).catch(() => live && setIpos("error"));
    return () => { live = false; };
  }, [region, tries]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!want("event")) return; let live = true; loadEvents().then((x) => live && setEv(x ?? "error")); return () => { live = false; }; }, [tries]);   // eslint-disable-line react-hooks/exhaustive-deps
  // LIVE13A-011: read once the results calendar has said its day (read before it, on a guessed window, and again after it, the list
  // was drawn, emptied and drawn again: CLS 0.278 on a first load)
  const resReady = res !== null;
  const everReady = useRef(false);
  if (resReady) everReady.current = true;
  const ready = everReady.current;
  useEffect(() => {
    if (!ready || !want("money")) return;
    let live = true;
    setMoney(null);
    api<MoneyView>(`/money/calendar?start=${today}&end=${until}&cats=tax,money,custom`).then((x) => live && setMoney(x)).catch(() => live && setMoney("error"));
    return () => { live = false; };
  }, [today, until, tries, ready]);   // eslint-disable-line react-hooks/exhaustive-deps

  const rows = useMemo(() => {
    const ok = <T,>(v: T | null | "error"): v is T => !!v && v !== "error";
    const words = q.toLowerCase(), named = (r: CalRow) => !words || `${r.name} ${r.symbol ?? ""}`.toLowerCase().includes(words);
    const parts: CalRow[][] = [];
    // the companies' own dates are lib/calendarRows', the Invest home's Coming up reads the same (inv96)
    if (ok(res)) {
      parts.push(resultRows([...res.weeks.flatMap((w) => w.rows).filter((r) => !fullDays[r.date.slice(0, 10)]), ...Object.values(fullDays).flat()], today));
      parts.push(resultRows((res.later?.rows ?? []).filter((r) => r.date <= until).map((r) => ({ ...r, region })), today));
    }
    if (ok(corp)) parts.push(actionRows(corp.ahead, until));
    if (ok(calls)) parts.push(callRows(calls.rows, until, (r) => callTime(r as CallRow)).filter(named));
    if (ok(ipos)) parts.push(ipoRows([...(ipos.tabs.upcoming ?? []), ...(ipos.tabs.open ?? []), ...(ipos.tabs.closed ?? [])], today, until).filter(named));
    if (ok(ev)) parts.push(ev.events.filter((e) => inMarket(e, region)).map((e) => (region === "US" ? usClock(e) : e)).filter((e) => e.date >= today && e.date <= until).map((e) => ({
      id: `ev:${e.id}`, date: e.date, type: "event" as const, name: e.title, to: "/trade/events", tag: e.time ?? undefined, line: ev.kinds[e.kind] ?? "Market event",
      fact: e.figure ? [e.time ? `Published, ${e.time} ${region === "US" ? "ET" : "IST"}` : "Published", e.figure] as [string, string] : e.time ? ["Time", `${e.time} ${region === "US" ? "ET" : "IST"}`] as [string, string] : undefined, detail: [e.time ? `${e.time} ${region === "US" ? "ET" : "IST"}` : null, e.figure ?? null].filter(Boolean).join(" · ") || ev.kinds[e.kind] || "" })).filter(named));
    if (ok(money)) parts.push(money.events.filter((e) => e.date >= today && e.date <= until && (region !== "US" || e.cat !== "tax")).map((e) => ({
      id: `money:${e.id}`, date: e.date, type: "money" as const, name: e.title, to: "/money/calendar", line: e.detail || "My money date", detail: e.detail })).filter(named));
    const kinds = f.kinds.split(",").filter(Boolean);
    return mergeRows(parts).filter((r) => types.includes(r.type) && (!kinds.length || types.length < 2 || kinds.includes(r.type)) && (!typed || r.date >= since) && r.date <= until);
  }, [res, corp, ipos, ev, calls, money, types, today, since, until, typed, region, fullDays, q, f.kinds]);

  const failed = ([[res, "results"], [corp, "corporate actions"], [ipos, "IPOs"], [calls, "company calls"], [ev, "market events"], [money, "your money dates"]] as const).filter(([v]) => v === "error").map(([, w]) => w);
  const loading = res === null || (want("action") && corp === null) || (want("call") && region === "IN" && calls === null) || (want("ipo") && ipos === null) || (want("event") && ev === null) || (want("money") && money === null);
  // size, sector, index and F&O narrow the companies' own dates (results, corporate actions, calls), on every company
  const narrows = scope === "all" && (want("results") || want("action") || want("call"));
  // a day of "every company" that has more results than came in this answer is read in full as the reader nears the end (DE-026)
  const cut = res && res !== "error" && scope === "all" && want("results") && (!f.kinds || f.kinds.split(",").includes("results")) ? res.weeks.flatMap((w) => w.days ?? []).filter((d) => d.date >= (typed ? since : today) && d.date <= until && d.count > d.shown && !fullDays[d.date]) : [];
  const waiting = useMemo(() => Object.fromEntries(cut.map((d) => [d.date, d.count - d.shown])), [res, fullDays, scope, today, since, until, f.kinds]);   // eslint-disable-line react-hooks/exhaustive-deps
  const loadDay = (date = cut[0]?.date) => {
    if (!date || dayBusy.current || !cut.some((d) => d.date === date)) return;
    dayBusy.current = date; setBusy(true);
    const ticket = gen.current, put = (rows: ResultRow[]) => { if (ticket === gen.current) setFullDays((cur) => ({ ...cur, [date]: rows.filter((r) => r.date.slice(0, 10) === date) })); };
    api<ResultsView>(`/research/results?${qs({ day: date, later: "0" })}`).then((x) => put(x.weeks.flatMap((w) => w.rows)))
      .catch(() => put(res && res !== "error" ? res.weeks.flatMap((w) => w.rows) : []))
      .finally(() => { if (ticket === gen.current) { dayBusy.current = null; setBusy(false); } });
  };
  const hiddenResults = cut.reduce((a, d) => a + d.count - d.shown, 0);
  // the filters' own choices are kept while the next answer is on its way, so the row never empties
  const kept = useRef<{ region: Region; facets: Facets } | null>(null);
  if (res && res !== "error") kept.current = { region, facets: res.facets };
  const facets = kept.current?.region === region ? kept.current.facets : null;
  const cols: Column<CalRow>[] = [
    { key: "date", header: "Day", rowHeader: true, sortValue: (r) => Date.parse(r.date), cell: (r) => <span className="nowrap">{fmtDate(r.date, { weekday: true, year: false })}{r.date === today ? " · today" : ""}</span> },
    { key: "type", header: "Type", cell: (r) => TYPE_NAME[r.type] },
    { key: "name", header: "What", wrap: true, sortValue: (r) => r.name, cell: (r) => <><Link className="link" to={r.to}>{r.name}</Link>{r.mine && <span className="k-note k-muted"> · yours</span>}</> },
    { key: "detail", header: "Detail", wrap: true, cell: (r) => r.detail || <span className="k-muted">–</span> },
  ];
  const phone = usePhone();
  const total = rows.length + hiddenResults;
  const day = (iso: string) => fmtDate(iso, { weekday: true, year: false });
  const sectors = facets?.sectors ?? [];
  const callsCut = want("call") && calls && calls !== "error" && !calls.full ? calls.plan_needed : null;
  const one = (k: keyof typeof CAL_VIEW) => () => set({ [k]: CAL_VIEW[k] }), sizes = sizeChoices(SIZE_NAME), sectorName = region === "IN" ? "Sector" : "Industry division";
  const sectorOptions = [{ value: "", label: "All" }, ...sectors.map((s) => ({ value: s.name, label: s.name })), ...(f.sector && !sectors.some((s) => s.name === f.sector) ? [{ value: f.sector, label: f.sector }] : [])];
  const indices = [{ value: "", label: "Any" }, ...indexChoices(facets?.indices ?? [], f.index).map((i) => ({ value: i.id, label: i.name }))], fos = [{ value: "", label: "All stocks" }, { value: "1", label: "F&O stocks only" }];
  const kindsHere = types.filter((t) => t !== "call" || region === "IN").map((t) => ({ value: t, label: KIND_LONG[t] })), kindsOn = f.kinds.split(",").filter((k) => kindsHere.some((o) => o.value === k)), several = kindsHere.length > 1;
  const title = show === "all" ? spanTitle(today, f.span) : view.title;
  const chipsSet = filterChips([{ label: "Find", value: f.q, onRemove: one("q") }, { label: "Days", value: f.span, fallback: "2", options: CAL_SPANS, onRemove: one("span") },
    several && { label: "Kinds", value: kindsOn, options: kindsHere, onRemove: one("kinds") },
    narrows && { label: "Company size", value: f.size, options: sizes, onRemove: one("size") }, narrows && { label: sectorName, value: f.sector, options: sectorOptions, onRemove: one("sector") },
    narrows && { label: "Index", value: f.index, options: indices, onRemove: one("index") }, narrows && region === "IN" && { label: "F&O", value: f.fo, options: fos, onRemove: one("fo") }]);
  const table = { label: `Every date, ${title.replace(/^The/, "the")}`, name: "Every date" };
  // the boxes: this page's own count, and every other kind's while no filter narrows them (a box pressed keeps the filters, so its count would not be what it opens)
  const narrow = !!(q || f.size || f.sector || f.index || f.fo || f.kinds), others = useCalCounts(region, f.span, show !== "all" && !loading && !typed);
  const counts: CalCounts = loading || failed.length ? {} : show === "all" ? countsOf(rows, hiddenResults) : { ...(narrow || typed ? {} : others), [show]: total };
  const countKey = JSON.stringify(counts);
  useEffect(() => { if (show === "all" && !loading && !narrow && !typed && !failed.length) keepCounts(region, f.span, counts); }, [countKey, loading, narrow]);   // eslint-disable-line react-hooks/exhaustive-deps
  // one day read under the boxes: the one pressed, else today or the first day with a date; or every date as one table
  const grid = useMemo(() => weeksGrid(rows, today, f.span, f.order, waiting), [rows, today, f.span, f.order, waiting]);
  const every = f.day === "all" || (!f.day && (params.get("open") ?? "").split(",").includes("dates"));      // (an address from before opened the table as a row under the picture)
  const cells = [...grid.lead, ...grid.cells], picked = cells.find((c) => c.date === f.day) ?? cells.find((c) => c.date === firstDay(grid, today)) ?? null, dayName = picked ? new Date(`${picked.date}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "long", timeZone: "UTC" }) : "";
  // a day with more results than came with the first answer is read in full as soon as it is the one shown
  useEffect(() => { if (!loading && !every && picked && waiting[picked.date]) loadDay(picked.date); }, [picked?.date, loading, every, waiting, busy]);   // eslint-disable-line react-hooks/exhaustive-deps
  const under = useShowBelow<HTMLDivElement>(every ? "all" : f.day);
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrow} title={title} label="Calendar" info={view.lede} infoLabel="What these dates are">
        <RegionSwitch region={region} setRegion={setRegion} short />
        <Link className="btn quiet sm" to="/money/calendar#feed" data-testid="cal-phone">Add to my phone's calendar</Link>
      </CalmHead>
      <Lead ready={!loading}><span data-testid="cal-count">
        {loading ? "Reading the calendars…" : failed.length && !total ? `No date was read, ${day(today)} to ${day(until)}.` : `${total.toLocaleString("en-IN")} date${total === 1 ? "" : "s"}, ${day(since > today && typed ? since : today)} to ${day(until)}.`}
        {narrows && (f.size || f.sector || f.index || f.fo) && show === "all" ? " Size, sector, index and F&O narrow the companies' dates, not the market's or yours." : ""}
        {callsCut && <> Company calls after this week are on the <Link className="link" to="/plans">{callsCut} plan</Link>.</>}
        {view.full && <> Each company's figures and every filter are on the <Link className="link" to={view.full[0]}>{view.full[1]}</Link> page.</>}
      </span></Lead>
      {!phone && <CalBoxes show={show} counts={counts} onPick={onShow} />}
      <FilterBar onReset={() => reset([...CAL_FILTERS])} chips={chipsSet} moreSet={narrows ? [f.index, f.fo].filter(Boolean).length : 0}
        more={narrows ? [{ name: "The company", children: <>
          <Pick label="Index" value={f.index} fallback="" onChange={(v) => set({ index: v })} options={indices} />
          {region === "IN" && <Pick label="F&O" value={f.fo} fallback="" onChange={(v) => set({ fo: v })} options={fos} />}</> }] : undefined}>
        {phone && <CalBoxes show={show} counts={counts} onPick={onShow} />}
        <FindBox label="Find a company or an event" value={f.q} onChange={(v) => set({ q: v })} testId="cal-find" aside />
        <Pick label="Days" value={f.span} fallback="2" onChange={(v) => set({ span: v })} options={CAL_SPANS} custom={{ kind: "dates", min: today, max: dayIso(dayNo(today) + CAL_AHEAD) }} />
        {several && <PickMany label="Kinds" options={kindsHere} on={kindsOn} onChange={(on) => set({ kinds: on.length === kindsHere.length ? "" : on.join(",") })} testId="cal-kinds" />}
        {narrows && <>
          <Pick label="Company size" value={f.size} fallback="" onChange={(v) => set({ size: v })} options={sizes} />
          <Pick label={sectorName} value={f.sector} fallback="" onChange={(v) => set({ sector: v })} options={sectorOptions} />
        </>}
      </FilterBar>
      {failed.length > 0 && <ErrorState title={`Some dates couldn't be read: ${failed.join(", ")}`} action={{ label: "Try again", onClick: () => setTries((x) => x + 1) }}>The rest are below.</ErrorState>}
      {/* LIVE13A-011: the list is drawn once, when every calendar has answered (drawn as each came, rows were added and taken away) */}
      <Card label="The days ahead" testId="cal-picture">
        {loading ? <PictureWait high={phone ? 300 : 500} label="Reading the calendars" />
          : <CalDays missed={failed.length > 0} grid={grid} today={today} span={f.span} order={f.order} onOrder={(v) => set({ order: v })} picked={every ? null : picked?.date ?? null} onPick={(d) => set({ day: d })} types={types.filter((t) => t !== "call" || region === "IN")} />}
      </Card>
      {!loading && picked && <div ref={under} data-testid="cal-under"><Card label="The dates">
        <CardHead title={<>{every ? table.name : dayName} <TitleNote>{every ? `${total.toLocaleString("en-IN")}, ${title.replace(/^The/, "the")}` : `${picked.date === today ? "today, " : ""}${picked.count ? picked.count.toLocaleString("en-IN") : "no"} date${picked.count === 1 ? "" : "s"}`}</TitleNote></>} actions={<>
          <Seg label="Dates shown" value={every ? "all" : "day"} onChange={(v) => set({ day: v === "all" ? "all" : picked.date })} options={[{ value: "day", label: `This day, ${picked.count.toLocaleString("en-IN")}` }, { value: "all", label: `All ${total.toLocaleString("en-IN")}` }]} />
          <CsvButton name="money calendar" label={every ? table.label : `Dates of ${dayName}`} columns={cols} rows={every ? rows : picked.rows} /></>} />
        {every ? <div data-testid="cal-all"><DataTable stack label={table.label} columns={cols} rows={rows} rowKey={(r) => r.id}
            more={hiddenResults > 0 ? { total, load: () => loadDay(), busy, noun: "dates" } : undefined}
            empty={show === "mine" ? "Nothing dated for your stocks in these days." : "Nothing dated in these days for this choice."} /></div>
          : <CalDay missed={failed.length > 0} cell={picked} busy={waiting[picked.date] ?? 0} />}
      </Card></div>}
      {!loading && <Behind page="calendar" rows={[
        { id: "made", name: "How these dates are made", what: "where each kind comes from, and how far ahead", body: () => <HowMade>
          <p className="k-note">{view.lede}</p>
          {scope === "mine" && <p className="k-note">Your stocks are your holdings, watchlist, notebooks and paper sessions.</p>}
          <p className="k-note">Results days and company calls are from the companies' own notices to the exchanges; ex-dates, IPO dates, expiries and holidays from the exchanges; your money dates from what you entered.{narrows ? " Size, sector, index and F&O narrow the companies' results, corporate actions and calls." : ""}</p>
          <p className="k-note">A date further out is fuller as it comes nearer: most companies announce a results day one to three weeks before it.{region === "US" && long && want("results") ? " US results days are read three weeks ahead." : ""}</p></HowMade> },
      ]} />}
    </div>
  );
}
