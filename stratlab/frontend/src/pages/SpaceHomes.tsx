import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { DOT_COLS, IdeaBox, RulesPicture, useRuleDots } from "../components/TradeHero";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { Box, BoxRow, DateList, DateTile, dateTint, DATED, FigureTiles, inDays, KeptBox, Rows, Tag, type DatedKind, type IconName, type Tint } from "../components/kit/blocks";
import { api } from "../lib/api";
import { vixChange, type VixQuote } from "../lib/vix";
import { useApp } from "../lib/app";
import { companiesPref } from "../lib/companyScope";
import { useMarketRefresh } from "../lib/marketLive";
import { ago, bigMoney, fmtDate, istToday, money, pct, signCls } from "../lib/format";
import type { SmallRun } from "../lib/ideasView";
import { homeOf, startView } from "../lib/spaces";
import { homeRegion } from "../lib/homeMarket";
import { comingMarketEvents, evWhen, istHm, useEventsRead, type EventsView } from "../lib/marketEvents";
import { useWatchlist, REGION_NAME, type Region } from "../lib/research";
import type { LiveRow } from "../lib/types";
import { unreadLine, unreadSymbols } from "../lib/filingsText";
import { Loading, PanelSkel, VerdictBadge } from "../components/ui";
import { ErrorState, Card, CardHead, DataTable, Seg, ScrollList } from "../components/kit";
import { usePersisted } from "../lib/persist";
import { addDaysIso } from "../lib/mine";
import { TYPE_NAME, myStockRows, type ActionIn, type CalRow, type ResultIn } from "../lib/calendarRows";
import { calHref } from "../lib/calendarShow";
import { Panel } from "../components/Research";
import { WatchBoxes, type WatchFile } from "../components/invest/WatchBoxes";
import { WATCH_ORDERS, type WatchOrder } from "../lib/watchOrder";
import type { FilingSummary } from "../components/Filings";
import { FirstSteps } from "../components/FirstSteps";
import { BreadthCard } from "../components/BreadthCard";
import { InvestPicture, useInvestCompanies, useInvestPicture } from "./InvestPicture";
import { useEvenPairs } from "../lib/evenPairs";
import { Behind, BehindPart, CalmHead, HowMade, Pair, Pick } from "../components/viz";
import { PromoCountdown } from "../components/PromoCountdown";
import { Book, Layers, Library, Pulse } from "../components/Icons";
// (from the small rows module, not the Research page: LIVE13B-004, the homes' file downloaded every Research page for this one line)
import { resultDay } from "../lib/resultDay";
import type { ResultRow } from "./ResultsPage";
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

/** One tool on a space's strip. `status`: a live line (e.g. "2 running"); null while it loads (a placeholder of the
 * same height); left out, the card's foot says where it goes instead. */
type Tool = { to: string; icon: ReactNode; title: string; line: string; status?: ReactNode; plain?: boolean; go?: string; lead?: boolean; testId?: string; data?: Record<string, string>;
  /** the plan feature it needs: a plan without it sees which plan has it on the card (DP1-020) */
  flag?: string };

/* ---------- Trade: the strategy lab ---------- */
const UNREAD = "Couldn't be read just now";
type Journal = { count: number; net: number; win_rate: number | null };

/** Trade's first three tools: the home's cards and the All home's row. */
const TRADE_TOP: Tool[] = [
  { to: "/options", icon: <Layers size={18} />, title: "Options", lead: true, line: "Straddles, strangles, condors or any legs, at the live bid and ask." },
  { to: "/paper", icon: <Pulse size={18} />, title: "Paper trading", line: "Run a notebook's rules live with fake money." },
  { to: "/trade/journal", icon: <Book size={18} />, title: "Trade journal", line: "Your real trades as round trips, after charges.", data: { "data-trade": "/trade/journal" } },
];

export function TradeHome() {
  const [steps, setSteps] = useState(false);
  // a read that failed says so on its card: "None yet" and "No trades yet" are only for someone who has none
  const [rows, setRows] = useState<LiveRow[] | null>(null), [unread, setUnread] = useState({ paper: false, journal: false });
  useEffect(() => { api<LiveRow[]>("/live/sessions").then(setRows).catch(() => { setRows([]); setUnread((u) => ({ ...u, paper: true })); }); }, []);
  const [journal, setJournal] = useState<Journal | null | "none">(null);
  useEffect(() => { api<Journal>("/trade/journal/brief").then(setJournal).catch(() => { setJournal("none"); setUnread((u) => ({ ...u, journal: true })); }); }, []);
  const rules = useRuleDots(), dots = rules && rules !== "none" ? [...rules.rules].sort((a, b) => (b.gap ?? -Infinity) - (a.gap ?? -Infinity)) : [];
  const running = rows?.filter((r) => r.status === "running") ?? [];
  const options = running.filter((r) => r.instrument?.type === "OPTIONS");
  const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
  // paused and stopped apart, as Paper trading and the Options builder list them (R84-013: "1 stopped" for a paused one)
  const tools: Tool[] = [
    { ...TRADE_TOP[0], status: rows === null ? null : options.length ? `${options.length} running` : "", go: "Build a structure →" },
    { ...TRADE_TOP[1], testId: "paper-summary", go: unread.paper ? UNREAD : "None yet: start one from a notebook",
      status: rows === null ? null : running.length ? `${running.length} running` : rows.length ? ["None running", ...notRunning(rows)].join(" · ") : "" },
    { ...TRADE_TOP[2], go: unread.journal ? UNREAD : "No trades yet: add one, or a tradebook",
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
  const beat = dots.filter((d) => (d.gap ?? 0) >= 0.05).length;
  return (
    <div className="space-home trade-home">
      <CalmHead title="Have an idea? See if it ever worked" infoLabel="How a test works"
        info="Write it the way you would say it. StratLab turns it into rules, runs it on years of real prices with real costs, and tells you with four checks if it was luck. Fake money, never real orders." />
      <Box label="An idea to test" testId="trade-hero"><IdeaBox /></Box>
      <NextIdea hideStart={steps} />
      <MarketStrip />
      {/* the checklist's first step is a first test: one guide at a time, so "Start here" waits until it's gone. LIVE7B-014: the first steps in one line, as on My space and Invest */}
      <Top onSteps={setSteps} compact />
      {rules !== "none" && <RulesPicture got={rules}>{dots.length > 0 && <TradeBoxes page="trade" label="The rules behind the picture" rows={[
        { id: "rules", icon: "layers", tint: "orange", name: "Every rule that traded", count: dots.length, what: `After costs, against holding, worst fall, trades and result: ${beat} of ${dots.length} ended ahead of holding`, csv: { name: "rules StratLab tested", label: "The rules we tested", columns: DOT_COLS, rows: dots },
          body: () => <BehindPart label="The rules we tested"><DataTable stack compact tap label="The rules StratLab tested" columns={DOT_COLS} rows={dots} rowKey={(d) => d.id} /></BehindPart> },
      ]} />}</RulesPicture>}
      {/* cal94: the dates a trader needs next (F&O expiries, the RBI and the Fed, data releases), and the Calendar on them */}
      <TradeDates />
      <TradeTools tools={tools} />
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
  const tiles: { to: string; k: string; v: ReactNode; note: ReactNode; id: string; icon: IconName; tint: Tint }[] = [
    { id: "vix", to: "/trade/positioning#india-vix", icon: "pulse", tint: "blue", k: "India VIX", v: vix === null || vix === "reading" ? null : !vixIn || vix.value == null ? "–" : vix.value.toFixed(2),
      // a live quote comes with no day (the value is now's): its change stands in the line, so the tile is as tall as its three neighbours (VR2-013)
      note: vixIn && vix.value_day ? fmtDate(vix.value_day, { year: false }) : vix === "none" ? "couldn't be read" : vix === "slow" ? "taking longer than usual"
        : vix === "reading" ? "reading…" : vixNote ?? "" },
    { id: "fii", to: "/trade/positioning#pos-cash", icon: "wallet", tint: "green", k: "Foreign funds (FII/FPI), cash, net", v: b === null ? null : fii == null ? "–" : <span className={signCls(fii)}>{crore(fii)}</span>,
      note: b && b !== "none" && b.cash?.as_of ? fmtDate(b.cash.as_of, { year: false }) : b === "none" ? "couldn't be read" : "" },
    { id: "expiry", to: "/trade/events", icon: "calendar", tint: "orange", k: "Next F&O expiry", v: ev === null && !evFailed ? null : expiry ? fmtDate(expiry.date, { weekday: true, year: false }) : "–",
      note: expiry ? expiry.title : evFailed ? "couldn't be read" : "" },
    { id: "ban", to: "/trade/positioning/stocks", icon: "lock", tint: "red", k: "Banned from new F&O", v: ban === null ? (b === "none" ? "–" : null) : ban.length ? `${ban.length} stock${ban.length === 1 ? "" : "s"}` : "None",
      note: ban && ban.length ? ban.slice(0, 3).join(", ") + (ban.length > 3 ? ` and ${ban.length - 3} more` : "") : ban ? "no stock is in the ban period" : "" },
  ];
  return (
    <nav className="trade-today" aria-label="Market today">
      <FigureTiles label="Market today" cols={4} testId="trade-market" tiles={tiles.map((t) => ({ label: t.k, to: t.to, icon: t.icon, tint: t.tint, testId: `tile-${t.id}`, note: t.note || "\u00a0", value: t.v === null ? <span className="skel" aria-hidden="true" /> : t.v }))} />
    </nav>
  );
}

/** The four tools beside the idea box, each with what is going on in it now. */
const TOOL_ICON: Record<string, [IconName, Tint]> = { "/options": ["percent", "blue"], "/paper": ["pulse", "green"], "/trade/journal": ["news", "orange"], "/library": ["layers", "purple"] };
function TradeTools({ tools }: { tools: Tool[] }) {
  return (
    <nav className="trade-tools" aria-label="Trade tools">
      {tools.map((t) => <BoxRow key={t.to} to={t.to} icon={TOOL_ICON[t.to][0]} tint={TOOL_ICON[t.to][1]} name={t.title}>{t.line}
        {t.status === null ? <span className="trade-now" aria-hidden="true"><span className="skel" /></span> : (t.status || t.go) && <span className={`trade-now${t.plain || !t.status ? "" : " live"}`} data-testid={t.testId} {...t.data}>{t.status || t.go}</span>}</BoxRow>)}
    </nav>);
}

const EV_KIND: Record<string, DatedKind> = { expiry: "expiry", holiday: "holiday" };
/** "Coming up": the five dates next for a trader, a tile each. */
function TradeDates() {
  const { ev, failed, retry } = useEventsRead(), next = ev ? tradeAhead(ev) : null;
  if (next && !next.length) return null;
  return (
    <KeptBox id="dates" name="Coming up" tools={<SeeCalendar to="/trade/events" />} testId="trade-coming">
      {failed ? <ErrorState title="The market events couldn't be read" action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
        : next === null ? <div className="coming-skel"><PanelSkel label="Reading the market events" lines={1} /></div>
        : <div className="trade-dates"><DateList flat label="Coming up" rows={next.map((e) => ({ id: e.id, date: e.date, kind: EV_KIND[e.kind] ?? "market", title: e.title, line: evWhen(e) }))} /></div>}
    </KeptBox>);
}

const HAD_KEY = "stratlab.notebooks.had";

/** Trade's next step: for a new account, how a test goes and the button to start one; after that, the latest
 * notebooks to pick up again. */
function NextIdea({ count = 3, hideStart = false }: { count?: number; hideStart?: boolean }) {
  const { notebooks, notebooksFailed, refreshNotebooks, me, session } = useApp(), unread = notebooksFailed && !notebooks?.length;   // a list that couldn't be read is not "no notebooks"
  // LIVE12B-012: whether this person had any notebook last time on this device, so a new account isn't shown a 250 px "Opening your
  // notebooks" card that then goes (the start card is the same words for everyone, and with the first steps showing there is none)
  const key = `${HAD_KEY}.${session?.user?.id ?? me?.id ?? "guest"}`;
  const [had] = useState(() => { try { return localStorage.getItem(key); } catch { return null; } });
  useEffect(() => { if (notebooks && !unread) try { localStorage.setItem(key, notebooks.length ? "1" : "0"); } catch { /* storage blocked */ } }, [notebooks, unread, key]);
  const none = notebooks ? !notebooks.length : had === "0";
  const [lines, setLines] = useState<Record<string, SmallRun> | null>(null), some = !!notebooks?.length;
  useEffect(() => { if (some) api<{ runs: Record<string, SmallRun> }>("/notebooks/lines").then((d) => setLines(d.runs), () => setLines({})); }, [some]);
  // while the list is read the card holds the height it had the last time on this device at this width, else the start card's (tradehero.css), so nothing under it moves (LIVE7B-012)
  const [stood] = useState((): CSSProperties | undefined => { try { const [w, h] = (localStorage.getItem(`${key}.h`) ?? "").split(":").map(Number); return w === window.innerWidth && h > 0 ? { minHeight: h } : undefined; } catch { return undefined; } });
  useEffect(() => { const el = lines && document.querySelector<HTMLElement>("[data-testid=trade-recent]"); if (el) try { localStorage.setItem(`${key}.h`, `${window.innerWidth}:${el.offsetHeight}`); } catch { /* storage blocked */ } }, [lines, key]);
  if (notebooks === null && !none) return <div className="trade-wait" style={stood}><Box label="Opening your notebooks"><PanelSkel lines={3} label="Opening your notebooks" /></Box></div>;
  if (unread) return <KeptBox id="recent" name="Pick up where you left off" testId="trade-recent-failed"><ErrorState title="Your notebooks couldn't be read" action={{ label: "Try again", onClick: () => { void refreshNotebooks(); } }}>Nothing was changed.</ErrorState></KeptBox>;
  if (none && hideStart) return null;
  if (none || !notebooks) return (
    <KeptBox id="start" name="Start here: your first notebook" testId="trade-start">
      <ol className="how" aria-label="How a test goes">
        <li><b>1. Describe it</b><span>In plain words, in the box above. It becomes rules you can read and edit.</span></li>
        <li><b>2. Test it honestly</b><span>On years of real prices, after costs, with four checks for luck.</span></li>
        <li><b>3. Trade it on paper</b><span>If the edge holds up, run it live with fake money.</span></li>
      </ol>
    </KeptBox>
  );
  const willDraw = (n: (typeof notebooks)[number]) => !n.summary?.last_legacy && !!n.summary?.experiments;   // its line is still being read: its room is kept
  const recent = [...notebooks].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned)).slice(0, count);
  return (
    // a new idea is the box at the top of the page: no second button for it here (Release 241, the calm rule)
    <KeptBox id="recent" name="Pick up where you left off" testId="trade-recent" tools={<Link to="/notebooks" className="btn quiet sm">All {notebooks.length} notebook{notebooks.length === 1 ? "" : "s"}</Link>}>
      <div className="trade-recent" data-n={recent.length}>
        {recent.map((n) => { const run = n.summary?.last_legacy ? null : lines?.[n.id] ?? null, runs = n.summary?.experiments ?? 0, read = !lines && willDraw(n); return (
          <Link key={n.id} to={`/n/${n.id}`} className="trade-idea" data-run={run ? "" : undefined}>
            <span className="trade-idea-head"><b>{n.name}</b>{n.summary?.last_legacy ? <span className="k-note">Last run's figures not shown</span> : <VerdictBadge v={n.summary?.last_verdict} label={n.summary?.last_verdict === "no_edge" && typeof n.summary.last_return === "number" && n.summary.last_return <= -100 ? "Capital lost" : undefined} />}</span>
            <span className="k-note">{[n.instrument && "symbol" in n.instrument ? n.instrument.symbol : "", runs ? `${runs} run${runs === 1 ? "" : "s"}` : "not run yet", ago(n.updated_at)].filter(Boolean).join(", ")}</span>
            {run ? <Pair b={{ own: run.own, against: run.hold, shade: run.split, says: `The rule ended at ${pct(run.ret)}, holding at ${pct(run.buy_hold_ret)}` }} /> : read ? <span className="viz-sl-p" aria-hidden="true" /> : <span className="trade-idea-none">{runs ? "Its line stands on its own page" : "Run it once and its line stands here"}</span>}
          </Link>); })}
      </div>
      {recent.some((n) => (lines ? lines[n.id] : willDraw(n))) && <p className="k-note">Blue is the rule after costs, grey the same money simply held. The tinted end was kept unseen while the rule was built.</p>}
    </KeptBox>
  );
}

/* ---------- Invest: research ---------- */

/** The doors under the picture; where each opens (on the market picked at the top) is lib/investUi investStrip's. */
const INVEST_DOORS: Record<string, { icon: IconName; tint: Tint; name: string; line: string; flag?: string }> = {
  screens: { icon: "search", tint: "blue", name: "Screener", line: "Filter companies by growth, debt and returns" },
  rotation: { icon: "compass", tint: "green", name: "Sector rotation", line: "Which sectors lead or lag the market" },
  scan: { icon: "line", tint: "orange", name: "Trend scan", line: "Stocks in a rising trend, Supertrend up", flag: "scans" },
  dividends: { icon: "coins", tint: DATED.dividend, name: "Dividends", line: "Bonuses and splits ahead too" },
};
function InvestDoors({ region }: { region: Region }) {
  const { me } = useApp();
  return (
    <nav className="inv-doors" aria-label="Invest tools">
      {investStrip(region).map((t) => { const d = INVEST_DOORS[t.key], locked = !!d.flag && me?.plan_info.features?.[d.flag] === false;
        return <BoxRow key={t.key} to={t.to} icon={d.icon} tint={d.tint} name={d.name} tags={locked ? <Tag tint="gold">{PLAN_NAME[planOf(d.flag!)]} plan</Tag> : undefined}>{d.line}</BoxRow>; })}
    </nav>);
}

export function InvestHome() {
  useEvenPairs();
  // Release 241: a link can name the market (?region=), as the other Invest pages' do; changing it drops the other market's own filters
  const [params, setParams] = useSearchParams();
  const asked = params.get("region")?.toUpperCase();
  const [region, setMarket] = useState<Region>(() => (asked === "IN" || asked === "US" ? asked : homeRegion()));
  const setRegion = (r: Region) => { setMarket(r); setParams((p) => { const n = new URLSearchParams(p); for (const k of ["u", "sec", "min", "q", "mv"]) n.delete(k); n.set("region", r); return n; }, { replace: true, preventScrollReset: true }); };
  const st = useInvestPicture(region);
  const { items: watching } = useWatchlist();
  const mine = watching?.filter((w) => w.region === region).length ?? null;
  const companies = useInvestCompanies(region, st), [watchCsv, setWatchCsv] = useState<WatchFile | null>(null);
  // the one Invest home: what you follow and the market around it. Looking up a company is its own page (Look up a company,
  // the menu's main button), so this page has no second search box (DD-002)
  return (
    <div className="space-home">
      {/* VR5-001: the eyebrow says something the crumb and the title do not (it was "Invest" over "Invest home") */}
      <CalmHead eyebrow="Invest · companies and markets" title="Invest home">
        <Seg label="Market" value={region} onChange={(v) => setRegion(v as Region)} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
      </CalmHead>
      <Top compact />
      {/* Release 241 (owner): the market in a picture first; the shortcut boxes stay under it; every list and table the page has is under the picture (the calm rule),
          and which are open is kept on this device, so a reader who wants the watchlist every day opens it once */}
      <InvestPicture region={region} st={st} />
      {/* every door and link opens its page on the market picked here (review 5c) */}
      <InvestDoors region={region} />
      <Behind page="invest" title="Your stocks, and the figures behind the picture" rows={[
        { id: "watch", open: (mine ?? 0) >= 3 ? "main" : "wide", testId: "invest-watch-row", name: "Your watchlist", count: mine, what: "price, the day's change and the trend of each company you watch", csv: watchCsv, body: () => <BehindPart label="Your watchlist"><WatchPanel region={region} onCsv={setWatchCsv} /></BehindPart> },
        { id: "coming", open: (mine ?? 0) >= 3 ? "side" : "wide", name: "Your companies ahead", what: "the next dates of your own stocks, else the market's", body: () => <BehindPart label="Your companies ahead"><InvestComing region={region} /></BehindPart> },
        companies,
        { id: "results", icon: "doc", tint: "blue", name: "Results today", what: "the companies that report today, and the next one", body: () => <BehindPart label="Results today"><ResultsToday region={region} /></BehindPart> },
        { id: "flags", icon: "flag", tint: "red", name: "Red flags", what: "what your stocks filed that needs a closer look", body: () => <BehindPart titled label="Red flags"><RedFlags region={region} /></BehindPart> },
        { id: "breadth", icon: "bars", tint: "green", name: "Market breadth", what: "how many stocks rose and fell, and how many are above their averages", body: () => <BehindPart label="Market breadth"><BreadthCard region={region} /></BehindPart> },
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

/** The five dates next for a trader in a market. The rule is My space's (lib/marketEvents comingMarketEvents): the US tab lists the US's own (R71-004), India's holidays count (R72-005),
 * each index's next weekly expiry (DF-023), and nothing is in one "Coming up" and missing from the other (LIVE3-015). */
const tradeAhead = (v: EventsView, region: Region | undefined = "IN", limit = 5) => comingMarketEvents(v.events, { today: v.today, nowHm: istHm(), end: addDaysIso(v.today, 30), weekEnd: addDaysIso(v.today, 7), region }).slice(0, limit);

type StockResults = { today: string; mine_count: number; weeks: { to: string; rows: ResultIn[] }[] };
type StockActions = { ahead: ActionIn[] };

const COMING_KIND: Record<CalRow["type"], DatedKind> = { results: "result", action: "dividend", ipo: "ipo", event: "market", call: "call", money: "own" };
/** The Invest home's "Your companies ahead" ("Coming up" until 30 Dec 2026, beside a picture that has "The days ahead" of the whole market; inv96, owner 26 Nov): the next five dates of the person's own stocks in the market picked at the top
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
    <Card testId="invest-events" label="Your companies ahead" className="coming-mine coming-fit">
      {/* cal94: its button opens the one Calendar on this home's own dates; inv96: on My stocks, in the market picked here */}
      <CardHead title="Your companies ahead" actions={<SeeCalendar to={withRegion(calHref("mine"), region)} />} />
      {/* cal94: the wait holds the five-row table's height, so the card doesn't grow under what's above it moving (LIVE12B-012's CLS check) */}
      {/* a box a date (the owner's approval, 29 Dec 2026; a table before): the symbol, as the watchlist beside it names the stocks, with the full name in the link's title */}
      {mine ? (
        <Rows label="Your companies ahead">{mine.map((r) => <BoxRow key={r.id} testId="coming-row" lead={<DateTile date={r.date} tint={dateTint(COMING_KIND[r.type], r.date, istToday())} />} to={r.to} name={<span title={r.name}>{r.symbol ?? r.name}</span>} under={inDays(r.date, istToday())}>{r.detail || TYPE_NAME[r.type]}</BoxRow>)}</Rows>
      ) : failed ? <ErrorState title="These dates couldn't be read" action={{ label: "Try again", onClick: retry }}>Nothing was changed.</ErrorState>
      : !got || !market ? <div className="coming-skel"><PanelSkel label="Reading your stocks' dates" lines={1} /></div> : (
        <>
          <p className="small muted" data-testid="invest-coming-why">{why}</p>
          {market.length ? (
            <Rows label="Your companies ahead">{market.map((e) => <BoxRow key={e.id} testId="coming-row" lead={<DateTile date={e.date} tint={DATED.market} />} name={e.title}>{evWhen(e)}</BoxRow>)}</Rows>
          ) : <p className="small muted">Nothing dated in the next 30 days.</p>}
        </>
      )}
    </Card>
  );
}

/** The Invest home's watchlist, for the market picked at the top (R9R-008): every stock, a block sized to the screen (SCROLL BY SCREEN, site87). Its CSV is on its row, once it is open and its prices are read. */
function WatchPanel({ region, onCsv }: { region: Region; onCsv: (f: WatchFile | null) => void }) {
  const [order, setOrder] = usePersisted<WatchOrder>("stratlab.home.watch", "listed");
  const { items, failed, retry } = useWatchlist();
  const mine = (items ?? []).filter((w) => w.region === region);
  return (
    <Panel title="Your watchlist" right={<span className="k-card-actions">
      {mine.length > 1 && <Pick label="Order" value={order} fallback="listed" options={[...WATCH_ORDERS]} onChange={(v) => setOrder(v as WatchOrder)} testId="watch-order" />}
      <Link to={withRegion("/research/investor", region)} className="btn quiet sm">At a glance</Link></span>}>
      {items === null ? (failed
        ? <p className="small muted" role="alert">Your watchlist couldn't be opened. <button type="button" className="btn quiet sm" onClick={retry}>Try again</button></p>
        : <PanelSkel label="Opening your watchlist" />)
        : !mine.length ? <p className="small muted">{(items ?? []).length ? `None of your watchlist is in ${REGION_NAME[region]}. Press Watch on a ${REGION_NAME[region]} company to keep it here, with live prices.` : "Press Watch on any company to keep it here, with live prices."}</p>
        // no "INDIA" over the stocks: the market is the toggle at the top of the page (VR5-owner-1)
        : <WatchBoxes order={order} region={region} symbols={mine.map((w) => w.symbol)} names={Object.fromEntries(mine.map((w) => [w.symbol, w.name]))} onCsv={onCsv} />}
    </Panel>
  );
}

/** How many of today's results companies the Invest home names; the header links the whole day. */
const RESULTS_SHOWN = 6;
type ResultsView = { today: string; weeks: { rows: ResultRow[]; days?: { date: string; count: number }[] }[] };

const ReportsToday = ({ rows }: { rows: ResultRow[] }) => (
  <div className="inv-pairs" role="list" aria-label="Companies that report today">{rows.map((r) => (
    <div role="listitem" key={`${r.region}-${r.symbol}`}><BoxRow icon="doc" tint={DATED.result} to={`/research/${r.region}/${encodeURIComponent(r.symbol)}`} name={r.symbol} tags={<>{r.out && <Tag tint="green">Filed</Tag>}{r.mine && <Tag tint="blue">Yours</Tag>}</>} value={r.cap != null ? bigMoney(r.cap * (r.region === "IN" ? 1e7 : 1e6), r.region === "IN" ? "INR" : "USD") : undefined}>
      {[r.name && r.name.toUpperCase() !== r.symbol ? r.name : null, r.when].filter(Boolean).join(", ") || r.purpose}</BoxRow></div>))}</div>);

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
          // every company's: the largest first, a box each (30 Dec 2026; one paragraph before)
          <div className="k-stack snug" data-testid="invest-results-today">
            <p className="small muted">{rows.total.toLocaleString("en-IN")} {rows.total === 1 ? "company has" : "companies have"} results today{more ? `; the ${RESULTS_SHOWN} largest` : ", largest first"}</p>
            <ReportsToday rows={rows.today.slice(0, RESULTS_SHOWN)} />
          </div>
        ) : rows.today.length ? (
          <div data-testid="invest-results-today"><ReportsToday rows={rows.today.slice(0, RESULTS_SHOWN)} /></div>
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
              // each colour its own number: a red flag and one to look closer at are never one count
              <BoxRow key={r.symbol} testId="home-flag" icon="flag" tint="red" to={`/research/IN/${encodeURIComponent(r.symbol)}#filings`} name={r.symbol} tags={<><Tag tint="red">{r.summary.red} red</Tag>{r.summary.amber > 0 && <Tag tint="gold">{r.summary.amber} to look closer at</Tag>}</>}>
                {r.summary.total != null && <>{r.summary.total} filing{r.summary.total === 1 ? "" : "s"} in all. </>}{r.summary.fund_raise ? `Share issue to raise money filed on ${fmtDate(r.summary.fund_raise_last!)}.` : "No share issue to raise money filed."}</BoxRow>
            ))}
            </div></ScrollList>
            {unread.length > 0 && <p className="small muted" data-testid="invest-redflags-failed">{unreadLine(unread)} {retry}</p>}
          </div>
        )}
    </Panel>
  );
}

/** Every home's "Coming up" card ends its head with the way to the whole Calendar, on that home's own filter (cal94): the outlined small
 *  button the other cards' heads have (30 Dec 2026; a text link before, beside My space's and the Invest picture's buttons). */
export function SeeCalendar({ to }: { to: string }) {
  return <Link to={to} className="btn quiet sm" aria-label="Open the calendar" data-testid="see-calendar">Calendar</Link>;
}
