import { DocSearchLink } from "../components/DocSearchLink";
import { openMarkets } from "../components/watch/Launcher";
import { getLists } from "../lib/watchApi";
import { labelOf, type WatchList } from "../lib/watch";
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, type ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { addRecent, readRecent } from "../lib/recent";
import { asOf, dayIn, fmtDate, fmtTime, marketTz, pct, price, quoteAt, safeHref, signed } from "../lib/format";
import { HELP } from "../lib/help";
import { marketState } from "../lib/marketHours";
import { eyebrowOf } from "../lib/eyebrow";
import {
  REGION_NAME, SETTLING, atPrice, holderRowName, STARTER_TICKERS, bigMoney, canonTicker, linkLabel, settlingNow, indexWhen, metricText, monthsOld, priceLabel, pulseClosedDay, pulseDelayedAt, pulseLede, researchApi, resultsFiled, scaleFor, staleQuarter, trendValue, useRegion, useWatchlist, watchNote, withMore,
  type Company, type CompareAI, type Idea, type IndexLevel, type PulseAI, type PulseData, type Quote, type Region, type WatchItem, type InsiderRow,
} from "../lib/research";
import { askAgain, PULSE_PENDING_EVERY_MS, PULSE_SLOW_MS, pulseLoad } from "../lib/pulseLoad";
import { bseTwinMoved, delistedLine, regionOf } from "../lib/researchFormat";
import {
  AIRead, aiLimited, aiReason, EarningsBars, MarginCascade, MetricsGrid, NewsList, PriceChart, QuarterTable, QuoteTable, RegionSwitch,
  Shareholding, SourcesNote, StarButton, TrendBars,
} from "../components/Research";
import { prefetchCompanyChart, preloadPriceChart } from "../charts/price/lazy";
import { loadSurveillance } from "../lib/surveillance";
import { loadEtfGaps } from "../lib/etfGaps";
import { loadFoChanges } from "../lib/foChanges";
import { AlertButton } from "../components/AlertForm";
import { FollowButton } from "../components/FollowCompany";
import { CompanyDownloads } from "../components/CompanyDownloads";
import { comparePage } from "../lib/compareDeck";
import { CompanyCard } from "../components/company/CompanyCard";
import { CompanyWebPage } from "../components/company/CompanyWebPage";
import { DcfCard } from "../components/company/DcfCard";
import { alertsApi } from "../lib/alerts";
import { Layers, Trash } from "../components/Icons";
import { liveQuote, useLiveRefresh } from "../lib/liveRefresh";
import { useShareCompany } from "../components/ShareCompany";
import type { WebState } from "../lib/companyPage";
import { seekTo } from "../lib/seekTo";
import { AskDeck } from "../components/AskDeck";
import { MoreMenu } from "../components/MoreMenu";
import { suggestions, type Suggestion } from "../components/CompanyCombobox";
import { companyName, knownName, rememberName, useDocTitle } from "../lib/title";
import { DealsPanel } from "../components/Deals";
import { StoredNote, StoredStamp, useStoredRefresh } from "../components/StoredStamp";
import { SaveButton } from "../components/SavedSearches";
import { readSnap } from "../lib/savedSnap";
import { BizUpdatesPanel } from "../components/BizUpdates";
import { NamedHoldersPanel } from "../components/NamedHolders";
import { FundMovesPanel } from "../components/FundMoves";
import { CompanyLinksCard } from "../components/CompanyLinks";
import { SurvBadges } from "../components/Surveillance";
import { EtfGapBadge, EtfGapDetailView } from "../components/EtfGap";
import { typingFirst } from "../lib/typingFirst";
import { companyRows, moodBehindNote, moodDay, moverRows, PULSE_TITLE, PULSE_AI_RETRY_MS, PULSE_AI_TRIES, PULSE_UPDATING_NOTE, pulseAskAgain, pulseBeingWritten } from "../lib/pulseMood";
import { Behind, BehindPart, CalmHead, customLabel, filterChips, FilterBar, holdsOf, HowMade, Lead, Pick } from "../components/viz";
import { ownDates, periodCustom } from "../lib/periods";
import { useViewState } from "../lib/viewState";
import { MOOD_INDEX, moodLead } from "../lib/moodDays";
import { MOOD_ALLOWED, MOOD_OVER, MOOD_SEC, MOOD_VIEW, MOOD_WAYS, MOOD_WORLD, MoodPicture, overCustom, sectorKept, sectorMove, useSectorsOver } from "./MoodPicture";
import { BreadthTable, calendarRows, CalendarTable, FlowsTable, GlobalTable, HeadlinesTable, HotTable, IndexTable, MoodCard, moodSectorCols, MoodSkeleton, moodOldTime, MoversTable, RiskTable, SectorsTable, ThemesTable, TopicsTable, usePulseMood } from "./PulseMood";
import { FoBadges } from "../components/FoBadges";
import { IndexBadges } from "../components/IndexBadges";
import { FilingsPanel } from "../components/Filings";
import { UsFilingsCards } from "../components/UsFilings";
import { filerName } from "../lib/themeFormat";
import { CompanyActions } from "../components/CorpActions";
import { CompanyTables } from "../components/CompanyTables";
import { RouteSeg, WATCH_VIEWS } from "../components/RouteSeg";
import {
  Badge, Card, CardHead, ChartFrame, CsvButton, DataTable, Delta, EmptyState, ErrorState, Field, FormGrid, PageHeader, PageNav, PlanNote, Seg, Signed, Skeleton, StockPicker,
} from "../components/kit";
import { ReportScope } from "../components/kit/ReportFigure";
import { importWithRetry } from "../lib/lazyRetry";
import { FILE_LOCK } from "../lib/watchImport";
// Import a watchlist (owner, 12 Nov): downloaded only when it is opened
const ImportWatchlist = lazy(() => importWithRetry(() => import("../components/watch/ImportWatchlist")));
import { resultDay, type ResultRow } from "./ResultsPage";
import { pairKey, quotesInBatches } from "../lib/investUi";

export { ResultsPage, resultDay, type ResultRow } from "./ResultsPage";
export { ScanPage, RotationPage, FilingsPage } from "./ResearchScans";

/** Hand a company (and optionally an idea) to the New notebook page. */
function useTestOnStratLab() {
  const nav = useNavigate();
  return (c: { region: Region; symbol: string; instrument_id?: string | null }, idea?: Idea) =>
    nav("/new", { state: { prefill: { market: c.region, symbol: c.symbol, instrumentId: c.instrument_id ?? null, text: idea?.text ?? "" } } });
}

/** The day's index levels: a figure for each, with its change (today's only when it is today's, R7T-003) and where it sits
 * against its 52-week high. */

/** The day a quote's change is of when it isn't today in the market's time zone: the server's `change_day`, else the
 *  quote's own session day. Null for today's. */
function sessionOf(q: { change_day?: string | null; at?: string | null } | null | undefined, tz: string): string | null {
  if (!q) return null;
  if (q.change_day) return q.change_day;
  const d = q.at ? dayIn(q.at, tz) : null, today = dayIn(new Date(), tz);
  return d && today && d < today ? d : null;
}

/** An index's market zone, from its name (India's are NIFTY and SENSEX), for the time of a delayed level. */
const indexTz = (name: string) => marketTz(/NIFTY|SENSEX/.test(name) ? "IN" : "US");

export function IndexStrip({ indices, missing }: { indices: IndexLevel[] | null; missing?: string[] }) {
  if (!indices) return <div className="k-skel-index"><Skeleton label="Loading the market" lines={2} /></div>;          // the table's height while it loads (LIVE3-012)
  if (!indices.length) return <EmptyState title="Index levels are unavailable right now">They come back on their own; this page checks again when you open it.</EmptyState>;
  // a table, not tiles each with its own small line (MOOD-1, the owner's "wherever you can, just make a table")
  return <IndexTable indices={indices} missing={missing} dayText={(d) => fmtDate(d, { year: false })} whenOf={(i) => indexWhen(i, (d) => fmtDate(d, { year: false }), (t) => fmtTime(t, { tz: indexTz(i.name), zone: true }))} />;
}

/** A box that finds a company by name or symbol and opens its page. */
function OpenCompany({ region, label = "Company", autoFocus, query }: { region: Region; label?: string; autoFocus?: boolean; query?: string }) {
  const nav = useNavigate();
  return (
    <Field label={label}>
      {(id) => <StockPicker id={id} market={region} autoFocus={autoFocus} clearOnPick search={query}
        placeholder={region === "IN" ? "Search by name or symbol, like HDFC Bank or TITAN" : "Search by name or ticker, like Nvidia or AAPL"}
        onPick={(s, r) => nav(`/research/${r}/${encodeURIComponent(s)}`)} />}
    </Field>
  );
}

/** The market's index levels and headlines for a region, as the pulse pages load them: asked again while the server's first
 * read is pending, "Still loading…" with Retry after PULSE_SLOW_MS, an error with Try again when the request failed
 * (R24-001: on an iPhone the skeleton stayed for ever). */
function usePulse(region: Region) {
  const [data, setData] = useState<PulseData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [slow, setSlow] = useState(false);
  const [again, setAgain] = useState(0);
  useEffect(() => {
    let live = true, tries = 0;
    let next: ReturnType<typeof setTimeout> | undefined;
    setData(null); setError(null); setSlow(false);
    const late = setTimeout(() => { if (live) setSlow(true); }, PULSE_SLOW_MS);
    const load = () => researchApi.pulse(region).then((d) => {
      if (!live) return;
      if (askAgain(d.pending, tries++)) { next = setTimeout(load, PULSE_PENDING_EVERY_MS); return; }
      if (d.pending) { setSlow(true); return; }
      setData(d);
    }).catch((e) => { if (live) setError((e as Error).message || "The index levels couldn't be read."); });
    load();
    return () => { live = false; clearTimeout(late); if (next) clearTimeout(next); };
  }, [region, again]);
  // the levels again each minute while they're live, in place: a failed read keeps the ones shown
  const reload = () => { researchApi.pulse(region).then((d) => { if (!d.pending && d.indices.length) setData((cur) => (cur ? d : cur)); }).catch(() => undefined); };
  // a delayed level is asked for again too: the next read may be live (LIVE14A-001)
  useLiveRefresh(!!data?.indices.some((i) => i.live || i.delayed), reload);
  return { data, error, slow, state: pulseLoad({ data, error, slow }), retry: () => setAgain((n) => n + 1), reload };
}

/** The index levels card's body for each loading state. */
function PulseLevels({ p }: { p: ReturnType<typeof usePulse> }) {
  if (p.state === "error") return <ErrorState title="The index levels couldn't be read" action={{ label: "Try again", onClick: p.retry }}>{p.error}</ErrorState>;
  if (p.state === "slow") {
    return (
      <div className="k-row" role="status" data-testid="pulse-slow">
        <span className="k-small k-muted">Still loading… The index levels are taking longer than usual.</span>
        <button type="button" className="btn quiet sm" onClick={p.retry}>Retry</button>
      </div>
    );
  }
  return <IndexStrip indices={p.data?.indices ?? null} missing={p.data?.missing} />;
}

/* ================= Companies (home) ================= */
/** "Look up a company": finding a company, with the market's levels and headlines beside it. It is not a second home:
 * themes and tools are on the Invest home and in the menu (DD-002). */
export function ResearchHome() {
  const [region, setRegion] = useRegion();
  // ?q= (Ctrl K's "deep dive …" for a name it couldn't place): the box opens with it typed, its matches listed
  const [params] = useSearchParams();
  const q = (params.get("q") ?? "").slice(0, 40);
  const p = usePulse(region);
  const pulse = p.data;
  const { me } = useApp();
  const recent = useMemo(() => readRecent(me?.id), [me?.id]);
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research")} title="Look up a company"
        lede={<>Search any Indian or US company for its price, valuation, growth, news and an AI read. Your watchlist, results days and red flags are on the <Link to="/invest" className="link">Invest home</Link>.</>} />
      <div className="k-toolbar"><RegionSwitch region={region} setRegion={setRegion} /></div>
      <Card>
        <CardHead title="Find a company" />
        <OpenCompany key={q} region={region} autoFocus={typingFirst()} query={q || undefined} />
        <div className="k-row">
          <span className="k-small k-muted">Try</span>
          {STARTER_TICKERS[region].map((s) => <Link key={s} to={`/research/${region}/${s}`} className="btn quiet sm">{s}</Link>)}
        </div>
        {recent.length > 0 && <div className="k-row" data-testid="recent-companies">
          <span className="k-small k-muted">Opened lately</span>
          {recent.map((x) => <Link key={`${x.region}-${x.symbol}`} to={`/research/${x.region}/${encodeURIComponent(x.symbol)}`} className="btn quiet sm" title={x.name}>{x.symbol}</Link>)}
        </div>}
      </Card>
      <Card>
        <CardHead title={`${REGION_NAME[region]} today`} info={HELP.researchPulse} actions={<Link to={`/research/pulse?region=${region}`} className="btn quiet sm">Market mood in full →</Link>} />
        <PulseLevels p={p} />
      </Card>
      {pulse && pulse.headlines.length > 0 && <Card><CardHead title="Market headlines" /><NewsList items={pulse.headlines} /></Card>}
    </div>
  );
}

/* ================= One company ================= */
/** An outside page in a new tab (only http and https addresses). */
const openOut = (url: string) => { const h = safeHref(url); if (h) window.open(h, "_blank", "noopener,noreferrer"); };

/** A symbol that isn't listed: say so plainly, offer the listed companies whose name or symbol is close, and a search box.
 * Nothing failed, so there is no "Try again". */
function NoSuchCompany({ region, sym, eyebrow }: { region: Region; sym: string; eyebrow: string }) {
  const [near, setNear] = useState<Suggestion[] | null>(null);
  const [other, setOther] = useState<Suggestion[]>([]);
  useEffect(() => {
    let live = true;
    const q = sym.replace(/[^A-Z0-9&]/gi, "").slice(0, 6);       // the start of what was typed finds near spellings
    (q.length >= 2 ? suggestions(q, region) : Promise.resolve([])).then((r) => live && setNear(r.slice(0, 5))).catch(() => live && setNear([]));
    // the other market's company of that name (RC6-002: "BERKSHIRE" with India chosen was a dead end, though the US list has it)
    setOther([]);
    if (q.length >= 2) suggestions(q, region === "IN" ? "US" : "IN").then((r) => live && setOther(r.slice(0, 3))).catch(() => undefined);
    return () => { live = false; };
  }, [region, sym]);
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrow} title={`No listed company called ${sym}`} />
      <Card>
        <EmptyState title={`${sym} isn't ${region === "IN" ? "an NSE symbol or BSE code" : "a US ticker"} we know`}>
          {region === "IN" ? "Use the NSE symbol (like RELIANCE or TCS), the BSE code for a company listed only on BSE, or search by name below." : "Use the exact ticker (like AAPL or NVDA), or search by name below."}
        </EmptyState>
        {near && near.length > 0 && (
          <div className="k-row" aria-label="Close matches">
            <span className="k-small k-muted">Did you mean</span>
            {near.map((s) => <Link key={`${s.market}:${s.id}`} className="btn quiet sm" to={`/research/${s.market}/${encodeURIComponent(s.id)}`} title={s.name}>{s.symbol}</Link>)}
          </div>
        )}
        {other.length > 0 && (
          <div className="k-row" aria-label={`Matches in ${region === "IN" ? "the United States" : "India"}`}>
            <span className="k-small k-muted">In {region === "IN" ? "the United States" : "India"}</span>
            {other.map((s) => <Link key={`${s.market}:${s.id}`} className="btn quiet sm" to={`/research/${s.market}/${encodeURIComponent(s.id)}`} title={s.name}>{s.symbol}</Link>)}
          </div>
        )}
        <OpenCompany region={region} label="Look up a company" autoFocus={typingFirst()} />
      </Card>
    </div>
  );
}
/** A market research doesn't cover (/research/XX/TCS): said so, with the two markets it does, never India's page
 * opened silently (DD-005). */
function NoSuchMarket({ market, sym }: { market: string; sym: string }) {
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research")} title={`No market called ${market.toUpperCase().slice(0, 12)}`} />
      <Card>
        <EmptyState title="Research covers India and the US">
          Company pages are at /research/IN/ for India and /research/US/ for the US.
        </EmptyState>
        {sym && <div className="k-row">
          <Link className="btn quiet sm" to={`/research/IN/${encodeURIComponent(sym)}`}>{sym.toUpperCase()} in India</Link>
          <Link className="btn quiet sm" to={`/research/US/${encodeURIComponent(sym)}`}>{sym.toUpperCase()} in the US</Link>
        </div>}
      </Card>
    </div>
  );
}

export function CompanyPage() {
  const { region: r = "IN", symbol = "" } = useParams();
  if (!regionOf(r)) return <NoSuchMarket market={r} sym={symbol.slice(0, 20)} />;
  return <CompanyView />;
}

/** The company page's three views (R211), as the address says them (?view=analysis); the overview when it says none. */
const DeepPart = lazy(() => importWithRetry(() => import("./DeepDive")).then((m) => ({ default: m.DeepPart })));
const COMPANY_VIEWS = ["overview", "analysis", "filings", "dcf"] as const;
/** rel219: the view a link into one part of the page opens ("…/TCS#filings" from Market Watch, "#co-peers" from the public page). */
const PART_VIEW: Record<string, (typeof COMPANY_VIEWS)[number]> = { "co-peers": "analysis", "co-statements": "analysis", "co-holding-history": "analysis", filings: "filings",
  "business-updates": "filings", "named-holders": "filings", "fund-moves": "filings", deals: "filings", "corporate-actions": "filings", "us-owners": "filings" };
/** Its own table, or a section of the full analysis by its id ("#te-peers": components/theme/usePieces goes there). */
const partView = (part: string) => PART_VIEW[part] ?? (part.startsWith("te-") ? "analysis" as const : undefined);

function CompanyView() {
  const { region: r = "IN", symbol = "" } = useParams();
  const region: Region = regionOf(r) ?? "IN";
  // BRK.B is BRK-B's page, at BRK-B's address (R13-001): the server answers either, the address says one
  const sym = canonTicker(region, symbol);
  const moved = sym !== symbol.toUpperCase();
  const { fail, focus, me } = useApp();
  const meId = useRef(me?.id);
  meId.current = me?.id;
  const test = useTestOnStratLab();
  const [c, setC] = useState<Company | null>(null);
  const [error, setError] = useState<{ message: string; missing: boolean } | null>(null);
  const [results, setResults] = useState<{ next: ResultRow | null; last: ResultRow | null } | null>(null);
  const [tries, setTries] = useState(0);
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const part = useLocation().hash.slice(1);
  const view = COMPANY_VIEWS.find((v) => v === params.get("view")) ?? partView(part) ?? "overview";
  const [web, setWeb] = useState<WebState | "wait">("wait");
  // a view's own reads start when it is first opened (opening the full analysis is what the plan counts), and it stays as it was left
  const [opened, setOpened] = useState<Record<string, boolean>>({});
  useEffect(() => { setOpened({}); }, [sym, region]);
  useEffect(() => { setOpened((o) => (o[view] ? o : { ...o, [view]: true })); }, [view, sym, region]);
  useEffect(() => { if (part && PART_VIEW[part]) return seekTo(part); }, [part, !!c]); // eslint-disable-line react-hooks/exhaustive-deps
  // F6: the analysis is drawn in pieces (components/theme/usePieces); the figures under it come once its last section is in, so nothing the reader
  // sees is pushed down. A link to one of them, or an analysis that is still being made or isn't there, has them drawn at once; drawn, they stay
  const [whole, setWhole] = useState(false);
  const [below, setBelow] = useState(false);
  useEffect(() => { setBelow(false); setWhole(false); }, [sym, region]);
  useEffect(() => { if (opened.analysis && ((web !== "page" && web !== "wait") || whole || PART_VIEW[part] === "analysis")) setBelow(true); }, [opened.analysis, web, whole, part, sym, region]);
  const setView = (v: string) => setParams((p) => { const q = new URLSearchParams(p); if (v === "overview") q.delete("view"); else q.set("view", v); return q; }, { replace: true, preventScrollReset: true });
  /** To a view from the foot of the overview: its tabs come back into sight with it. */
  const goView = (v: string) => { setView(v); window.requestAnimationFrame(() => document.querySelector(".inv-actions")?.scrollIntoView({ block: "start" })); };
  useEffect(() => { if (moved) nav(`/research/${region}/${encodeURIComponent(sym)}${window.location.search}`, { replace: true }); }, [moved, region, sym, nav]);
  const share = useShareCompany(region, sym);
  // the name and the symbol (R8O-009), as the first frame gives them: "Reliance Industries (RELIANCE) · StratLab", one pattern
  // with every other tab and no price (owner, 18 Nov); the name is kept for the next first frame (lib/title titleFor)
  useDocTitle(c ? companyName(c.name, c.symbol) : null);
  useEffect(() => { if (c) rememberName(region, c.symbol, c.name); }, [c, region]);
  // the price and the day's change again each minute while the market trades; the rest of the page stays as read
  useLiveRefresh(!!c?.market_open && (c.quote?.at == null || liveQuote(c.quote.at)), () => {
    const s0 = c?.symbol;
    if (!s0) return;
    researchApi.quotes(region, [s0]).then((q) => {
      const x = q[s0];
      // the market value, the P/E and the year's range move with the price (RC7-007), not only the price beside them
      if (x?.price != null) setC((cur) => (cur && cur.symbol === s0 ? { ...atPrice(cur, cur.quote?.price, x.price), quote: { ...cur.quote, ...x }, as_of: x.at ?? cur.as_of } : cur));
    }).catch(() => undefined);
  });
  useEffect(() => {
    let live = true;
    setC(null); setError(null); setResults(null);
    // LIVE17B-003: the chart's candles are asked for beside the page's own first call, not after it and the chart's code
    prefetchCompanyChart(region, sym);
    // the price, header and tables first (lean); the news, the encyclopedia entry and the peers come from slower sources and
    // fill in behind them, so a slow one holds up only its own card (R10O-009: company pages settled in 9 to 30 s)
    researchApi.company(region, sym, true).then((x) => {
      if (!live) return;
      // a BSE code of a company NSE lists too opens its one page, at the NSE symbol's address (DD-003: 500325 is RELIANCE)
      if (bseTwinMoved(sym, x)) { nav(`/research/${region}/${encodeURIComponent(x.symbol)}${window.location.search}`, { replace: true }); return; }
      setC(x);
      addRecent(meId.current, { region, symbol: x.symbol || sym, name: x.name });
      // the results calendar under the page's own symbol (ZOMATO's page is ETERNAL's), not the one in the address
      api<{ next: ResultRow | null; last: ResultRow | null }>(`/research/results/${region}/${encodeURIComponent(x.symbol || sym)}`)
        .then((r) => live && setResults(r)).catch(() => undefined);      // the calendar is a nice-to-have here
      if (x.lazy?.length) researchApi.companyMore(region, sym).then((m) => live && setC((cur) => (cur && cur.symbol === x.symbol ? withMore(cur, m) : cur)))
        .catch(() => live && setC((cur) => (cur ? { ...cur, lazy: undefined, news_failed: true } : cur)));       // no news this time: the card says so
    }).catch((e) => live && setError({ message: (e as Error).message, missing: (e as ApiError).status === 404 }));
    // what the page shows under the company's name loads alongside it, not after it
    preloadPriceChart();
    if (region === "IN") { void loadSurveillance(); void loadEtfGaps(); void loadFoChanges(); }
    return () => { live = false; };
  }, [region, sym, fail, tries]);
  const lim = me?.plan === "free" ? me.usage?.deepdive_limit : null;
  const freeLeft = lim != null ? Math.max(0, lim - (me?.usage.deepdive_used ?? 0)) : null;
  const nextDay = results?.next?.date ?? c?.next_earnings?.date ?? null;
  const latestQuarter = c?.quarters?.cols.length ? c.quarters.cols[c.quarters.cols.length - 1] : null;
  // a results day whose quarter is already in the table has brought its results: not "Results on" any more (R6O-016)
  const filedNow = !!results?.next?.out || resultsFiled(nextDay, latestQuarter, dayIn(new Date(), marketTz(region)) ?? "");
  const nextResults = filedNow ? null : nextDay;
  const eyebrow = eyebrowOf("/research");

  if (error?.missing) return <NoSuchCompany region={region} sym={sym} eyebrow={eyebrow} />;
  if (error) return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrow} title={`Couldn't open ${sym}`} />
      <Card>
        <ErrorState title={`${sym} couldn't be opened`} action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error.message}</ErrorState>
        <OpenCompany region={region} label="Look up another company" />
      </Card>
    </div>
  );
  // the wait holds the page's final shape: the name this device last saw (or the symbol), the line where "TCS on NSE" goes, the row of buttons, the date
  // chips' places and the first card, each at its own height; nothing drops when they arrive (LIVE9B-001: CLS 0.3 desktop, 0.65 phone)
  if (!c) return (
    <div className="k-page co-wait" data-name-known={knownName(region, sym) ? "1" : "0"}>
      <div className="viz-title co-title">
        <PageHeader eyebrow={eyebrow} title={knownName(region, sym) ?? sym} lede={<><span className="k-meta-wait">{sym}</span><span className="co-what co-what-wait" aria-hidden="true" /></>} />
        <div className="inv-actions-wait" aria-hidden="true" />
        <div className="viz-title-foot" aria-hidden="true"><span className="k-meta-wait"><Badge>Prices as of 16 Nov 2026, 15:30 IST</Badge></span>
          <span className="k-meta-wait"><Badge>Latest results: quarter to Sep 2026</Badge></span></div>
      </div>
      <CompanyCard c={null} region={region} symbol={sym} onRetry={() => setTries((n) => n + 1)} />
    </div>
  );

  const ccy = c.currency || (region === "IN" ? "INR" : "USD");
  const wiki = c.about.wiki;
  const shownFacts = c.facts.filter((f) => !/market cap/i.test(f.label) && !(/^listed$/i.test(f.label) && f.value.includes(c.symbol)));
  const deepTo = `/research/${region}/${encodeURIComponent(c.symbol)}?view=analysis`;
  const lead = focus === "invest" || !c.testable ? "deep" : "test";
  const deep = (cls: string) => <Link className={`btn ${cls} sm`} to={deepTo} title="Ten years in charts, its industry's measures, peers, valuation, checks and what management promised">Full analysis</Link>;
  const wrap = (title: string, id: string, info: string) => (body: React.ReactNode, right?: React.ReactNode) => (
    <Card id={id}><CardHead title={title} info={info} actions={right} />{body}</Card>
  );
  const trend = c.trend ? (() => {   // Indian figures are in crore; large, exact-enough charts read in lakh crore (see scaleFor)
    const t = c.trend, inr = /cr/i.test(t.unit);
    // one unit for the two charts side by side (sales and profit), so their labels never read in different units
    const s = inr ? scaleFor([...t.revenue, ...t.profit].map((p) => p.v), false) : null;
    const pick = (ps: typeof t.revenue) =>
      (s && s.k > 1 ? { points: ps.map((p) => ({ ...p, v: p.v / s.k })), unit: s.unit } : { points: ps, unit: t.unit });
    return { t, rev: pick(t.revenue), prof: pick(t.profit) };
  })() : null;
  return (
    <div className="k-page">
      {/* Release 241 (the owner's pick, 26 Dec): the name and what it does with the page's buttons beside them, its dates and badges in one line, then one card:
          the price and its returns, its year, six figures and its files */}
      <div className="viz-title co-title">
        <PageHeader eyebrow={eyebrow} title={c.name} lede={<>{`${c.symbol} on ${c.exchange || REGION_NAME[region]}${c.industry ? `, ${c.industry}` : ""}.`}{c.what && <span className="co-what" data-testid="co-what"> {c.what}{c.what.endsWith("…") ? "" : "."}</span>}</>} />
        {/* the page's two main paths first (the one this person came for solid), then questions, the watchlist, an alert, comparing, following by email; the rest under More */}
        <div className="k-row inv-actions">
          {!c.delisted && (lead === "deep" ? deep("") : <button className="btn sm" onClick={() => test(c)}>Test a strategy on {c.symbol}</button>)}
          {!c.delisted && (lead === "deep" ? (c.testable && <button className="btn quiet sm" onClick={() => test(c)}>Test a strategy</button>) : deep("quiet"))}
          {/* rel219: questions about its full analysis, once that is open to this reader (shown only while the owner has it on); its place is held (AskDeck) */}
          {!c.delisted && <AskDeck kind="company" region={region === "US" ? "US" : "IN"} subject={c.symbol} name={c.name} ready={web === "page" ? true : web === "wait" || web === "preparing" ? null : false} onJump={() => setView("analysis")} />}
          {!c.delisted && <StarButton region={region} symbol={c.symbol} name={c.name} />}
          {!c.delisted && <AlertButton region={region} symbol={c.symbol} showOn />}
          {/* feat207cmp: Compare opens the comparison with this company chosen (the two-company page with its AI read is one link from it) */}
          {!c.delisted && <Link className="btn quiet sm" to={comparePage(region, [c.symbol])}>Compare</Link>}
          {/* follow211: what it files, by email, after a sheet that says what is sent and how often */}
          {!c.delisted && <FollowButton region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} />}
          <MoreMenu items={[
              { label: share.busy ? "Making the card…" : "Share", run: () => { void share.run(); } },
              ...(region === "IN" ? [{ label: "Test a SIP", run: () => nav(`/money/sip-test?symbol=${encodeURIComponent(c.symbol)}`) }] : []),
              ...c.links.map((l) => ({ label: `${linkLabel(l)} ↗`, run: () => openOut(l.url) })),
              ...(c.website ? [{ label: "Company website ↗", run: () => openOut(c.website!) }] : []),
            ]} />
        </div>
        <div className="viz-title-foot">
          {c.as_of && <Badge>{c.phase === "settling" ? "Provisional prices as of" : "Prices as of"} {asOf(c.as_of, { tz: marketTz(region) })}</Badge>}
          {c.quarters?.cols.length ? <Badge>Latest results: quarter to {c.quarters.cols[c.quarters.cols.length - 1]}{resultsAge(c.quarters.cols[c.quarters.cols.length - 1])}</Badge> : c.numbers_at ? <Badge>Reported numbers as of {asOf(c.numbers_at, { tz: marketTz(region) })}</Badge> : null}
          <SurvBadges region={region} symbol={c.symbol} />
              {region === "IN" && <EtfGapBadge symbol={c.symbol} price={c.quote?.price} day={c.quote?.at ? dayIn(c.quote.at) : null} />}
              <FoBadges region={region} symbol={c.symbol} />
              <IndexBadges region={region} symbol={c.symbol} />
          {/* Release 225: the button took a Free account's only full analysis of the month without a word */}
          {!c.delisted && freeLeft != null && <p className="k-note inv-free-note" data-testid="free-analysis-note">{freeLeft > 0
            ? `A full analysis of a new company uses one of your ${me!.usage.deepdive_limit} this month (${freeLeft} left).` : "Your plan's full analyses for this month are used. Ones you already opened stay open."}</p>}
        </div>
        {/* a company that no longer trades says so first, and offers nothing that needs a live share (DD-012) */}
        {c.delisted && <p className="k-small viz-title-foot" role="status" data-testid="delisted">{delistedLine(c.name, c.delisted, (d) => fmtDate(d))}
              {c.delisted.into_symbol && <> <Link className="link" to={`/research/${region}/${encodeURIComponent(c.delisted.into_symbol)}`}>{c.delisted.into ?? c.delisted.into_symbol} →</Link></>}</p>}
      </div>
      <CompanyCard c={c} region={region} symbol={c.symbol}
        dates={<>
          {/* the next results day is a fact about the company: a line with a link, not another button. A US day comes from a calendar that carries projected
              days too, so it says "expected"; an Indian one is the board meeting the company told the exchange of (LIVE8B-023) */}
          {nextResults && <Link className="link k-small" to={`/research/results?region=${region}`}>{region === "US" ? "Results expected" : "Results on"} {resultDay(nextResults)}</Link>}
            {filedNow && (results?.next?.out?.url
              ? <a className="link k-small" href={safeHref(results.next.out.url)} target="_blank" rel="noopener noreferrer">Results filed {resultDay(results.next.out.at)} ↗</a>
              : <Link className="link k-small" to={`/research/results?region=${region}`}>Results filed {resultDay(nextDay!)}{latestQuarter ? ` · quarter to ${latestQuarter}` : ""}</Link>)}
            {!nextResults && !filedNow && results?.last?.out && (results.last.out.url
              ? <a className="link k-small" href={safeHref(results.last.out.url)} target="_blank" rel="noopener noreferrer">Results filed {resultDay(results.last.out.at)} ↗</a>
              : <Link className="link k-small" to={`/research/results?region=${region}`}>Results filed {resultDay(results.last.out.at)}</Link>)}
        </>}
        notes={(c.market_cap == null && c.cap_note) || c.figures_kept ? <div className="viz-hero-note">
          {c.market_cap == null && c.cap_note && <p className="k-small k-muted" data-cap-check>{c.cap_note}</p>}
          {c.figures_kept && <p className="k-small k-muted" data-figures-kept>{typeof c.figures_kept === "string" ? `Figures as of ${fmtDate(c.figures_kept.slice(0, 10))}` : "Last stored figures"}; the latest couldn't be read just now.</p>}
        </div> : undefined}
        files={!c.delisted && <CompanyDownloads region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} />} />
      <SourcesNote sources={c.sources} />
      {/* R211 (the owner, 24 Dec: the deck's part loaded late and pushed every block under it down): each view in its own place. The full
          analysis is asked for as the page opens and waits behind its tab, so it is ready when opened and never moves the overview.
          rel219 (the owner, 24 Dec: "keep overview like an overview only", "make them go to full analysis for deep view"): the deep dive is the
          full analysis's own part, and what the company files has a view of its own. A delisted company's page is short: one page, no views */}
      {!c.delisted && <Seg label="Show" value={view} onChange={setView} options={[{ value: "overview", label: "Overview" }, { value: "analysis", label: "Full analysis", short: "Analysis" },
        { value: "filings", label: "Filings and deals", short: "Filings" }, { value: "dcf", label: "Value it yourself (DCF)", short: "DCF" }]} />}
      {!c.delisted && (
        <div className="k-view" hidden={view !== "analysis"} data-testid="view-analysis">
          <div className="co-full" data-below={web === "locked" || web === "none" ? "" : undefined}>
            <div className="co-full-deck"><CompanyWebPage region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} onState={setWeb}
              show={!!opened.analysis} onWhole={setWhole} /></div>
            {below && <Suspense fallback={<Card><Skeleton label="Reading the reported numbers" lines={4} /></Card>}>
              <DeepPart region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} figures={web === "locked" || web === "none" || web === "ask"} /></Suspense>}
            {below && <CompanyTables region={region} symbol={c.symbol} />}
          </div>
        </div>
      )}
      {!c.delisted && view === "dcf" && <DcfCard region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} />}
      {(c.delisted || opened.filings) && (
        <div className="k-view" hidden={!c.delisted && view !== "filings"} data-testid="view-filings">
          {!c.delisted && <PageNav items={[...(region === "US" ? [{ id: "us-owners", label: "Holders above 5%" }, { id: "filings", label: "Filings" }]      // in the page's own order
            : [{ id: "filings", label: "Filings" }, { id: "business-updates", label: "Business updates" }, { id: "named-holders", label: "Named holders" }, { id: "fund-moves", label: "Mutual funds" }, { id: "deals", label: "Deals" }]),
            { id: "corporate-actions", label: "Corporate actions" }]} />}
          {region === "US" && !c.delisted && <UsFilingsCards symbol={c.symbol} />}

          {region === "IN" && <Card id="filings"><CardHead title="Filings and red flags" actions={<DocSearchLink region="IN" symbol={c.symbol} />}
            info="What the company told the exchange: fund raises (QIP, preferential, rights), pledges, resignations, defaults, regulator action, rating changes, results and calls." /><FilingsPanel symbol={c.symbol} /></Card>}

          {region === "IN" && <BizUpdatesPanel symbol={c.symbol} wrap={wrap("Business updates", "business-updates",
            "Monthly or quarterly numbers the company files between results (sales volumes, deposits and advances, and the like), copied from its own filing with the line and page each comes from.")} />}

          {region === "IN" && <NamedHoldersPanel symbol={c.symbol} wrap={wrap("Named holders", "named-holders",
            "From the latest quarterly shareholding pattern: the promoter group's members and every public holder above 1%, with the change since the quarter before.")} />}

          {/* feat207mf: the mutual funds read that hold it, and which added shares or cut them last month */}
          {region === "IN" && !c.delisted && <FundMovesPanel symbol={c.symbol} wrap={wrap("Mutual funds that added or cut it", "fund-moves",
            "From the fund houses' monthly portfolios StratLab reads: each fund's stake at the last month-end, and the change in shares since the month before.")} />}

          {region === "IN" && <Card id="deals"><CardHead title="Deals and insider trades"
            info="Who bought or sold, from exchange disclosures: promoters', directors' and key staff's own trades and pledges, holders crossing 5% and moving 2% at a time (substantial acquisitions), and bulk and block deals with the named client." /><DealsPanel symbol={c.symbol} /></Card>}

          {c.insider && c.insider.rows.length > 0 && (
            <Card>
              <CardHead title="Insider trades" info="Shares bought or sold by the company's own directors and officers, from filings." />
              {/* the net is the sum of exactly the rows below, grouped as the company's market writes numbers */}
              {/* Release 225: only market purchases and sales count in it */}
              <p className="k-small k-muted">{c.insider.trades === 0 ? "None of the changes below was a purchase or sale in the market."
                : <>Net <Signed value={c.insider.net} fmt={(v) => signed(Math.round(v), 0, region)} /> shares {c.insider.trades == null ? `over the ${c.insider.rows.length} filing${c.insider.rows.length === 1 ? "" : "s"} below`
                  : `from the ${c.insider.trades} market purchase${c.insider.trades === 1 ? "" : "s"} or sale${c.insider.trades === 1 ? "" : "s"} among the ${c.insider.rows.length} changes below`}</>}</p>
              <DataTable label="Insider trades" rows={c.insider.rows} rowKey={(t) => `${t.name}-${t.date}-${t.change}`}
                columns={[{ key: "n", header: "Name", rowHeader: true, wrap: true, cell: (t) => filerName(t.name) },
                  ...(c.insider.rows.some((t) => t.what) ? [{ key: "w", header: "What", wrap: true, cell: (t: InsiderRow) => t.what ?? "–" }] : []),
                  { key: "c", header: "Shares", numeric: true, cell: (t) => <Signed value={t.change} fmt={(v) => signed(v, 0, region)} /> },
                  ...(c.insider.rows.some((t) => t.price) ? [{ key: "p", header: "Price", numeric: true, cell: (t: InsiderRow) => (t.price ? price(t.price, ccy) : "–") }] : []),
                  { key: "d", header: "Date", numeric: true, cell: (t) => (t.date ? fmtDate(t.date) : "–") }]} />
            </Card>
          )}

          <Card id="corporate-actions"><CardHead title="Corporate actions"
            info="Dividends, bonus issues, splits, buybacks and rights issues, with ex-dates and record dates, as the company announced them." /><CompanyActions region={region} symbol={c.symbol} /></Card>

          {!c.delisted && <CompanyLinksCard region={region} symbol={c.symbol} />}
        </div>
      )}
      <div className="k-view" hidden={!c.delisted && view !== "overview"} data-testid="view-overview">
      <PageNav items={[...(c.delisted ? [] : [{ id: "co-chart", label: "Price chart" }]), { id: "co-numbers", label: "Key numbers" },
        ...(c.trend ? [{ id: "co-trend", label: "Sales and profit" }] : []), ...(wiki || c.about.profile ? [{ id: "co-about", label: "What they do" }] : []),
        ...(c.shareholding && c.shareholding.rows.length > 0 ? [{ id: "co-owners", label: "Who owns it" }] : []),
        ...(c.quarters && c.quarters.cols.length > 0 ? [{ id: "co-quarters", label: "Last quarters" }] : []),
        ...(c.delisted ? [{ id: "co-statements", label: "Statements" }] : []), { id: "co-news", label: "News" }]} />
      {!c.delisted && <Card id="co-chart"><PriceChart region={region} symbol={c.symbol} currency={ccy} price={c.quote?.price} asOf={c.as_of} /></Card>}
      {region === "IN" && <EtfGapDetailView symbol={c.symbol} price={c.quote?.price} day={c.quote?.at ? dayIn(c.quote.at) : null} quiet />}
      {c.metrics.length > 0 && (
        <Card id="co-numbers">
          <CardHead title="Key numbers" info={HELP.researchMetrics} actions={<Link className="btn quiet sm" to={deepTo}>10 years in the full analysis →</Link>} />
          <ReportScope section="Key numbers" source={`The company's reported figures and the latest price${c.numbers_at ? `, worked out ${fmtDate(c.numbers_at)}` : ""}`}>
          <MetricsGrid groups={c.metrics} currency={ccy} industry={c.industry ?? (c.bank ? "bank" : null)} />
          </ReportScope>   {/* India's pages have no industry name: a lender is still a bank's spans (LIVE4-013) */}
        </Card>
      )}

      {trend && (
        <ReportScope section="Sales and profit, by year" source="The company's reported annual results">
        <ChartFrame id="co-trend" title="Sales and profit, by year"
          table={{ label: "Sales and profit by year", rows: trend.rev.points.map((p) => ({ y: p.y, sales: p.v, profit: trend.prof.points.find((q) => q.y === p.y)?.v ?? null })), rowKey: (x) => x.y,
            columns: [{ key: "y", header: "Year", rowHeader: true, cell: (x) => x.y },
              { key: "s", header: `${trend.t.revenue_label} (${trend.rev.unit})`, numeric: true, cell: (x) => trendValue(x.sales, trend.rev.unit) },
              { key: "p", header: `${trend.t.profit_label} (${trend.prof.unit})`, numeric: true, cell: (x) => (x.profit == null ? "–" : trendValue(x.profit, trend.prof.unit)) }] }}>
          <div className="k-cols">
            <TrendBars points={trend.rev.points} label={trend.t.revenue_label} unit={trend.rev.unit} />
            <TrendBars points={trend.prof.points} label={trend.t.profit_label} unit={trend.prof.unit}
              baseSales={trend.rev.points.find((p) => p.y === trend.prof.points[0]?.y)?.v ?? null} />
          </div>
          {/* bars written "10.56L" are lakh crore under a title that says crore: said once under both charts (LIVE1A-063) */}
          {[trend.rev, trend.prof].some((x) => /cr/i.test(x.unit) && !/lakh/i.test(x.unit) && x.points.some((p) => trendValue(p.v, x.unit).length > 7)) && <p className="k-note" data-testid="trend-lakh">A figure written with L is in lakh crore (1 lakh crore is 1,00,000 crore).</p>}
        </ChartFrame>
        </ReportScope>
      )}

      {/* the description comes after the figures: it sat between the chart and the key numbers (LIVE1A-062; owner pattern 14: the visual, the figures, then the words) */}
      {/* (the facts under "What they do": not the market cap, which has its own place, nor where it is listed, which the heading says) */}
      <div className={c.margins && c.margins.gross != null && (wiki || c.about.profile) ? "k-cols" : "k-stack"}>
        {(wiki || c.about.profile) && (
          <Card id="co-about">
            <CardHead title="What they do" info="From an encyclopedia entry and the company's own profile: facts, not AI." />
            {/* the one-line description ("Indian multinational conglomerate") and then the entry's first sentence, which says it again; and "Listed: NSE ·
                RELIANCE" under a page headed "NSE · RELIANCE" (VR4-013): each is said once */}
            {wiki?.description && !(wiki.extract && wiki.extract.toLowerCase().includes(wiki.description.toLowerCase())) && <p className="k-sub">{wiki.description}</p>}
            <p className="k-small">{wiki?.extract || c.about.profile}</p>
            {wiki && c.about.profile && <p className="k-small k-muted">{c.about.profile}</p>}
            {shownFacts.length > 0 && <DataTable label="Facts about the company" rows={shownFacts} rowKey={(f) => f.label} stack={false}
              columns={[{ key: "f", header: "Fact", rowHeader: true, cell: (f) => f.label }, { key: "v", header: "Value", cell: (f) => f.value }]} />}
            {wiki && <a className="link k-small" href={safeHref(wiki.url)} target="_blank" rel="noopener noreferrer">Read the full entry ↗</a>}
          </Card>
        )}
        {c.margins && c.margins.gross != null && <Card><CardHead title="Where a sale goes" info={HELP.researchMargins} /><MarginCascade {...c.margins} /></Card>}
      </div>

      {/* the results against the estimates are a compact table of their own across the page (owner, 5 Nov: a bar chart beside the insider trades
          left a hole under it); who owns it and the insider trades side by side under it, or one across the page when there is one */}
      {c.earnings.length > 1 && <Card><CardHead title="Results versus expectations" info={HELP.researchEarnings} /><EarningsBars rows={c.earnings} basis={c.earnings_basis} filed={c.earnings_filed} /></Card>}
      {c.shareholding && c.shareholding.rows.length > 0 && <Card id="co-owners"><CardHead title="Who owns it" info={HELP.researchHolding} /><Shareholding s={c.shareholding} /></Card>}

      {c.quarters && c.quarters.cols.length > 0 && <Card id="co-quarters"><CardHead title="Last quarters" /><QuarterTable q={c.quarters} bank={!!c.bank} /></Card>}

      {c.delisted && <CompanyTables region={region} symbol={c.symbol} delisted />}

      <AIRead region={region} symbol={c.symbol} onTest={(i) => test(c, i)} />

      {/* CK-2 (R1): one card under the other: the news list is shorter than the peers' tiles, so side by side it left 120px of blank beside it */}
      <div className="k-stack">
        {c.peers.length > 0 && <Card><CardHead title="Similar companies" info="Companies in the same industry. Tap one to open it." /><QuoteTable region={region} symbols={c.peers} label="Similar companies" /></Card>}
        <Card id="co-news"><CardHead title="Latest news" />{c.lazy?.length ? <Skeleton label="Loading the latest news" lines={2} />
          : c.news_failed && !c.news.length ? <p className="k-small k-muted" data-testid="news-failed">The news couldn't be loaded just now. It is read again when you open the page.</p>
          : <NewsList items={c.news} />}</Card>
      </div>
      {!c.delisted && (
        <Card testId="co-deeper">
          <CardHead title={`More on ${c.name}`} />
          <div className="k-row">
            <button type="button" className="btn sm" onClick={() => goView("analysis")}>Full analysis →</button>
            <button type="button" className="btn quiet sm" onClick={() => goView("filings")}>Filings and deals →</button>
            <button type="button" className="btn quiet sm" onClick={() => goView("dcf")}>Value it yourself →</button>
          </div>
          <p className="k-small k-muted">Ten years in charts, its industry's measures, peers, valuation, rule checks and what management promised; then what it files and who buys and sells.</p>
        </Card>
      )}
      <p className="k-note">AI text is written from the numbers above and may contain mistakes. Facts, not advice.</p>
      </div>
    </div>
  );
}

/* ================= Themes ================= */
/** The theme deep dive lives in its own file (THEME-1). */
export { ThemesPage } from "./ThemesPage";

/* ================= Market pulse ================= */
export function PulsePage() {
  const [region, setRegion] = useRegion();
  const levels = usePulse(region);
  const data = levels.data;
  const { mood, error: moodErr, retry: moodRetry, updating: moodUpdating } = usePulseMood(region);
  const [ai, setAi] = useState<PulseAI | null>(null);
  const [aiErr, setAiErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);   // a late answer for the market you left is ignored, and doesn't clear the newer read's busy
  const again = useRef(0); // fix12: how many times the session's earlier read has been asked again for the newer one
  const rf = useStoredRefresh();
  const refreshAI = () => {
    const mine = seq.current;
    rf.run(async () => { const out = await researchApi.pulseAI(region, "", true); if (mine === seq.current) setAi(out); return out; });
  };
  const loadAI = async (refresh = false, tries = 0) => {
    const mine = ++seq.current;
    setBusy(true); setAiErr(null);
    try { const out = await researchApi.pulseAI(region, "", refresh); if (mine === seq.current) setAi(out); }
    catch (e) {
      // LIVE9A-008: another visit is writing this read: asked again in a moment, a few times, never a request held open for minutes
      if (mine === seq.current && pulseBeingWritten((e as Error).message) && tries < PULSE_AI_TRIES) {
        setTimeout(() => { if (mine === seq.current) void loadAI(false, tries + 1); }, PULSE_AI_RETRY_MS);
        return;
      }
      if (mine === seq.current) setAiErr((e as Error).message);
    }
    finally { if (mine === seq.current) setBusy(false); }
  };
  useEffect(() => {
    setAi(null);
    again.current = 0;
    loadAI();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [region]);
  // fix12 (LIVE10A-010): the session's earlier read is shown while a newer one is written: asked again in a moment for the newer one
  useEffect(() => {
    if (!pulseAskAgain(again.current, ai)) return;
    const t = window.setTimeout(() => { again.current += 1; void loadAI(); }, PULSE_AI_RETRY_MS);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ai]);
  const { view: v, set, reset } = useViewState(`mood.${region}`, MOOD_VIEW, MOOD_ALLOWED);
  const { rows: secRows, why } = useSectorsOver(region, mood?.sectors, v.sec);
  // the picture and the sectors' table keep the same rows
  const kept = useMemo(() => secRows?.filter((r) => sectorKept(r, v)) ?? null, [secRows, v]);
  const moves = useMemo(() => holdsOf((secRows ?? []).map((r) => sectorMove(r, v.sec)), 0.1), [secRows, v.sec]);
  const oldAt = moodOldTime(mood, region), closed = pulseClosedDay(data?.indices), closedDay = moodDay(mood, closed), today = dayIn(new Date(), marketTz(region));
  const moodSays = mood ? moodLead(mood, oldAt ? `At ${oldAt}` : mood.session ? `${mood.is_open ? "So far on" : "On"} ${fmtDate(mood.session, { year: false })}` : "At the last close") : null;
  const aiNothing = !!ai && !ai.tone && !ai.hot.length && !ai.flows.length && !ai.themes.length;
  const ix = MOOD_INDEX[region].some((i) => i.symbol === v.ix) ? v.ix : "", ixes = MOOD_INDEX[region].map((i, n) => ({ value: n ? i.symbol : "", label: i.name }));
  const drop = (k: keyof typeof MOOD_VIEW) => () => set({ [k]: MOOD_VIEW[k] });
  const chips = filterChips([{ label: "Index", value: ix, options: ixes, onRemove: drop("ix") }, { label: "Its days", value: v.over, fallback: "12", options: MOOD_OVER, onRemove: drop("over") },
    { label: "Sectors over", value: v.sec, fallback: "d", options: MOOD_SEC, onRemove: drop("sec") }, { label: "Sectors", value: v.way, fallback: "all", options: MOOD_WAYS, unit: "%", onRemove: drop("way") },
    { label: "Around the world", value: v.wo, fallback: "all", options: MOOD_WORLD, onRemove: drop("wo") }]);
  const aiCard = (
    <Card>
      <CardHead title="What the headlines say" info={HELP.researchPulse}
        actions={ai && !aiErr ? <StoredStamp at={ai.generated_at} tz={marketTz(region)} busy={busy || rf.busy} onRefresh={refreshAI} counted={false} /> : undefined} />
      {ai && !aiErr && <StoredNote busy={rf.busy} state={rf.state} at={ai.generated_at} tz={marketTz(region)} counted={false} />}
      {aiErr ? (
        <div className="k-row ai-read-off" role="status">
          <span className="k-small k-muted">No AI read of the headlines right now{aiReason(aiErr)} The tables below don't depend on it.</span>
          {!aiLimited(aiErr) && <button type="button" className="btn quiet sm" disabled={busy} onClick={() => loadAI(true)}>{busy ? "Asking…" : "Ask again"}</button>}
        </div>
      ) : !ai ? <Skeleton label="Reading the headlines" lines={2} />
        : aiNothing ? <p className="k-small k-muted" data-testid="pulse-ai-none">Nothing in today's headlines held up against the market's figures, so there is no AI summary.</p>
        : (
          <>
            {ai.tone ? <p className="inv-summary" data-testid="pulse-tone">{ai.tone}</p>
              // LIVE7A-016: a read with no reason for the day's move left the card with a head and no body: it says so, and where the rest is
              : <p className="k-small" data-testid="pulse-tone-none">{ai.story_line || "No headline gives a reason for the day's move."} The companies, topics and themes the headlines name are in the tables below.</p>}
            {ai.updating && <p className="k-note" data-testid="pulse-ai-updating">{PULSE_UPDATING_NOTE}</p>}
            {/* the FII/DII source line goes under the FII table (LIVE4-006); without that table it stays here */}
            {ai.flows_source && !mood?.flows && <p className="k-note" data-testid="pulse-flows-source">{ai.flows_source}</p>}
          </>
        )}
    </Card>
  );
  const ownSec = ownDates(v.sec) ? customLabel(v.sec) : null, hot = ai ? companyRows(ai.hot) : [];
  return (
    <div className="k-page">
      <CalmHead eyebrow={eyebrowOf("/research/pulse")} title={PULSE_TITLE}
        info={pulseLede((() => { const d = pulseClosedDay(data?.indices); return d ? fmtDate(d, { year: false }) : null; })(), !!data?.indices.some((i) => i.settling), (() => { const t = pulseDelayedAt(data?.indices); return t ? fmtTime(t, { tz: marketTz(region), zone: true }) : null; })())} infoLabel="What this page shows"
        asOf={data?.indices.map((i) => i.at).filter(Boolean).sort().pop() ?? undefined} asOfPending={!data} asOfLabel="Prices as of" asOfTz={marketTz(region)}>
        <RegionSwitch region={region} setRegion={setRegion} />
      </CalmHead>
      {/* Release 241: the day in a picture and its filters; everything the page always had is a part under it (the owner's calm rule) */}
      <Lead testId="mood-lead" ready={!!mood || !!moodErr}>{moodSays}</Lead>
      <FilterBar label="What to show" onReset={() => reset(["over", "ix", "sec", "way", "wo"])} chips={chips}>
        <Pick label="Index" value={ix} fallback="" options={ixes} onChange={(to) => set({ ix: to })} testId="mood-ix" />
        <Pick label="Its days" value={v.over} fallback="12" options={MOOD_OVER} custom={overCustom()} onChange={(over) => set({ over })} testId="mood-over" />
        <Pick label="Sectors over" value={v.sec} fallback="d" options={MOOD_SEC} custom={periodCustom(mood?.sectors?.held)} onChange={(sec) => set({ sec })} testId="mood-sec" />
        <Pick label="Sectors" value={v.way} fallback="all" options={MOOD_WAYS} custom={{ kind: "range", unit: "%", ...moves }} onChange={(way) => set({ way })} testId="mood-way" />
        <Pick label="Around the world" value={v.wo} fallback="all" options={MOOD_WORLD} onChange={(wo) => set({ wo })} testId="mood-wo" />
      </FilterBar>
      {why && <p className="k-note" role="status">{why}</p>}
      <MoodPicture mood={mood} sectors={secRows} indices={data?.indices ?? (levels.error || levels.slow ? [] : null)} region={region} view={v} set={set} off={!!moodErr && !mood} />
      {/* the mood and every table under it come from one read of the figures (mood.py): a line and its table cannot disagree (MOOD-1) */}
      {!mood && moodErr && <Card><ErrorState title="The market's figures couldn't be read" action={{ label: "Try again", onClick: moodRetry }}>{moodErr}</ErrorState></Card>}
      <Behind page="mood" rows={[
        // R15 #17 (owner, 7 Nov): what the headlines say sits with the mood, at the top, not under every table
        !(moodErr && !mood) && { id: "mood", open: "wide", name: mood && moodBehindNote(mood, closed, String) ? `The mood · ${fmtDate(mood.session, { year: false })} session` : "The mood in words", what: "the day in one line, then a line for each thing that moved it", body: () => <BehindPart label="The mood in words">{mood ? <MoodCard m={mood} region={region} updating={moodUpdating} behindNote={moodBehindNote(mood, closed, (d) => fmtDate(d, { year: false }))} /> : <MoodSkeleton />}</BehindPart> },
        { id: "levels", tab: "Index levels", name: `${REGION_NAME[region]} index levels`, count: data?.indices.length, what: "each index's level, change and place against its 52-week high", body: () => <BehindPart label="Index levels"><PulseLevels p={levels} /></BehindPart> },
        // each block is labelled with the session its figures are of, never the new day's date before Mood's read of it (LIVE7A-001)
        !!mood?.breadth && { id: "breadth", tab: "Breadth", name: "How many stocks took part", count: mood.breadth.rows.length, what: `rises, falls, 52-week highs and lows and averages of ${mood.breadth.group}`, body: () => <BehindPart label="How many stocks took part"><BreadthTable b={mood.breadth!} open={mood.is_open !== false} behind={!!moodBehindNote(mood, closed, String)} /></BehindPart> },
        !!mood?.sectors && { id: "sectors", open: "main", name: "Sectors", count: kept?.length ?? 0, what: "each sector index over the day, a week and a month, and what moved it", csv: { name: "sector indices", label: "Sector indices", columns: moodSectorCols(ownSec, closedDay, oldAt), rows: kept ?? [] }, body: () => <BehindPart label="Sectors"><SectorsTable s={mood.sectors!} rows={kept ?? undefined} own={ownSec} closedDay={closedDay} oldAt={oldAt} /></BehindPart> },
        ...(mood?.movers ?? []).map((m, i) => ({ id: i ? `movers-${i + 1}` : "movers", ...(i ? {} : { open: "side" as const }), name: `What moved the ${m.index}`, count: moverRows(m).length, what: "the companies that added and took the most points", body: () => <BehindPart label={`What moved the ${m.index}`}><MoversTable m={m} closedDay={closedDay} oldAt={oldAt} /></BehindPart> })),
        !!mood?.flows && { id: "flows", tab: "FII and DII", name: "FII and DII, cash market", count: mood.flows.rows.length, what: "what each bought and sold, net, on the last days", body: () => <BehindPart label="FII and DII, cash market"><FlowsTable f={mood.flows!} source={ai?.flows_source} /></BehindPart> },
        !!mood?.risk && { id: "risk", tab: "Volatility and rates", name: "Volatility, currencies and rates", count: mood.risk.rows.length, what: "each one's level and its move", body: () => <BehindPart label="Volatility, currencies and rates"><RiskTable r={mood.risk!} /></BehindPart> },
        !!mood?.global && { id: "world", tab: "World markets", name: region === "IN" ? "Other markets" : "Markets overseas", count: mood.global.rows.length, what: "the latest session of each", body: () => <BehindPart label="Other markets"><GlobalTable g={mood.global!} region={region} today={today} /></BehindPart> },
        !!mood?.calendar && calendarRows(mood.calendar, today, region).length > 0 && { id: "coming", name: "Coming up", count: calendarRows(mood.calendar, today, region).length, what: "results, IPOs and events of the week", body: () => <BehindPart label="Coming up"><CalendarTable c={mood.calendar!} today={today} region={region} /></BehindPart> },
        { id: "read", tab: "News in short", name: "What the headlines say", what: "a short AI read of today's headlines", body: () => <BehindPart label="What the headlines say">{aiCard}</BehindPart> },
        hot.length > 0 && { id: "companies", tab: "In the news", name: "Companies in today's headlines", count: hot.length, body: () => <BehindPart label="Companies in today's headlines"><HotTable ai={ai!} region={region} /></BehindPart> },
        !!ai && ai.flows.length > 0 && { id: "topics", tab: "Money and markets", name: "Money and markets in the headlines", count: ai.flows.length, body: () => <BehindPart label="Money and markets in the headlines"><TopicsTable ai={ai} /></BehindPart> },
        !!ai && ai.themes.length > 0 && { id: "themes", name: "Themes in play", count: ai.themes.length, body: () => <BehindPart label="Themes in play"><ThemesTable ai={ai} region={region} /></BehindPart> },
        !!data && { id: "headlines", name: "Headlines", count: data.headlines.length, what: "today's, newest first, with the source and time", body: () => <BehindPart label="Headlines"><HeadlinesTable items={data.headlines} ai={ai} /></BehindPart> },
        { id: "made", name: "How these figures are made", what: "where each comes from and when it is read", body: () => (
          <HowMade>
            <p>The words, the picture and every table come from one read of the figures, with one rounding, so a line and its table cannot disagree.</p>
            <p>The index's days are its daily closes, each day's move from the close before it. A sector's week and month are over its last 5 and 21 sessions; days you type run from the last close on or before the first to the last close on or before the second.</p>
            <p>What the headlines say is written by AI from today's headlines and may contain mistakes.</p>
          </HowMade>) },
      ]} />
      <p className="k-note">Facts about what happened, not a forecast.</p>
    </div>
  );
}

/** " · 16 months old" when a newer quarter's results should be out by now (filed within 60 days of a quarter's end). */
function resultsAge(quarter: string): string {
  const n = staleQuarter(quarter, 60);
  return n != null ? ` · ${monthsOld(n)}` : "";
}

/* ================= Compare ================= */
export function ComparePage() {
  const [region, setRegionState] = useRegion();
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? "", b = params.get("b") ?? "";
  const [res, setRes] = useState<{ a: Company; b: Company; ai: CompareAI } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sameMsg, setSameMsg] = useState<string | null>(null);        // the server found the two to be one company (DD-061)
  // "Asking…" is the pair's it was pressed for: another pair or market never shows it, and never gets its answer
  const [asking, setAsking] = useState<string | null>(null);
  // a link that names two companies and no market ("?a=HDFCBANK&b=ICICIBANK") opens in the market that has them, not the one this browser last used
  // (LIVE2-021): when the pair isn't found in this one, the other is tried once
  const auto = useRef<{ tried: boolean; first: Region | null; error: string | null }>({ tried: false, first: null, error: null });
  const shownKey = pairKey(region, a, b);
  const pair = useRef(shownKey);
  pair.current = shownKey;
  const today = dayIn(new Date(), marketTz(region)) ?? undefined;
  const dayText = (d: string) => fmtDate(d, { year: false });
  const setSide = (k: "a" | "b", v: string) => { const p = new URLSearchParams(params); p.set(k, v); p.set("region", region); setParams(p); };
  // another market's companies aren't this market's: switching clears both boxes
  const setRegion = (r: Region) => {
    if (r === region) return;
    setRegionState(r);
    const p = new URLSearchParams(window.location.search); p.set("region", r); p.delete("a"); p.delete("b"); setParams(p, { replace: true });
  };
  // the same company in both boxes is a slip, said kindly, and never sent to the server (DD-061)
  const same = !!a && !!b && canonTicker(region, a) === canonTicker(region, b);
  useEffect(() => {
    setAsking(null);
    setSameMsg(null);
    if (!a || !b || same) { setRes(null); setError(null); return; }
    let live = true;
    setRes(null); setError(null);
    researchApi.compare(region, a, b).then((x) => live && setRes(x)).catch((e) => {
      if (!live) return;
      if ((e as ApiError).code === "same_symbol") { setSameMsg((e as Error).message); return; }
      const t = auto.current;
      if (!params.get("region") && !t.tried) { auto.current = { tried: true, first: region, error: (e as Error).message }; setRegionState(region === "IN" ? "US" : "IN"); return; }
      // not in the other market either: the first market's message, and the market it was asked in
      if (t.tried && t.first && t.first !== region) { setError(t.error ?? (e as Error).message); setRegionState(t.first); return; }
      setError(t.tried && t.error ? t.error : (e as Error).message);
    });
    return () => { live = false; };
  }, [a, b, region, same]);
  // both prices and day moves again each minute while their market trades; the rest of the page stays as read (LIVE-1)
  useLiveRefresh(!!res && [res.a, res.b].some((c) => c.market_open && (c.quote?.at == null || liveQuote(c.quote.at))), () => {
    const key = shownKey;
    const [sa, sb] = [res!.a.symbol, res!.b.symbol];
    researchApi.quotes(region, [sa, sb]).then((q) => {
      if (pair.current !== key) return;
      const lay = (c: Company, x: Quote | null | undefined) => (x?.price != null ? { ...atPrice(c, c.quote?.price, x.price), quote: { ...c.quote, ...x }, as_of: x.at ?? c.as_of } : c);
      setRes((cur) => (cur && cur.a.symbol === sa && cur.b.symbol === sb ? { ...cur, a: lay(cur.a, q[sa]), b: lay(cur.b, q[sb]) } : cur));
    }).catch(() => undefined);
  });
  // only the AI's part is asked again; the numbers already on the page stay. The answer is put on the page only while
  // the same pair is shown (a late answer for an earlier pair is dropped)
  const rf = useStoredRefresh();
  const refreshAI = () => {
    const key = shownKey;
    rf.run(async () => { const x = await researchApi.compare(region, a, b, true); if (pair.current === key) setRes((r) => (r ? { ...r, ai: x.ai } : x)); return x.ai; });
  };
  const askAgain = () => {
    const key = shownKey;
    setAsking(key);
    researchApi.compare(region, a, b, true)
      .then((x) => { if (pair.current === key) setRes((r) => (r ? { ...r, ai: x.ai } : x)); })
      .catch(() => {})
      .finally(() => setAsking((k) => (k === key ? null : k)));
  };
  // each measure under its section ("5Y CAGR" is in Sales growth and in Profit growth): keyed by both, so one never
  // stands in for the other, and each section is labelled
  const key = (g: string, l: string) => `${g} · ${l}`;
  const rows = (c: Company) => Object.fromEntries(c.metrics.flatMap((g) => g.items.map((i) => [key(g.title, i.label), i])));
  const groups = res ? [...res.a.metrics, ...res.b.metrics] : [];
  const sections = Array.from(new Set(groups.map((g) => g.title)))
    .map((t) => ({ title: t, labels: Array.from(new Set(groups.filter((g) => g.title === t).flatMap((g) => g.items.map((i) => i.label)))) }));
  const ra = res ? rows(res.a) : {}, rb = res ? rows(res.b) : {};
  // who owns each, by the holder groups either company's latest shareholding pattern names (DD-060)
  const owners = res ? Array.from(new Set([res.a, res.b].flatMap((c) => c.shareholding?.rows.map((r) => r.label) ?? []))) : [];
  const held = (c: Company, l: string) => { const r = c.shareholding?.rows.find((x) => x.label === l); return r ? `${r.value.toFixed(1)}%` : "–"; };
  // each figure as its company page writes it (₹3.7 lakh cr, 0.44, 9.7%), never a bare number without its unit
  // a figure that compares two periods names them under it ("Jun 2026 vs Jun 2025"): the two companies' latest quarters
  // can differ, and a bare "Latest YoY" read as one period for both (R50-003)
  // and a qualifier the company's page gives a figure stays with it: TCS's 4.4% yield says it counts a ₹46 special dividend and is 2.6% without
  // it (RC2A-028)
  const QUALIFIES = /special|like-for-like|against a quarter|other income|n\/m|not meaningful/i;
  // that qualifier is a long sentence ("Includes Mar 2024: HDFC Ltd merged into it: ..."): it ran out of its table cell over the other
  // company's figures and was said six times in two tables. The cell carries a small number and the sentence is said once, under the
  // table, naming the company (LIVE1A-048)
  type Foot = { n: number; symbol: string; text: string };
  type Item = Company["metrics"][number]["items"][number];
  // (UI-CO item 8: any note longer than a short basis is one, whatever its words: "₹112 a share in the last 12 months, including a ₹46 special dividend;
  // 2.7% without it" ran across both columns)
  const qualifier = (m: Item | undefined) => { const note = (m as { note?: string } | undefined)?.note; return note && (QUALIFIES.test(note) || note.length > 48) ? note : null; };
  // worked out before the table is drawn, so the list under it and the numbers in its cells agree
  const footsOf = (sec: { title: string; labels: string[] }): Foot[] => {
    const out: Foot[] = [];
    for (const l of sec.labels) for (const c of [res!.a, res!.b]) {
      const q = qualifier((c === res!.a ? ra : rb)[key(sec.title, l)]);
      if (q && !out.some((f) => f.symbol === c.symbol && f.text === q)) out.push({ n: out.length + 1, symbol: c.symbol, text: q });
    }
    return out;
  };
  const show = (m: Item | undefined, c: Company, foots: Foot[]) => {
    if (!m) return "–";
    const q = qualifier(m);
    const foot = q ? foots.find((f) => f.symbol === c.symbol && f.text === q) : undefined;
    return <>{metricText(m, c.currency)}{foot && <sup className="cmp-foot-mark" aria-label={`see note ${foot.n}`}>{foot.n}</sup>}
      {(m as { period?: string }).period && <span className="k-sub-line">{(m as { period?: string }).period}</span>}</>;
  };
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research/compare")} title="Two companies, side by side" lede="Line up two companies' numbers with an AI summary of where they differ, or compare two to four and download the comparison as a deck." />
      <div className="k-toolbar"><RegionSwitch region={region} setRegion={setRegion} /></div>
      <Card>
        <FormGrid label="The two companies" pair>
          <Field label="First company">{(id) => <StockPicker id={id} market={region} value={a} placeholder={a ? `Change ${a}…` : "Name or symbol, e.g. TCS"} onPick={(s) => setSide("a", s)} />}</Field>
          <Field label="Second company">{(id) => <StockPicker id={id} market={region} value={b} placeholder={b ? `Change ${b}…` : "Name or symbol, e.g. Infosys"} onPick={(s) => setSide("b", s)} />}</Field>
        </FormGrid>
        {/* feat207cmp: the same two (and up to two more) page by page, as one deck. rel219 (the owner, 24 Dec: "write somewhere that you can compare
            and make a deck"): said and offered before anything is picked too, never only after */}
        <div className="k-row" data-testid="cmp-to-deck">
          <Link className="btn quiet sm" to={comparePage(region, same ? [a.toUpperCase()] : [a, b].filter(Boolean).map((s) => s.toUpperCase()))}>
            <Layers size={16} />{a && b && !same ? "Make a deck of these two" : "Compare 2 to 4 companies as a deck"}</Link>
          <span className="k-small k-muted">Growth, margins, returns, valuation, ownership and flags side by side, as a page, a PDF or a PowerPoint.</span>
        </div>
      </Card>
      {same && <EmptyState title={`${a.toUpperCase()} is in both boxes`}>Pick a different company in one of them to line the two up.</EmptyState>}
      {sameMsg && <EmptyState title="That's one company twice">{sameMsg}</EmptyState>}
      {error && <ErrorState title="The two couldn't be compared">{error}</ErrorState>}
      {(!a || !b) && !error && <EmptyState title="Pick two companies">Type a name in each box above. Their numbers, prices and an AI read of the differences line up here.</EmptyState>}
      {a && b && !same && !sameMsg && !res && !error && <Card><Skeleton label={`Comparing ${a} and ${b}`} lines={4} /></Card>}
      {res && (
        <>
          {/* the two companies as one table (UI-CO item 11, LIVE1A-050): the name (a link to its page), the price and its move, the market value and Watch: the same
              four columns for both, so nothing is said twice and no button repeats the link */}
          <Card>
            <DataTable label="The two companies" rows={[res.a, res.b]} rowKey={(c) => c.symbol} stack
              columns={[
                { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (c) => <span className="cmp-cell"><Link className="link" to={`/research/${region}/${encodeURIComponent(c.symbol)}`}><b>{c.name}</b></Link><span className="k-note">{c.symbol}</span></span> },
                { key: "p", header: "Price", numeric: true, cell: (c) => (
                  <span className="cmp-cell end"><b>{c.quote?.price != null ? price(c.quote.price, c.currency) : "–"}</b>
                    <span className="k-note">{c.quote?.kept ? priceLabel({ ...c, kept: true }, today, dayText).label : `${priceLabel(c, today, dayText).label ?? ""}${priceLabel(c, today, dayText).since ? ` ${priceLabel(c, today, dayText).since}` : ""}`}</span></span>) },
                { key: "d", header: "Change", numeric: true, cell: (c) => (c.quote?.change_pct != null ? <Delta value={c.quote.change_pct}>{pct(c.quote.change_pct, 2)}</Delta> : "–") },
                { key: "m", header: "Market value", numeric: true, cell: (c) => bigMoney(c.market_cap, c.currency) },
                { key: "w", header: "", action: true, cell: (c) => <StarButton region={region} symbol={c.symbol} name={c.name} /> },
              ]} />
          </Card>
          {/* the two prices on one % scale, from the start of the range shown (DD-060) */}
          <Card id="cmp-chart"><PriceChart region={region} symbol={res.a.symbol} currency={res.a.currency} price={res.a.quote?.price} compareWith={res.b.symbol} /></Card>
          <Card>
            {/* EXPORT: every section's measures for both companies in one CSV, as the tables show them */}
            <CardHead title="The numbers side by side" actions={<CsvButton name={`compare ${res.a.symbol} ${res.b.symbol}`} label="the numbers side by side"
              rows={sections.flatMap((sec) => sec.labels.map((l) => ({ sec, l })))}
              columns={[{ key: "s", header: "Section", cell: (x) => x.sec.title }, { key: "m", header: "Measure", cell: (x) => x.l },
                { key: "a", header: res.a.symbol, cell: (x) => show(ra[key(x.sec.title, x.l)], res.a, footsOf(x.sec)) },
                { key: "b", header: res.b.symbol, cell: (x) => show(rb[key(x.sec.title, x.l)], res.b, footsOf(x.sec)) }]} />} />
            {/* every section's columns line up: the same widths in each table, so TCS and INFY never shift (DD-060) */}
            <div className="k-stack cmp-sections">
            {sections.map((sec) => {
              const foots = footsOf(sec);
              return (
              <div key={sec.title} className="k-stack">
                <span className="k-eyebrow">{sec.title}</span>
                <DataTable stack label={`${sec.title} for both companies`} rows={sec.labels} rowKey={(l) => l}
                  columns={[{ key: "m", header: "Measure", rowHeader: true, cell: (l) => l },
                    { key: "a", header: res.a.symbol, numeric: true, cell: (l) => show(ra[key(sec.title, l)], res.a, foots) },
                    { key: "b", header: res.b.symbol, numeric: true, cell: (l) => show(rb[key(sec.title, l)], res.b, foots) }]} />
                {foots.length > 0 && <ul className="k-note cmp-foots" data-testid="cmp-note">{foots.map((f) => <li key={f.n}><sup>{f.n}</sup> {f.symbol}: {f.text}</li>)}</ul>}
              </div>
              );
            })}
            {owners.length > 0 && (
              <div className="k-stack" data-testid="cmp-owners">
                <span className="k-eyebrow">Who owns it</span>
                <DataTable stack label="Who owns each company" rows={owners} rowKey={(l) => l}
                  columns={[{ key: "m", header: "Holder", rowHeader: true, cell: (l) => holderRowName(l) },
                    { key: "a", header: res.a.symbol, numeric: true, cell: (l) => held(res.a, l) },
                    { key: "b", header: res.b.symbol, numeric: true, cell: (l) => held(res.b, l) }]} />
                <span className="k-note">From each company's latest shareholding pattern: {[res.a, res.b].map((c) => `${c.symbol} as of ${c.shareholding?.as_of ?? "–"}`).join(", ")}.</span>
              </div>
            )}
            </div>
          </Card>
          {/* the AI's read comes after the figures it reads: a five-line paragraph above the two companies and the chart pushed them
              down the page (LIVE1A-049) */}
          <Card>
            <CardHead title="AI comparison" actions={res.ai && !res.ai.error && res.ai.verdict
              ? <StoredStamp at={res.ai.generated_at} tz={marketTz(region)} busy={rf.busy} onRefresh={refreshAI} /> : undefined} />
            {res.ai && !res.ai.error && res.ai.verdict ? (
              <>
                <StoredNote busy={rf.busy} state={rf.state} at={res.ai.generated_at} tz={marketTz(region)} />
                <p className="inv-summary">{res.ai.verdict}</p>
                {res.ai.differences.length > 0 && <ul className="k-list">{res.ai.differences.map((d) => <li key={d}>{d}</li>)}</ul>}
                {/* R19: the comparison kept on the account, opened again from the saved list */}
                <div className="k-row"><SaveButton kind="compare" label="Save comparison" name={`${res.a.symbol} vs ${res.b.symbol}`} params={{ region, a: res.a.symbol, b: res.b.symbol }} snap={() => readSnap(res.ai.generated_at ?? null)} /></div>
              </>
            ) : (
              // no comparison is one calm line and one button, like the company page's AI read
              <div className="k-row ai-read-off" role="status" data-testid="compare-ai-off">
                <span className="k-small k-muted">No AI comparison right now{aiReason(res.ai?.error ?? null)} The numbers below don't depend on it.</span>
                {!aiLimited(res.ai?.error ?? null) && <button type="button" className="btn quiet sm" disabled={asking === shownKey} onClick={askAgain}>{asking === shownKey ? "Asking…" : "Ask again"}</button>}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}

/* ================= Watchlist ================= */
export function WatchlistPage() {
  const [region, setRegion] = useRegion();
  const { items, toggle, has, failed, retry, save } = useWatchlist();
  const { fail, notify, markets } = useApp();
  const [importing, setImporting] = useState(false);
  const [quotes, setQuotes] = useState<Record<string, Quote | null> | null>(null);
  // LIVE10A-014: the lists made in the Markets panel are named here too, each opening there (they were nowhere on this page)
  const [others, setOthers] = useState<WatchList[] | null>(null);
  useEffect(() => {
    let live = true;
    getLists().then((a) => { if (live) setOthers(a.lists.filter((l) => !l.default)); }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  // between the US close and its settle point the prices are the day's last prints, said as the company header says it (R13-005)
  const settling = settlingNow(markets.find((m) => m.id === region));
  // the market closed (a weekend, a holiday, after the bell): its prices are the last session's, whatever the date is in
  // its own time zone (R90-005: the US tab said "Price · today" on an Indian Saturday morning, still Friday in New York)
  const shut = (() => { const m = markets.find((x) => x.id === region); return m ? !marketState(m).open : false; })();
  const mine = (items ?? []).filter((w) => w.region === region);
  const key = mine.map((w) => w.symbol).join(",");
  useEffect(() => {
    let live = true;
    setQuotes(null);
    if (!mine.length) return;
    // the server answers 24 symbols a request (each is a price read): a longer list is asked for 24 at a time, in turn,
    // and each batch's rows fill in as it comes (review 5c: every stock after the 24th showed "–")
    void quotesInBatches((syms) => researchApi.quotes(region, syms), mine.map((w) => w.symbol), (soFar) => setQuotes(soFar), () => live);
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [region, key]);
  // beside each price: its P/E and where it sits under its 52-week high (the screener's daily figures), and how many of
  // your alerts watch it, so the list says more than the day's move (DD-072)
  const [facts, setFacts] = useState<Record<string, { pe: number | null; from_high: number | null }> | null>(null);
  const [alertCount, setAlertCount] = useState<Record<string, number>>({});
  useEffect(() => {
    let live = true;
    setFacts(null);
    if (!mine.length) return;
    api<{ facts: Record<string, { pe: number | null; from_high: number | null }> }>(`/research/watchlist/facts?region=${region}&symbols=${encodeURIComponent(mine.map((w) => w.symbol).join(","))}`)
      .then((r) => live && setFacts(r.facts)).catch(() => live && setFacts({}));
    alertsApi.list().then((r) => {
      if (!live) return;
      const n: Record<string, number> = {};
      for (const x of r.active) if (x.region === region) n[x.symbol] = (n[x.symbol] ?? 0) + 1;
      setAlertCount(n);
    }).catch(() => undefined);
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [region, key]);
  const factText = (sym: string) => {
    const f = facts?.[sym];
    if (!f) return null;
    const parts = [f.pe != null ? `P/E ${f.pe.toFixed(2)}` : null,
      f.from_high != null ? (f.from_high > -0.5 ? "near its 52-week high" : `${Math.abs(f.from_high).toFixed(1)}% below its 52-week high`) : null].filter(Boolean);
    return parts.length ? parts.join(" · ") : null;
  };
  // read again each minute while the prices are live, each row kept until its new price comes
  useLiveRefresh(!!quotes && Object.values(quotes).some((q) => liveQuote(q?.at)), () => {
    void quotesInBatches((syms) => researchApi.quotes(region, syms), mine.map((w) => w.symbol),
      (soFar) => setQuotes((cur) => ({ ...cur, ...Object.fromEntries(Object.entries(soFar).filter(([, q]) => q?.price != null)) })), () => true);
  });
  const add = (symbol: string, r: Region, name?: string) => {
    if (has(r, symbol)) { notify(watchNote(symbol, true, false)); return; }
    toggle({ region: r, symbol, name: name?.slice(0, 120) ?? null }, true).then((changed) => notify(watchNote(symbol, true, changed))).catch(fail);
  };
  // a removal takes effect at once, with Undo in its message: it puts the company back where it was (DD-025)
  const remove = (w: WatchItem) => {
    const same = (x: WatchItem) => x.region === w.region && x.symbol === w.symbol;
    const at = Math.max(0, (items ?? []).findIndex(same));
    toggle(w, false).then((changed) => {
      if (!changed) return;
      notify(`${w.symbol} removed from your watchlist.`, { label: "Undo", run: () => {
        save((cur) => (cur.some(same) ? cur : [...cur.slice(0, at), w, ...cur.slice(at)])).then(() => notify(`${w.symbol} is back on your watchlist.`)).catch(fail);
      } });
    }).catch(fail);
  };
  return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/research/watchlist")} title="Companies you're watching"
        lede="Press Watch on any company page to add it, or add one here. Saved to your account, so it's here on every device." />
      <div className="k-toolbar"><RegionSwitch region={region} setRegion={setRegion} /><RouteSeg label="Watchlist view" views={WATCH_VIEWS} /></div>
      {/* one field across the card, its title as its label: a card with a heading above a 40%-wide box was mostly empty (RC2A-039) */}
      <Card compact className="watch-add">
        <Field label="Add a company" wide>{(id) => <StockPicker id={id} market={region} clearOnPick listedOnly onPick={add} placeholder="Search by name or symbol, like RELIANCE" />}</Field>
        <p className="k-small k-muted" data-testid="watch-import-line">Have a list in another app or a spreadsheet?{" "}
          <button type="button" className="link" onClick={() => setImporting(true)}>Import a watchlist</button></p>
      </Card>
      {importing && <Suspense fallback={null}><ImportWatchlist onClose={() => setImporting(false)} lock={<PlanNote plan="basic">{FILE_LOCK}</PlanNote>} /></Suspense>}
      {items === null ? (failed
        ? <Card><ErrorState title="Your watchlist couldn't be opened" action={{ label: "Try again", onClick: retry }}>Nothing was changed. Adding or removing a company waits until it opens.</ErrorState></Card>
        : <Card><Skeleton label="Opening your watchlist" lines={3} /></Card>) : mine.length === 0 ? (
        <Card><EmptyState title={`Nothing in your ${REGION_NAME[region]} watchlist yet`}>Add a company above, or press Watch on a company page.</EmptyState></Card>
      ) : (
        <Card>
          <CardHead title={`Your ${REGION_NAME[region]} watchlist`} actions={<AlertButton region={region} choices={mine.map((w) => ({ region: w.region, symbol: w.symbol }))} />} />
          {/* cards on a phone from the start: the badges under a name arrive after the first draw, so the overflow check alone
              could still leave Actions past the edge (UI checker R18) */}
          <DataTable label="Your watchlist" stack rows={mine} rowKey={(w) => `${w.region}:${w.symbol}`}
            columns={[
              { key: "s", header: "Company", rowHeader: true, wrap: true, cell: (w) => (
                // the flags sit under the name, not in a column of their own, so a phone fits the row and its Remove (R63-003)
                <><Link className="link" to={`/research/${w.region}/${encodeURIComponent(w.symbol)}`}><b>{w.symbol}</b></Link>
                  {w.name && <span className="k-sub-line">{w.name}</span>}
                  {factText(w.symbol) && <span className="k-sub-line k-muted" data-testid="watch-facts">{factText(w.symbol)}</span>}
                  {alertCount[w.symbol] ? <span className="k-sub-line"><Link className="link" to="/alerts">{alertCount[w.symbol]} alert{alertCount[w.symbol] === 1 ? "" : "s"} on</Link></span> : null}
                  <span className="k-sub-line"><SurvBadges region={region} symbol={w.symbol} /><FoBadges region={region} symbol={w.symbol} plain /></span></>) },
              // the day's change sits under the price, not in a column of its own, so a 400px phone fits the row with its
              // Remove (R64-001: 440px of table in a 334px box, Remove and "Today" cut off)
              { key: "p", header: `Price · ${shut || Object.values(quotes ?? {}).some((q) => sessionOf(q, marketTz(region))) ? "last session" : "today"}`, numeric: true, cell: (w) => {
                const q = quotes?.[w.symbol];
                if (quotes == null || !(w.symbol in quotes)) return "…";       // its batch hasn't come yet
                if (q?.price == null) return "–";
                // LIVE20B-006: once the market has shut the price is the session's close: "Close", not the time it was last read ("15:59 IST"
                // under a close made at 15:30); its day is on the change's line
                const at = shut ? "Close" : quoteAt(q.at, marketTz(region));
                const kept = q.kept ? `Last price we have, ${q.at ? fmtDate(q.at, { year: false }) : "no date"}` : null;       // Release 242: its source isn't answering
                // out of hours the change is the last completed session's, and says its day (R41A): "today" only of today's
                // a quote from an earlier day in the market's own time zone (a US quote on a Saturday) is that session's
                // too, though the server needn't say so: its change is already the session's (R42-004: "Today" over Friday)
                const x = q.change_pct, d = sessionOf(q, marketTz(region));
                return <>{price(q.price, region === "IN" ? "INR" : "USD")}
                  {x != null && <span className="k-sub-line"><Delta value={x}>{pct(x, 2)}</Delta>{d && <span data-testid="watch-change-day"> · {fmtDate(d, { weekday: true, year: false })}</span>}</span>}
                  {(kept ?? at) && <span className="k-sub-line">{kept ?? at}</span>}{settling && <span className="k-sub-line" data-testid="watch-settling">{SETTLING}</span>}</>;
              } },
              // on a phone card Remove sits at the card's top right, not alone on a last row of its own (VR3-006)
              { key: "r", header: "", action: true, corner: true, cell: (w) => <button className="btn quiet sm icon-only" aria-label={`Remove ${w.symbol} from your watchlist`} title="Remove" onClick={() => remove(w)}><Trash size={16} /></button> },
            ]} />
        </Card>
      )}
      {others && others.length > 0 && (
        <Card testId="watch-other-lists">
          <CardHead title="Your other lists" info="The lists made in the Markets panel. Each opens there, with its prices and charts." />
          <ul className="watch-lists">
            {others.map((l) => (
              <li key={l.id}>
                <b>{l.name}</b>
                <span className="k-small k-muted"> · {l.items.length} symbol{l.items.length === 1 ? "" : "s"}{l.items.length ? `: ${l.items.slice(0, 6).map(labelOf).join(", ")}${l.items.length > 6 ? ", …" : ""}` : ""}</span>
                {" "}<button type="button" className="link" onClick={() => openMarkets({ open: true, list: l.id })}>Open in the Markets panel</button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
