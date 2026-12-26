import { NoBreak } from "../components/NoBreak";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { DOT_COLS, TradeHero, useRuleDots } from "../components/TradeHero";
import { api } from "../lib/api";
import { vixChange, type VixQuote } from "../lib/vix";
import { useApp } from "../lib/app";
import { companiesPref } from "../lib/companyScope";
import { useMarketRefresh } from "../lib/marketLive";
import { ago, fmtDate, istToday, money, pct, signCls } from "../lib/format";
import { uploadedLine } from "../lib/journalTax";
import { homeOf, startView } from "../lib/spaces";
import { homeRegion } from "../lib/homeMarket";
import { usTodayNote } from "../lib/marketHours";
import { pnlLabel, priceNote, type Closes } from "../lib/holdingsEdit";
import { comingMarketEvents, evWhen, istHm, useEventsRead, type EventsView } from "../lib/marketEvents";
import { useWatchlist, REGION_NAME, type Region } from "../lib/research";
import type { LiveRow } from "../lib/types";
import { unreadLine, unreadSymbols } from "../lib/filingsText";
import { AsOf, Loading, PanelSkel, VerdictBadge } from "../components/ui";
import { ErrorState, Card, CardHead, DataTable, Disclosure, EmptyState, FigureTable, PageHeader, Seg, Signed, ScrollList } from "../components/kit";
import { addDaysIso } from "../lib/mine";
import { TYPE_NAME, myStockRows, type ActionIn, type CalRow, type ResultIn } from "../lib/calendarRows";
import { calHref } from "../lib/calendarShow";
import { Panel, WatchTable, type WatchFile } from "../components/Research";
import { SummaryLine, type FilingSummary } from "../components/Filings";
import { FirstSteps } from "../components/FirstSteps";
import { BreadthCard } from "../components/BreadthCard";
import { InvestPicture, useInvestCompanies, useInvestPicture } from "./InvestPicture";
import { Behind, BehindPart, CalmHead, HowMade } from "../components/viz";
import { PromoCountdown } from "../components/PromoCountdown";
import { Book, Calendar, Compass, Layers, Library, Pulse, Search } from "../components/Icons";
// (from the small rows module, not the Research page: LIVE13B-004, the homes' file downloaded every Research page for this one line)
import { resultDay } from "../lib/resultDay";
import type { ResultRow } from "./ResultsPage";
import { fyLabel, fyLink, movedYearNote, openFy, taxHasData, yearHasTrades } from "../lib/fy";
import { investStrip, withRegion } from "../lib/investUi";
import { notRunning } from "../lib/tradeUi";
import { nextExpiry } from "../lib/expiry";
import { PLAN_NAME, planOf } from "../lib/plans";

/* The three spaces' home pages: /trade, /invest and /money. `/` opens the one whose menu shows. Each reuses the
 * pages' own pieces; nothing here is new data, only what those pages already show, gathered.
 *
 * Every home has the same shape: a short heading, the one next step (start, or pick up where you left off), one row of
 * four equal tool cards, then one or two live panels. LIVE7B-014: no table of the space's other tools at the foot: it listed the side
 * menu's entries again (Trade "More you can do · 13 tools" and "Elsewhere in StratLab", Money's "9 tools"); the menu is on every page. */

/** `/`: the home of the space showing (for "All", of what the person came for). Waits for the account on a first visit. */
export function SpaceHome() {
  const { me, meError } = useApp();
  if (!me && !meError) return <Loading label="Opening StratLab" />;
  return <Navigate to={homeOf(startView(me?.prefs?.focus, me?.prefs?.space))} replace />;
}

/** The launch offer and the new-account checklist, right under every space home's heading. */
function Top({ onSteps, compact }: { onSteps?: (shown: boolean) => void; compact?: boolean }) {
  return <><PromoCountdown /><FirstSteps onShown={onSteps} compact={compact} /></>;
}

/** A space home's heading: the space's name, one question or title, one line under it. */
function Head({ eyebrow, title, children }: { eyebrow: string; title: string; children: ReactNode }) {
  return <PageHeader eyebrow={eyebrow} title={title} lede={children} />;
}

/** One tool on a space's strip. `status`: a live line (e.g. "2 running"); null while it loads (a placeholder of the
 * same height); left out, the card's foot says where it goes instead. */
type Tool = { to: string; icon: ReactNode; title: string; line: string; status?: ReactNode; plain?: boolean; go?: string; lead?: boolean; testId?: string; data?: Record<string, string>;
  /** the plan feature it needs: a plan without it sees which plan has it on the card (DP1-020) */
  flag?: string };

/** Four tools in one row of equal cards (two by two when the column is narrow). The lead tool is marked by its
 * border and tint, not its size. Every card has the same three lines, so the row never jumps when a status loads. */
function ToolStrip({ label, tools }: { label: string; tools: Tool[] }) {
  const { me } = useApp();
  const lockedOn = (flag?: string) => (flag && me?.plan_info.features?.[flag] === false ? PLAN_NAME[planOf(flag)] : null);
  return (
    <nav className="space-strip" aria-label={label}>
      {tools.map((t) => (
        <Link key={t.to} to={t.to} className={`k-linkcard space-card${t.lead ? " space-card-lead" : ""}`} {...t.data}>
          <span className="space-card-title">{t.icon}<b>{t.title}</b></span>
          <span className="small muted space-card-line">{t.line}</span>
          {t.status === null ? <span className="space-card-foot" aria-hidden="true"><span className="skel" /></span>
            : <span className={`small space-card-foot${t.status && !t.plain ? " live" : ""}`} data-testid={t.testId}>{lockedOn(t.flag) ? `On the ${lockedOn(t.flag)} plan →` : t.status || t.go || "Open →"}</span>}
        </Link>
      ))}
    </nav>
  );
}

/* ---------- Trade: the strategy lab ---------- */
type Journal = { count: number; net: number; win_rate: number | null };

/** Trade's first three tools: the home's cards and the All home's row. */
const TRADE_TOP: Tool[] = [
  { to: "/options", icon: <Layers size={18} />, title: "Options", lead: true, line: "Straddles, strangles, condors or any legs, at the live bid and ask." },
  { to: "/paper", icon: <Pulse size={18} />, title: "Paper trading", line: "Run a notebook's rules live with fake money." },
  { to: "/trade/journal", icon: <Book size={18} />, title: "Trade journal", line: "Your real trades as round trips, after charges.", data: { "data-trade": "/trade/journal" } },
];

export function TradeHome() {
  const [steps, setSteps] = useState(false);
  const [rows, setRows] = useState<LiveRow[] | null>(null);
  useEffect(() => { api<LiveRow[]>("/live/sessions").then(setRows).catch(() => setRows([])); }, []);
  const [journal, setJournal] = useState<Journal | null | "none">(null);
  useEffect(() => { api<Journal>("/trade/journal/brief").then(setJournal).catch(() => setJournal("none")); }, []);
  const rules = useRuleDots(), dots = rules && rules !== "none" ? [...rules].sort((a, b) => (b.gap ?? -Infinity) - (a.gap ?? -Infinity)) : [];
  const { ev } = useEventsRead(), ahead = ev ? tradeAhead(ev) : null;
  const running = rows?.filter((r) => r.status === "running") ?? [];
  const options = running.filter((r) => r.instrument?.type === "OPTIONS");
  const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
  // paused and stopped apart, as Paper trading and the Options builder list them (R84-013: "1 stopped" for a paused one)
  const tools: Tool[] = [
    { ...TRADE_TOP[0], status: rows === null ? null : options.length ? `${options.length} running` : "", go: "Build a structure →" },
    { ...TRADE_TOP[1], testId: "paper-summary",
      status: rows === null ? null : running.length ? `${running.length} running` : rows.length ? ["None running", ...notRunning(rows)].join(" · ") : "" },
    { ...TRADE_TOP[2],
      // the figure named: the trades' total, after charges as the card's line says, not a per-trade expectancy (R7O-012: "11 closed trades · ₹3").
      // Short, as the other cards' feet are: on a phone the strip's cards are one height, and the journal's four-line caveat about the tax
      // report's F&O totals (said on the journal page itself) and a three-line status stretched every card ~150 px past its text (LIVE9B-011)
      status: journal === null ? null : journal !== "none" && journal.count
        // the amount's minus stays with its number on a narrow card (R57-003)
        // one span: the footer is a flex box, and loose pieces wrapped as "net / after / charge / s" (R58-003)
        // two pieces that each stay whole, the comma with the first: no "·" left dangling at a line's end on a narrow card (LIVE9B-011)
        ? <span><span className="nowrap">{plural(journal.count, "closed trade")},</span> <span className="nowrap">{money(journal.net, "INR")} net</span></span> : "",
      // a net loss isn't shown with the green "live" dot
      plain: journal !== null && journal !== "none" && journal.net < 0 },
    { to: "/library", icon: <Library size={18} />, title: "Strategy library", line: "Published rules, each with the result of its checks." },
  ];
  return (
    <div className="space-home">
      <CalmHead eyebrow="Trade · your strategy lab" title="Have an idea? See if it ever worked" infoLabel="How a test works"
        info="Write it the way you would say it. StratLab turns it into rules, runs it on years of real prices with real costs, and tells you with four checks if it was luck. Fake money, never real orders." />
      {/* the picture (Release 241): the idea box, today's market (first, above the first steps: RC2A-038), the rules already tested and the notebooks to
          pick up, in one card. The checklist's first step is a first test: one guide at a time, so "Start here" waits until it's gone */}
      <TradeHero strip={<MarketStrip />} next={<NextIdea hideStart={steps} />} rules={rules} />
      {/* LIVE7B-014: the first steps in one line, as on My space and Invest (a 380px checklist here said them again) */}
      <Top onSteps={setSteps} compact />
      <ToolStrip label="Trade tools" tools={tools} />
      {/* cal94: the dates a trader needs next (F&O expiries, the RBI and the Fed, data releases), and the Calendar on them */}
      <Behind page="trade" rows={[
        { id: "dates", open: "wide", name: "Coming up", count: ahead?.length, what: ahead?.length ? `next: ${ahead[0].title}, ${evWhen(ahead[0])}` : "F&O expiries, the RBI and the Fed, data releases and holidays", body: () => <BehindPart label="Coming up"><NextEvents testId="trade-coming" region="IN" calendar="/trade/events" /></BehindPart> },
        dots.length > 0 && { id: "rules", open: "wide", name: "The rules we tested", count: dots.length, what: "each one's return after costs, holding, worst fall and trades", csv: { name: "rules StratLab tested", label: "The rules we tested", columns: DOT_COLS, rows: dots },
          body: () => <BehindPart label="The rules we tested"><DataTable grid compact label="The rules StratLab tested" columns={DOT_COLS} rows={dots} rowKey={(d) => d.id} /></BehindPart> },
      ]} />
      <p className="k-small k-muted" data-testid="positioning-link">FII and DII flows, futures positions, PCR and India VIX are on <Link className="link tap-link" to="/trade/positioning">Positioning</Link>. Fake money, never real orders.</p>
    </div>
  );
}

type Brief = { cash?: { as_of: string | null; fii?: { net: number | null } }; fo_ban?: string[] };
type VixBrief = { value: number | null; value_day?: string | null; quote?: VixQuote | null };

/** Trade home's market strip (DC-001: the page had no market data, only a sentence pointing to Positioning): India VIX, the
 * FIIs' cash market net, the next F&O expiry and the stocks in the F&O ban period, each linking to its page. Each figure
 * shows its own day; one that can't be read says so and the others stay. */
function MarketStrip() {
  const [b, setB] = useState<Brief | null | "none">(null);
  const [vix, setVix] = useState<VixBrief | null | "none" | "slow" | "reading">(null);
  useEffect(() => { api<Brief>("/trade/positioning?brief=true&pcr=false").then(setB).catch(() => setB("none")); }, []);
  // LIVE13B-012: the tile's own short read (the value, its change and day), not the whole panel's (its minute line, a year of closes and NIFTY's
  // IV), which kept it a grey bar for seconds after its neighbours had their values
  useEffect(() => { api<VixBrief>("/trade/vix?brief=true").then(setVix).catch(() => setVix("none")); }, []);
  // the one read that goes to a live feed can be slower than its three neighbours: it says it is reading, then after a few seconds that it is
  // taking longer, instead of a grey bar that never ends, and takes the figure when it comes (LIVE1C-070)
  useEffect(() => {
    const a = window.setTimeout(() => setVix((v) => (v === null ? "reading" : v)), 2500);
    const t = window.setTimeout(() => setVix((v) => (v === null || v === "reading" ? "slow" : v)), 6000);
    return () => { window.clearTimeout(a); window.clearTimeout(t); };
  }, []);
  // India VIX is the one live figure here (the rest are the exchange's daily files): read again each minute while India trades,
  // the tile keeping its last value when a read fails (LIVE-1)
  const vixIn = vix !== null && vix !== "none" && vix !== "slow" && vix !== "reading";
  useMarketRefresh(["IN"], () => { api<VixBrief>("/trade/vix?brief=true").then(setVix).catch(() => undefined); }, vixIn);
  const { ev, failed: evFailed } = useEventsRead();
  const today = istToday();
  const expiry = nextExpiry(ev?.events, today, istHm());
  const fii = b && b !== "none" ? b.cash?.fii?.net ?? null : null;
  const ban = b && b !== "none" ? b.fo_ban ?? [] : null;
  const crore = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })} cr`;
  // LIVE9B-014: the VIX tile as its FII neighbour: the change with ▲/▼ in the up/down colour and the day it is of, not a plain grey "+0.18 (+1.16%)"
  const vq = vixIn ? vix.quote ?? null : null;
  const vixDay = vq?.as_of ? fmtDate(vq.as_of, { year: false, tz: "Asia/Kolkata" }) : null;
  const vixNote = vq && vq.change != null
    ? <><span className={signCls(vq.change)}>{vq.change > 0 ? "▲ " : vq.change < 0 ? "▼ " : ""}{vixChange(vq)}</span>{vixDay ? <><span className="vix-sep"> · </span><span className="nowrap vix-day">{vixDay}</span></> : ""}</> : null;   // the day never splits over two lines (LIVE10B-047: "17 / Nov"); on a phone it has a line of its own, no "·" left at a line's end (LIVE11B-014)
  const tiles: { to: string; k: string; v: ReactNode; note: ReactNode; id: string }[] = [
    { id: "vix", to: "/trade/positioning#india-vix", k: "India VIX", v: vix === null || vix === "reading" ? null : !vixIn || vix.value == null ? "–" : vix.value.toFixed(2),
      // a live quote comes with no day (the value is now's): its change stands in the line, so the tile is as tall as its three neighbours (VR2-013)
      note: vixIn && vix.value_day ? fmtDate(vix.value_day, { year: false }) : vix === "none" ? "couldn't be read" : vix === "slow" ? "taking longer than usual"
        : vix === "reading" ? "reading…" : vixNote ?? "" },
    { id: "fii", to: "/trade/positioning#pos-cash", k: "FII/FPI cash, net", v: b === null ? null : fii == null ? "–" : <span className={signCls(fii)}>{crore(fii)}</span>,
      note: b && b !== "none" && b.cash?.as_of ? fmtDate(b.cash.as_of, { year: false }) : b === "none" ? "couldn't be read" : "" },
    { id: "expiry", to: "/trade/events", k: "Next F&O expiry", v: ev === null && !evFailed ? null : expiry ? fmtDate(expiry.date, { weekday: true, year: false }) : "–",
      note: expiry ? expiry.title : evFailed ? "couldn't be read" : "" },
    { id: "ban", to: "/trade/positioning/stocks", k: "In the F&O ban", v: ban === null ? (b === "none" ? "–" : null) : String(ban.length),
      note: ban && ban.length ? ban.slice(0, 3).join(", ") + (ban.length > 3 ? ` and ${ban.length - 3} more` : "") : ban ? "no stock" : "" },
  ];
  return (
    <nav className="trade-market" aria-label="Market today" data-testid="trade-market">
      {tiles.map((t) => (
        <Link key={t.id} to={t.to} className="k-linkcard space-card" data-tile={t.id}>
          <span className="small muted">{t.k}</span>
          {t.v === null ? <span className="space-card-foot" aria-hidden="true"><span className="skel" /></span> : <b className="num">{t.v}</b>}
          <span className="small muted space-card-line">{t.note}</span>
        </Link>
      ))}
    </nav>
  );
}

const HAD_KEY = "stratlab.notebooks.had";

/** Trade's next step: for a new account, how a test goes and the button to start one; after that, the latest
 * notebooks to pick up again. */
function NextIdea({ count = 3, hideStart = false }: { count?: number; hideStart?: boolean }) {
  const { notebooks, me, session } = useApp();
  // LIVE12B-012: whether this person had any notebook last time on this device, so a new account isn't shown a 250 px "Opening your
  // notebooks" card that then goes (the start card is the same words for everyone, and with the first steps showing there is none)
  const key = `${HAD_KEY}.${session?.user?.id ?? me?.id ?? "guest"}`;
  const [had] = useState(() => { try { return localStorage.getItem(key); } catch { return null; } });
  useEffect(() => { if (notebooks) try { localStorage.setItem(key, notebooks.length ? "1" : "0"); } catch { /* storage blocked */ } }, [notebooks, key]);
  const none = notebooks ? !notebooks.length : had === "0";
  if (notebooks === null && !none) return <Card className="space-next"><PanelSkel lines={3} label="Opening your notebooks" /></Card>;
  if (none && hideStart) return null;
  if (none || !notebooks) return (
    <Card className="space-next" label="Start here">
      <CardHead title="Start here: your first notebook" />
      <ol className="how" aria-label="How a test goes">
        <li><b>1. Describe it</b><span>In plain words, in the box above. It becomes rules you can read and edit.</span></li>
        <li><b>2. Test it honestly</b><span>On years of real prices, after costs, with four checks for luck.</span></li>
        <li><b>3. Trade it on paper</b><span>If the edge holds up, run it live with fake money.</span></li>
      </ol>
    </Card>
  );
  const recent = [...notebooks].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned)).slice(0, count);
  return (
    <Card className="space-next" label="Pick up where you left off">
      {/* a new idea is the box at the top of this card: no second button for it here (Release 241, the calm rule) */}
      <CardHead title="Pick up where you left off" actions={<Link to="/notebooks" className="btn quiet sm">All {notebooks.length} notebook{notebooks.length === 1 ? "" : "s"}</Link>} />
      <div className="space-recent">
        {recent.map((n) => (
          <Link key={n.id} to={`/n/${n.id}`} className="space-recent-row">
            <span className="k-stack tight space-recent-text">
              <b className="space-recent-name">{n.name}</b>
              <span className="tiny muted">{n.instrument && "symbol" in n.instrument ? `${n.instrument.symbol} · ` : ""}{n.summary?.experiments ?? 0} run{n.summary?.experiments === 1 ? "" : "s"} · {ago(n.updated_at)}</span>
              {/* LIVE20B-019: the verdict on its own line under the name, so the name has the card's whole width (it was cut to "Momentum…" beside the pill) */}
              {n.summary?.last_legacy ? <span className="tiny muted">Last run's figures not shown</span> : <span className="space-recent-verdict"><VerdictBadge v={n.summary?.last_verdict} label={n.summary?.last_verdict === "no_edge" && typeof n.summary.last_return === "number" && n.summary.last_return <= -100 ? "Capital lost" : undefined} /></span>}
            </span>
          </Link>
        ))}
      </div>
    </Card>
  );
}

/* ---------- Invest: research ---------- */

/** The strip's cards; where each opens (on the market picked at the top) is lib/investUi investStrip's. */
const INVEST_STRIP: Record<string, Omit<Tool, "to">> = {
  screens: { icon: <Search size={18} />, title: "Screener", lead: true, line: "Filter companies by plain facts: growth, debt, returns." },
  rotation: { icon: <Compass size={18} />, title: "Sector rotation", line: "Which sectors lead or lag the market, with their stocks." },
  scan: { icon: <Pulse size={18} />, title: "Trend scan", line: "Stocks in a rising trend with the Supertrend up.", flag: "scans" },
  dividends: { icon: <Calendar size={18} />, title: "Dividends", line: "Dividends, bonuses and splits ahead, for your stocks and all." },
};

export function InvestHome() {
  // Release 241: a link can name the market (?region=), as the other Invest pages' do; changing it drops the other market's own filters
  const [params, setParams] = useSearchParams();
  const asked = params.get("region")?.toUpperCase();
  const [region, setMarket] = useState<Region>(() => (asked === "IN" || asked === "US" ? asked : homeRegion()));
  const setRegion = (r: Region) => { setMarket(r); setParams((p) => { const n = new URLSearchParams(p); for (const k of ["u", "sec", "min", "q", "mv"]) n.delete(k); n.set("region", r); return n; }, { replace: true, preventScrollReset: true }); };
  const st = useInvestPicture(region);
  // every card and link opens its page on the market picked here (review 5c)
  const tools: Tool[] = investStrip(region).map((t) => ({ ...INVEST_STRIP[t.key], to: t.to }));
  const { items: watching } = useWatchlist();
  const mine = watching?.filter((w) => w.region === region).length ?? null;
  const companies = useInvestCompanies(region, st), [watchCsv, setWatchCsv] = useState<WatchFile | null>(null);
  // the one Invest home: what you follow and the market around it. Looking up a company is its own page (Look up a company,
  // the menu's main button), so this page has no second search box (DD-002)
  return (
    <div className="space-home">
      {/* VR5-001: the eyebrow says something the crumb and the title do not (it was "Invest" over "Invest home") */}
      <CalmHead eyebrow="Invest · companies and markets" title="Invest home">
        <Seg label="Market" value={region} onChange={(v) => setRegion(v as Region)} options={[{ value: "IN", label: "₹ India" }, { value: "US", label: "$ United States" }]} />
      </CalmHead>
      <Top compact />
      {/* Release 241 (owner): the market in a picture first; the shortcut boxes stay under it; every list and table the page has is under the picture (the calm rule),
          and which are open is kept on this device, so a reader who wants the watchlist every day opens it once */}
      <InvestPicture region={region} st={st} />
      <ToolStrip label="Invest tools" tools={tools} />
      <Behind page="invest" title="Your stocks, and the figures behind the picture" rows={[
        { id: "watch", open: (mine ?? 0) >= 3 ? "main" : "wide", testId: "invest-watch-row", name: "Your watchlist", count: mine, what: "price, the day's change and the trend of each company you watch", csv: watchCsv, body: () => <BehindPart label="Your watchlist"><WatchPanel region={region} onCsv={setWatchCsv} /></BehindPart> },
        { id: "coming", open: (mine ?? 0) >= 3 ? "side" : "wide", name: "Coming up", what: "the next dates of your own stocks, else the market's", body: () => <BehindPart label="Coming up"><InvestComing region={region} /></BehindPart> },
        companies,
        { id: "results", name: "Results today", what: "the companies that report today, and the next one", body: () => <BehindPart label="Results today"><ResultsToday region={region} /></BehindPart> },
        { id: "flags", name: "Red flags", what: "what your stocks filed that needs a closer look", body: () => <BehindPart titled label="Red flags"><RedFlags region={region} /></BehindPart> },
        { id: "breadth", name: "Market breadth", what: "how many stocks rose and fell, and how many are above their averages", body: () => <BehindPart label="Market breadth"><BreadthCard region={region} /></BehindPart> },
        { id: "made", name: "How this page works", what: "where its figures are from, and how to follow a company", body: () => (
          <HowMade>
            <p>What your watchlist, results days and red flags say today, and the market around them.</p>
            <p>The companies' moves are from the closes the Heatmap reads, the index levels and the flows from Market mood, and the days ahead from the calendars.</p>
            <p>To follow a company here, <Link to={`/research?region=${region}`} className="link">Look up a company</Link> you know and press Watch.</p>
          </HowMade>) },
      ]} />
      <p className="k-note">Facts, not tips.</p>
    </div>
  );
}

/** The five dates next for a trader in a market: the Trade home's row says the first of them, the table lists them all. */
const tradeAhead = (v: EventsView, region: Region | undefined = "IN", limit = 5) => comingMarketEvents(v.events, { today: v.today, nowHm: istHm(), end: addDaysIso(v.today, 30), weekEnd: addDaysIso(v.today, 7), region }).slice(0, limit);

/** The Trade home's "Coming up": the next market events (RBI policy, data releases, the Fed, index changes, holidays, each index's next
 * weekly expiry), from the Events page, as a table (the Invest home's lists the person's own stocks' dates: InvestComing). The rule is My space's (lib/marketEvents comingMarketEvents): the US tab lists the US's own (R71-004),
 * India's holidays count (R72-005), each index's next weekly expiry (DF-023), and nothing is in one "Coming up" and missing from the
 * other (LIVE3-015: this one kept a single expiry and dropped a holiday). */
function NextEvents({ limit = 5, testId = "invest-events", region, calendar = "/calendar" }: { limit?: number; testId?: string; region?: Region; calendar?: string }) {
  const { ev: v, failed, retry } = useEventsRead();
  const next = v ? tradeAhead(v, region, limit) : null;
  if (next && !next.length) return null;
  return (
    <Card testId={testId} label="Coming up">
      {/* cal94: "See calendar" opens the one Calendar on this home's own dates (Invest: your stocks', else every date; Trade: the market's) */}
      <CardHead title="Coming up" actions={<SeeCalendar to={calendar} />} />
      {/* cal94: the wait holds the five-row table's height, so the card doesn't grow under what's above it moving (LIVE12B-012's CLS check) */}
      {failed ? <ErrorState title="The market events couldn't be read" action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
        : next === null ? <div className={limit === 5 ? "coming-skel" : undefined}><PanelSkel label="Reading the market events" lines={1} /></div> : (
        <DataTable label="Coming up" rows={next} rowKey={(e) => e.id} stack={false}
          columns={[{ key: "d", header: "Date", cell: (e) => evWhen(e) }, { key: "e", header: "Event", rowHeader: true, wrap: true, cell: (e) => e.title }]} />
      )}
    </Card>
  );
}

type StockResults = { today: string; mine_count: number; weeks: { to: string; rows: ResultIn[] }[] };
type StockActions = { ahead: ActionIn[] };

/** The Invest home's "Coming up" (inv96, owner 26 Nov): the next five dates of the person's own stocks in the market picked at the top
 * (watchlist, holdings, notebooks, paper sessions): results days, ex-dividend and record dates, bonuses, splits and the other corporate
 * actions. They are the Calendar's "My stocks" rows (lib/calendarRows myStockRows, from the same two answers), so the card is the first
 * five rows of the Calendar it links to. AGMs are not among them: the app keeps no AGM dates.
 *
 * With no stocks, or none dated this week or next, the card lists the market's events under a label saying so, rather than one line:
 * the card stays useful to someone with no watchlist yet, it keeps the height its wait holds (one line under the skeleton's five rows
 * was a 220px shrink, moving the cards under it), and the label's link is the way to add stocks. The label takes the fifth row's place. */
function InvestComing({ region }: { region: Region }) {
  const [v, setV] = useState<{ region: Region; rows: CalRow[]; has: boolean } | { region: Region; error: true } | null>(null);
  useEffect(() => {
    let live = true;
    const q = `region=${region}&scope=mine`;
    Promise.all([api<StockResults>(`/research/results?${q}`), api<StockActions>(`/research/corp-actions?${q}`)]).then(([res, corp]) => {
      // the window is the Calendar's: today to the last day the results calendar covers (this week and next)
      const until = res.weeks.length ? res.weeks[res.weeks.length - 1].to : addDaysIso(res.today, 13);
      if (live) setV({ region, rows: myStockRows(res.weeks.flatMap((w) => w.rows), corp.ahead, res.today, until), has: res.mine_count > 0 });
    }).catch(() => live && setV({ region, error: true }));
    return () => { live = false; };
  }, [region]);
  const got = v?.region === region ? v : null;
  const mine = got && "rows" in got && got.rows.length ? got.rows.slice(0, 5) : null;
  const { ev, failed, retry } = useEventsRead(!!got && !mine);
  const market = ev ? comingMarketEvents(ev.events, { today: ev.today, nowHm: istHm(), end: addDaysIso(ev.today, 30), weekEnd: addDaysIso(ev.today, 7), region }).slice(0, 4) : null;
  const add = <Link to={`/research?region=${region}`} className="link">add stocks</Link>;
  const why = !got ? null : "error" in got ? <>Your stocks&apos; dates couldn&apos;t be read just now. Market events:</>
    : got.has ? <>Market events (nothing dated for your stocks this week or next)</> : <>Market events ({add} to see their dates)</>;
  return (
    <Card testId="invest-events" label="Coming up" className="coming-mine">
      {/* cal94: "See calendar" opens the one Calendar on this home's own dates; inv96: on My stocks, in the market picked here */}
      <CardHead title="Coming up" actions={<SeeCalendar to={withRegion(calHref("mine"), region)} />} />
      {/* cal94: the wait holds the five-row table's height, so the card doesn't grow under what's above it moving (LIVE12B-012's CLS check) */}
      {mine ? (
        // three columns kept as a table on a phone too: with each company named by its symbol they fit a 344px card (ui-lint R18), and a
        // row stays one line high instead of a tall card per date, so the card fits a phone's screen (the scroll rule)
        <div className="coming-fit"><DataTable label="Coming up" rows={mine} rowKey={(r) => r.id} stack={false}
          columns={[{ key: "d", header: "Date", cell: (r) => <span className="nowrap">{fmtDate(r.date, { weekday: true, year: false })}</span> },
            // the symbol, as the watchlist and Results today beside it name the stocks (a 382px column at 1280: three names and the record
            // date wrapped each row to three lines and the table ran 69px past its box, ui-lint R27/R29); the full name is the link's title
            { key: "c", header: "Company", rowHeader: true, cell: (r) => <Link className="link" to={r.to} title={r.name}>{r.symbol ?? r.name}</Link> },
            { key: "w", header: "What", wrap: true, cell: (r) => r.detail || TYPE_NAME[r.type] }]} /></div>
      ) : failed ? <ErrorState title="These dates couldn't be read" action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
      : !got || !market ? <div className="coming-skel"><PanelSkel label="Reading your stocks' dates" lines={1} /></div> : (
        <>
          <p className="small muted" data-testid="invest-coming-why">{why}</p>
          {market.length ? (
            <DataTable label="Coming up" rows={market} rowKey={(e) => e.id} stack={false}
              columns={[{ key: "d", header: "Date", cell: (e) => evWhen(e) }, { key: "e", header: "Event", rowHeader: true, wrap: true, cell: (e) => e.title }]} />
          ) : <p className="small muted">Nothing dated in the next 30 days.</p>}
        </>
      )}
    </Card>
  );
}

/** The Invest home's watchlist, for the market picked at the top (R9R-008): every stock, a block sized to the screen (SCROLL BY SCREEN, site87). Its CSV is on its row, once it is open and its prices are read. */
function WatchPanel({ region, onCsv }: { region: Region; onCsv: (f: WatchFile | null) => void }) {
  const { items, failed, retry } = useWatchlist();
  const mine = (items ?? []).filter((w) => w.region === region);
  return (
    <Panel title="Your watchlist" right={<span className="k-card-actions">
      <Link to={withRegion("/research/investor", region)} className="link">At a glance →</Link></span>}>
      {items === null ? (failed
        ? <p className="small muted" role="alert">Your watchlist couldn't be opened. <button type="button" className="btn quiet sm" onClick={retry}>Try again</button></p>
        : <PanelSkel label="Opening your watchlist" />)
        : !mine.length ? <p className="small muted">{(items ?? []).length ? `None of your watchlist is in ${REGION_NAME[region]}. Press Watch on a ${REGION_NAME[region]} company to keep it here, with live prices.` : "Press Watch on any company to keep it here, with live prices."}</p>
        // no "INDIA" over the stocks: the market is the toggle at the top of the page (VR5-owner-1)
        : <WatchTable region={region} symbols={mine.map((w) => w.symbol)} names={Object.fromEntries(mine.map((w) => [w.symbol, w.name]))} onCsv={onCsv} />}
    </Panel>
  );
}

/** How many of today's results companies the Invest home names; the header links the whole day. */
const RESULTS_SHOWN = 6;
type ResultsView = { today: string; weeks: { rows: ResultRow[]; days?: { date: string; count: number }[] }[] };

/** Results days in the market picked at the top: today's, else the next one; every company's (the largest first, the person's own among
 *  them first) or only the person's stocks, as the account chose (lib/companyScope; owner, 5 Nov: "in Invest home too it's an issue"). */
function ResultsToday({ region }: { region: Region }) {
  const { me } = useApp();
  const scope = companiesPref(me);
  const [rows, setRows] = useState<{ today: ResultRow[]; total: number; next: ResultRow | null } | null>(null);
  useEffect(() => {
    let live = true;
    setRows(null);
    Promise.all(([region] as Region[]).map((r) => api<ResultsView>(`/research/results?region=${r}&scope=${scope}`).catch(() => null)))
      .then((views) => {
        if (!live) return;
        const all = views.flatMap((v) => (v ? v.weeks.flatMap((w) => w.rows).map((r) => ({ ...r, today: v.today })) : []));
        const today = all.filter((r) => r.date === r.today);
        const next = all.filter((r) => r.date > r.today).sort((a, b) => a.date.localeCompare(b.date))[0] ?? null;
        // the day's whole count, not only the rows the calendar sent (LIVE4-008: "10 companies have results today" on a day of 118)
        const counted = views.flatMap((v) => (v ? v.weeks.flatMap((w) => w.days ?? []).filter((d) => d.date === v.today) : [])).reduce((a, d) => a + d.count, 0);
        setRows({ today, total: Math.max(counted, today.length), next });
      });
    return () => { live = false; };
  }, [region, scope]);
  const mine = scope === "mine";
  const more = rows ? rows.total > RESULTS_SHOWN : false;
  return (
    // LIVE4-008: no "and N more" tail after the names: the first six, and the whole day one tap away in the header (as the watchlist's "See all")
    <Panel title={`${region === "US" ? "US results" : "Results"} today${mine ? ": your stocks" : ""}`}
      right={<Link to={withRegion("/research/results", region)} className="link" data-testid="invest-results-all">{more ? `All ${rows!.total.toLocaleString("en-IN")} →` : "Calendar →"}</Link>}>
      {rows === null ? <PanelSkel label="Checking results dates" />
        : rows.today.length && !mine ? (
          // every company's: the largest first, in one short paragraph, so the card stays as short as it was with only your stocks beside the
          // watchlist (ui-lint R1 at 1280: four lines of companies left the watchlist with 179px empty under it)
          <p className="small" data-testid="invest-results-today">
            <span className="muted">{rows.total.toLocaleString("en-IN")} {rows.total === 1 ? "company has" : "companies have"} results today{more ? `; the ${RESULTS_SHOWN} largest` : ", largest first"}: </span>
            {rows.today.slice(0, RESULTS_SHOWN).map((r, i) => (
              <span key={`${r.region}-${r.symbol}`}>{i > 0 && " · "}<Link className="link" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>{r.mine && <span className="muted"> (yours)</span>}</span>
            ))}
          </p>
        ) : rows.today.length ? (
          <div className="k-stack snug" data-testid="invest-results-today">
            {rows.today.slice(0, RESULTS_SHOWN).map((r) => (
              <Link key={`${r.region}-${r.symbol}`} className="space-line" to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`}>
                <b>{r.symbol}</b><span className="small muted">{r.out ? "Results filed" : r.purpose}{r.when ? `, ${r.when}` : ""}</span>
              </Link>
            ))}
          </div>
        ) : (
          <p className="small muted">{mine ? `None of your ${REGION_NAME[region]} stocks has results today.` : `No ${REGION_NAME[region]} company has results today.`}{rows.next ? ` Next: ${rows.next.symbol} on ${resultDay(rows.next.date)}.` : ""}</p>
        )}
    </Panel>
  );
}

type Filings = { rows: { symbol: string; summary: FilingSummary; stale?: boolean }[]; problems?: string[] };

/** Held and watched companies with red flags filed lately (India; Basic and up, as on the red flags page). */
function RedFlags({ region }: { region: Region }) {
  const { me } = useApp();
  // until `me` has loaded the plan isn't known: the card shows its skeleton, never the Basic-plan note to a paying reader (R13S-003)
  const known = !!me;
  const allowed = !!me?.plan_info?.features?.filings;
  const [data, setData] = useState<Filings | null>(null);
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  const us = region === "US";
  useEffect(() => {
    if (!allowed || us) return;
    setData(null); setFailed(false);
    api<Filings>("/research/filings").then(setData).catch(() => setFailed(true));
  }, [allowed, us, tries]);
  const flagged = data?.rows.filter((r) => r.summary.red > 0) ?? [];
  // the feed not answering is not "you hold nothing": say which companies couldn't be read, and offer another try (R13S-002)
  const unread = unreadSymbols(data?.problems);
  const retry = <button type="button" className="btn quiet sm" onClick={() => setTries((n) => n + 1)}>Try again</button>;
  // this card reads India's exchange filings; US red flags are the Form 8-K items S&P 500 companies file with the SEC, listed
  // on the filings page's US tab (R9R-008, review 5c: the card said a US company's own page lists them, which it doesn't)
  if (us) {
    return (
      <Panel title="Red flags" right={<Link to="/research/filings?region=US" className="link">US filings →</Link>}>
        <p className="small muted" data-testid="invest-us-redflags">US red flags are read from the Form 8-K items S&P 500 companies file with the SEC: bankruptcy, delisting, auditor and officer changes. <Link className="link" to="/research/filings?region=US">See them for your watchlist or every company</Link>.</p>
      </Panel>
    );
  }
  return (
    <Panel title="Red flags in your holdings and watchlist" right={<Link to="/research/filings?region=IN" className="link">All filings →</Link>}>
      {!known ? <PanelSkel label="Checking your plan" />
        : !allowed ? <p className="small muted">Red flags for all your holdings and watchlist are on the Basic plan. Each company's own page shows its red flags on every plan.</p>
        : failed ? <p className="small muted" data-testid="invest-redflags-failed">{unreadLine([])} {retry}</p>
        : data === null ? <PanelSkel label="Reading your companies' filings" />
        : !data.rows.length && unread.length ? <p className="small muted" data-testid="invest-redflags-failed">{unreadLine(unread)} {retry}</p>
        : !data.rows.length ? <p className="small muted">You hold or watch no India stocks yet: their filings show here.</p>
        : !flagged.length ? (
          <>
            <p className="small muted">No red flags filed lately by the {data.rows.length} India compan{data.rows.length === 1 ? "y" : "ies"} you hold or watch.</p>
            {unread.length > 0 && <p className="small muted" data-testid="invest-redflags-failed">{unreadLine(unread)} {retry}</p>}
          </>
        ) : (
          <div className="k-stack snug">
            {/* the window said once, not at the start of every line (VR2-021) */}
            <p className="small muted" data-testid="invest-redflags-window">Last {flagged[0].summary.days} days</p>
            {/* every company with a red flag, scrolling inside the card past a few (SCROLL, owner 21 Nov; it was the first five, the rest unsaid) */}
            <ScrollList label="Red flags filed lately"><div className="k-stack snug">
            {flagged.map((r) => (
              <div key={r.symbol} className="space-line space-flag">
                <Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`}><b>{r.symbol}</b></Link>
                <SummaryLine bare s={r.summary} to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`} />
              </div>
            ))}
            </div></ScrollList>
            {unread.length > 0 && <p className="small muted" data-testid="invest-redflags-failed">{unreadLine(unread)} {retry}</p>}
          </div>
        )}
    </Panel>
  );
}

/* ---------- Money: what you own ---------- */
type Totals = { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; count: number; priced?: number;
  pnl_partial?: { priced: number; lines: number } | null;
  no_cost?: { count: number; symbols: string[]; value: number } | null; other_session?: string[]; session?: string | null };
type Holdings = { rows: { value: number | null; market?: string }[]; totals: Totals; prices?: boolean; closes?: Closes; us?: (Totals & { in_total: boolean }) | null; usd_inr?: number | null; updated_at: string | null; prices_at?: string | null };
type TaxYear = { fy: number; label: string; count: number; intraday: { count: number }; business: { segments: unknown[] }; units?: unknown; tax_with_cess: number; stcg: { net: number }; ltcg: { net: number }; exemption: { left: number };
  total?: { available: boolean; total?: number; income?: { business?: number; intraday?: number } }; audit?: string | null };
type Tax = { years: TaxYear[]; current_fy: number; updated_at: string | null; last_trade?: string | null; prices_at: string | null; trades: number; business_lines?: number; mf?: { count: number } | null; us_trades?: number };


/** LIVE16B-004: a Money home card's body keeps the height it had last time on this device (a phone or a wider screen) while its figures
 * load, so the card under it does not jump when they arrive (phone CLS 0.048: My Holdings grew ~120 px at 6.6 s and pushed the tax card).
 * Per-viewer convenience only (browser storage): with none kept, the placeholder's own height, as before. */
function useKeptHeight(key: string, ready: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const k = `stratlab.h.${key}.${typeof window !== "undefined" && window.innerWidth < 720 ? "p" : "w"}`;
  const [kept] = useState(() => { try { return Number(localStorage.getItem(k)) || 0; } catch { return 0; } });
  useEffect(() => {
    if (!ready || !ref.current) return;
    try { localStorage.setItem(k, String(Math.round(ref.current.getBoundingClientRect().height))); } catch { /* storage off */ }
  }, [ready, k]);
  return { ref, style: !ready && kept ? { height: kept, overflow: "hidden" as const } : undefined };
}

/** This financial year in India (April to March), as the tax card's title before its years have loaded: the same width as the year it then
 * shows, so the title never re-wraps (LIVE16B-004: "Tax this year" turned into "Tax, FY 2026-" / "27"). */
const thisFy = (): number => { const d = istToday(); const y = Number(d.slice(0, 4)), m = Number(d.slice(5, 7)); return m >= 4 ? y : y - 1; };
const taxTitle = (fy: number) => <>Tax, <span className="nowrap">{fyLabel(fy)}</span></>;

export function MoneyHome() {
  return (
    <div className="space-home">
      <Head eyebrow="Money · seen only by you" title="Your money">
        What you own and what it means at tax time, from your own files. Facts and arithmetic.
      </Head>
      {/* DG-051: the first-steps list is about trading (a backtest, paper trading, a deep dive), so Money home leaves it to Home */}
      <PromoCountdown />
      {/* CK-2: each card its own height, notes directly under its figures: the tax card's explanation is behind its (i), so the two end near each other
          without one being stretched into a blank band (RC2B-040 had stretched them) */}
      <div className="grid2 space-panels money-panels">
        <HoldingsSummary />
        <TaxSummary />
      </div>
      <MoneyComing />
    </div>
  );
}

/** Every home's "Coming up" card ends its head with the way to the whole Calendar, on that home's own filter (cal94); the same size as
 *  the other cards' head links on the page (ui100: it alone was small beside "At a glance →", "Tax report →"). */
export function SeeCalendar({ to }: { to: string }) {
  return <Link to={to} className="link" data-testid="see-calendar">See calendar →</Link>;
}

type MoneyDates = { events: { id: string; date: string; title: string; cat: string; detail: string }[] };

/** Money home's "Coming up" (cal94): the person's next tax, EMI, maturity and premium dates from the money calendar, and the Calendar
 * on their money dates. Nothing dated in the next 60 days says so in a line, with the way to add one. */
function MoneyComing() {
  const [v, setV] = useState<MoneyDates | null | "error">(null);
  useEffect(() => {
    const today = istToday();
    api<MoneyDates>(`/money/calendar?start=${today}&end=${addDaysIso(today, 60)}&cats=tax,money,custom`).then(setV).catch(() => setV("error"));
  }, []);
  const next = v && v !== "error" ? v.events.filter((e) => e.date >= istToday()).slice(0, 5) : [];
  return (
    <Card testId="money-coming" label="Coming up">
      <CardHead title="Coming up" actions={<SeeCalendar to="/money/calendar" />} />
      {v === null ? <PanelSkel label="Reading your money dates" lines={2} />
        : v === "error" ? <p className="small muted">Your money dates couldn't be read just now. <Link className="link" to="/money/calendar">Try the Calendar</Link>.</p>
        : !next.length ? <EmptyState title="Nothing dated yet" action={{ label: "Open the calendar", to: "/money/calendar" }}>Nothing in the next 60 days. Tax due dates show here, and the dates you add: an FD maturing, an EMI, a premium.</EmptyState>
        : (
          // three columns: each row stacks on a phone, so its detail is never off the edge (ui-lint R18)
          <DataTable label="Coming up" rows={next} rowKey={(e) => e.id} stack
            columns={[{ key: "d", header: "Date", cell: (e) => <span className="nowrap">{fmtDate(e.date, { weekday: true, year: false })}</span> },
              { key: "e", header: "What", rowHeader: true, wrap: true, cell: (e) => e.title },
              { key: "x", header: "Detail", wrap: true, cell: (e) => e.detail || <span className="k-muted">–</span> }]} />
        )}
    </Card>
  );
}

/** Why the gain or loss is missing: the prices not in yet (the feed off at a weekend), or no buy prices in the file. The
 * buy prices were there and the tile sent people to fix their file (DI-007). */
export function gainMissing(t: { count: number; priced?: number; no_cost?: { count: number } | null }): string {
  const noCost = t.no_cost?.count ?? 0;
  if (t.priced === 0 && noCost < t.count) return "Needs today's prices, not in yet";
  return "Needs the buy prices";
}

function HoldingsSummary() {
  const [h, setH] = useState<Holdings | null | "error">(null);
  const { markets } = useApp();
  useEffect(() => { api<Holdings>("/holdings").then(setH).catch(() => setH("error")); }, []);
  // value, gain or loss and Today again each minute while the stocks' markets trade; the tax card beside it is not read again (LIVE-1)
  useMarketRefresh(["IN", "US"], () => { api<Holdings>("/holdings").then(setH).catch(() => undefined); }, h !== null && h !== "error" && h.rows.length > 0);
  const usNote = h && h !== "error" ? usTodayNote(markets, h.us, h.usd_inr) : null;
  const kept = useKeptHeight("money-holdings", h !== null);
  return (
    <Panel title="My Holdings" right={<Link to="/holdings" className="link" data-money="/holdings">Open My Holdings →</Link>}>
      <div ref={kept.ref} style={kept.style}>
      {h === null ? <PanelSkel figs label="Adding up your holdings" />
        : h === "error" ? <p className="small muted">Your holdings couldn't be opened just now. <Link className="link" to="/holdings">Try the page</Link>.</p>
        : !h.rows.length ? (
          <div className="k-stack start">
            <p className="small muted">No holdings yet. Bring the holdings file your broker gives you, or add stocks by hand.</p>
            <Link to="/holdings" className="btn sm">Add your holdings</Link>
          </div>
        ) : (
          <div className="k-stack" data-testid="holdings-summary">
            {(() => {
              const n = h.totals.count - (h.totals.no_cost?.count ?? 0);   // the lines the value is of
              const gone = h.totals.pnl == null;
              return (
                <FigureTable label="My Holdings totals" header="Holdings" valueHeader="Now" noteHeader="Change" rows={[
                  { key: "value", label: `Value · ${n} stock${n === 1 ? "" : "s"}`, value: money(h.totals.value, "INR") },
                  // DG-050: of the lines with a price only, said so, as My Holdings says it (DG-001)
                  { key: "pnl", label: pnlLabel("Gain or loss", h.totals.pnl_partial), tone: signCls(h.totals.pnl), value: gone ? <span className="k-muted">{gainMissing(h.totals)}</span> : money(h.totals.pnl!, "INR"),
                    note: h.totals.pnl_pct != null ? <Signed value={h.totals.pnl_pct}>{pct(h.totals.pnl_pct)}</Signed> : undefined },
                  // "Today" only of today's session: the session the change belongs to is named when it is an earlier day (R41A)
                  ...(h.totals.day != null ? [{ key: "day", label: h.totals.session && h.totals.session < istToday() ? "Last session" : "Today", tone: signCls(h.totals.day), value: money(h.totals.day, "INR") }] : []),
                  ...(h.us && h.us.count > 0 ? [{ key: "us", label: "US stocks", value: money(h.us.value, "USD"),
                    note: h.us.in_total && h.usd_inr ? `at ₹${h.usd_inr.toFixed(2)} a dollar` : undefined }] : []),
                ]} />);
            })()}
            {/* the same lines as My Holdings: one with a price but no buy price is named, not half counted (R5O-004) */}
            {h.totals.no_cost && <p className="small muted">Not in these totals: {h.totals.no_cost.symbols.join(", ")} ({h.totals.no_cost.count === 1 ? "no buy price" : "no buy prices"}), except Today, which includes {h.totals.no_cost.count === 1 ? "its" : "their"} change.</p>}
            {(() => { const n = priceNote(h.prices ?? true, h.closes, h.rows, (d) => fmtDate(d, { weekday: true, year: false })); return n && <p className="small muted" data-testid="holdings-prices">{n}{h.totals.pnl_partial ? " The gain or loss is of the lines with a price." : ""}</p>; })()}
            {usNote && <p className="small muted" data-testid="us-today"><NoBreak text={usNote} /></p>}
            {(h.totals.other_session?.length ?? 0) > 0 && <p className="small muted">Today leaves out {h.totals.other_session!.join(", ")}: {h.totals.other_session!.length === 1 ? "its" : "their"} last change is from an earlier session.</p>}
            <AsOf parts={[["Prices", h.prices_at], ["Holdings", h.updated_at]]} />
          </div>
        )}
      </div>
    </Panel>
  );
}

function TaxSummary() {
  const [t, setT] = useState<Tax | null | "error">(null);
  useEffect(() => { api<Tax>("/tax").then(setT).catch(() => setT("error")); }, []);
  // the Money pages' one rule for the year (lib/fy openFy): the one being filed now, or the latest
  // year with sales when that has none (said in one line); the link to the tax report carries the year shown
  const ok = t && t !== "error" ? t : null;
  const open = ok ? openFy(ok.years.map((x) => x.fy), ok.current_fy, (fy) => ok.years.some((x) => x.fy === fy && yearHasTrades(x))) : null;
  const year = ok && open ? ok.years.find((y) => y.fy === open.fy) ?? null : null;
  // CK-2 (R1/R13): what the estimate assumes is behind the card's (i), not a three-line paragraph that made this card taller than My Holdings beside it
  const kept = useKeptHeight("money-tax", t !== null);
  const how = year?.total?.available ? "As the tax report works it out: the trades and other income in your files, at that year's slab and special rates, with surcharge and 4% cess." : "Assumes only the sales in the tradebooks you uploaded, matched first in, first out, at that year's rates after set-off and the yearly long-term exemption, with 4% cess and before any surcharge.";
  return (
    <Panel title={taxTitle(year ? year.fy : thisFy())} info={how} right={<Link to={year ? fyLink("/tax-report", year.fy) : "/tax-report"} className="link" data-money="/tax-report">Tax report →</Link>}>
      <div ref={kept.ref} style={kept.style}>
      {t === null ? <PanelSkel figs label="Working out this year's gains" />
        : t === "error" ? <p className="small muted">The tax report couldn't be opened just now. <Link className="link" to="/tax-report">Try the page</Link>.</p>
        : !taxHasData(t) ? (
          <div className="k-stack start">
            <p className="small muted">Upload your broker's tradebooks to see each financial year's capital gains and the tax on them.</p>
            <Link to="/tax-report" className="btn sm">Add your tradebooks</Link>
          </div>
        ) : (
          <div className="k-stack" data-testid="tax-summary">
            <FigureTable label="Tax estimate" header="Tax" valueHeader="Amount" noteHeader={null} rows={[
              // the tax report's own total (capital gains, F&O and intraday business income, slab, surcharge and cess), so the
              // two pages agree; the capital gains part alone said ₹0 beside a report of ₹77,61,298
              { key: "total", label: "Total tax estimate", value: money(year?.total?.available ? year.total.total ?? 0 : year?.tax_with_cess ?? 0, "INR") },
              // where the tax comes from: the F&O and intraday income beside the gains (R6O-014: ₹77,61,298 beside −₹59 and ₹0)
              ...(year?.total?.income?.business ? [{ key: "biz", label: "F&O and other business income", tone: signCls(year.total.income.business), value: money(year.total.income.business, "INR") }] : []),
              ...(year?.total?.income?.intraday ? [{ key: "intra", label: "Intraday income", tone: signCls(year.total.income.intraday), value: money(year.total.income.intraday, "INR") }] : []),
              { key: "stcg", label: "Short-term gains", tone: signCls(year?.stcg.net), value: money(year?.stcg.net ?? 0, "INR") },
              { key: "ltcg", label: "Long-term gains", tone: signCls(year?.ltcg.net), value: money(year?.ltcg.net ?? 0, "INR") },
            ]} />
            {/* the tax audit fact (turnover, the report's date, the penalty) is seven lines: behind a fold, so this card is not twice My Holdings' height (LIVE1C-051) */}
            {year?.audit && <Disclosure summary="Tax audit (section 44AB)" testId="tax-audit"><p className="small">{year.audit}</p></Disclosure>}
            <p className="tiny muted">{year?.count ? `${year.count} sale${year.count === 1 ? "" : "s"} in ${year.label}.` : `No sales in ${year?.label ?? "this year"}.`}{year && open?.from != null ? ` ${movedYearNote(open.from, year.fy, ok!.current_fy, "sales")}` : ""}{year && open?.from == null && year.fy === ok!.current_fy - 1 ? ` ${year.label} is the year being filed.` : ""} An estimate to check with your CA.</p>
            {(t.updated_at || t.last_trade) && <p className="tiny muted" data-testid="tax-uploaded">{uploadedLine(t.updated_at, t.last_trade, (iso) => fmtDate(iso, { tz: "Asia/Kolkata" }))}</p>}
            {/* no "Prices as of": nothing on this card is at today's price, only sales already made (R66-008) */}
          </div>
        )}
      </div>
    </Panel>
  );
}
