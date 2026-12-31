import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TrendWords } from "../components/TrendWords";
import { Link, useSearchParams } from "react-router-dom";
import { api, dataUrl, type ApiError } from "../lib/api";
import { numberProblem, problems, qtyProblem, type Limits } from "../lib/validate";
import { useApp } from "../lib/app";
import { useMarketRefresh } from "../lib/marketLive";
import { usTodayNote } from "../lib/marketStamps";
import { aFile, ago, asOf as asOfText, dateOnly, daysOld, fmtDate, HOLDINGS_OLD_DAYS, inr, IST, istToday, marketTz, money, pct, price, qty as qtyText, safeHref, signTone, sourceWords, dateOnceIn } from "../lib/format";
import { fileLine } from "../lib/fileLine";
import { Modal } from "../components/ui";
import { NoBreak } from "../components/NoBreak";
import { Plus, Trash, Upload } from "../components/Icons";
import { track } from "../lib/analytics";
import { dividendLines, HoldingsDividends, HoldingsNotices, useHoldingsActions } from "../components/HoldingsActions";
import { HoldingsFilings, type HeldFiling } from "../components/HoldingsFilings";
import { HoldingsPicture } from "../components/HoldingsPicture";
import { BoxRow, GainBars, NoteBoxes, PARTS, Rows, SlimRow, SplitBar } from "../components/kit/blocks";
import { gainRows, gainSaid, type GainRow } from "../lib/holdingsPicture";
import { accountOf, filterHoldings, HOLD_ALLOWED, HOLD_FILINGS, HOLD_FILTERS, HOLD_GAINS, HOLD_KINDS, HOLD_MARKETS, HOLD_MOVES, HOLD_RESULTS, HOLD_TRENDS, HOLD_VIEW, HOLD_WEIGHTS, HOLD_WORTH, marketOf, rateOf, worthOf, type HoldHistory } from "../lib/holdingsPicture";
import { useEvenPairs } from "../lib/evenPairs";
import { sortRows, type SortWay } from "../lib/sortRows";
import { useViewState } from "../lib/viewState";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns } from "../components/viz";
import { SurvBadges } from "../components/Surveillance";
import { EtfGapBadge } from "../components/EtfGap";
import { Badge, Card, CardHead, CsvButton, ConfirmDialog, DataTable, Disclosure, EmptyState, ErrorState, Field, FormActions, FormGrid, PlanNote, Seg, Signed, Spark, StockPicker, UploadButton, type Column, UploadProblem, usePhone, useUploadProblem } from "../components/kit";
import { heldLine } from "../lib/fullBoxes";
import { leftOutLine, planIdOf } from "../lib/lockText";
import { PlanInline } from "../components/PlanInterest";
import { zerodhaEmpty, type ZerodhaRead } from "../lib/zerodha";
import { orList } from "../lib/brokers";
import { BrokerGuide } from "../components/BrokerGuide";
import { InboxButton, InboxPanel, useInbox } from "../components/InboxPanel";
import { SourceChip } from "../components/kit/SourceChip";
import { dayLabel, dollarRate, editChange, importedLine, oldPart, pnlLabel, priceNote, syncedNote, type Change, type Closes, type HoldingSource, type Mkt } from "../lib/holdingsEdit";
import { MemberScope, useOnePerson } from "../components/MemberScope";
import { tableCsv } from "../components/kit/DataTable";
import { csvName } from "../lib/csv";
import { downloadCsv } from "../lib/csvDownload";

/* /holdings: the stocks you hold, valued at today's prices: each one's value, gain or loss, trend and filings, the sector
 * mix, dividends and corporate actions, from a broker file or typed in. Facts, not advice. Since Release 246 the picture leads
 * (HoldingsPicture: the value against the money put in, what it is made of, the sectors), with the list one press away and the other tables closed under it. */

type Row = {
  symbol: string; exchange: string; name: string; sector: string; qty: number; avg: number | null; price: number | null;
  value: number | null; invested: number | null; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null;
  weight: number | null; market?: "IN" | "US"; currency?: string; session?: string | null;
  kind?: "stock" | "etf" | "reit" | "invit" | "sgb"; kind_label?: string | null;   // ETFs, REITs, InvITs and gold bonds get a badge
  via?: string | null;   // the broker or statement that syncs it (kite, ibkr, cas)
  price_from?: "close" | "file" | null;   // live prices off: the exchange's last close, or the close in the uploaded file
};
type UsTotals = { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; count: number; in_total: boolean };
type View = {
  rows: Row[]; allocation: { sector: string; value: number; pct: number | null; count: number }[];
  totals: { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; count: number; priced: number;
    pnl_partial?: { priced: number; lines: number } | null;
    no_cost?: { count: number; symbols: string[]; value: number } | null; session?: string | null; other_session?: string[] };
  source: string | null; updated_at: string | null; sources?: HoldingSource[]; prices: boolean; prices_at?: string | null; us_prices_at?: string | null; closes?: Closes; limit: number; facts_max: number;
  us?: UsTotals | null; usd_inr?: number | null; usd_inr_at?: string | null; us_prices?: boolean | null;
  /** the connected Zerodha account's last read (R7M-009); absent when it isn't connected */
  zerodha?: ZerodhaRead | null;
  /** whether Zerodha login is open for this account (LIVE1B-042: "Connect Zerodha" was offered where it isn't there) */
  zerodha_open?: boolean;
  /** the other connected brokers' last reads (Upstox, Dhan), and the brokers this account may connect in Settings */
  brokers?: { key: string; name: string; live: boolean; count: number | null; read_at: string | null }[];
  brokers_open?: string[];
};
type Facts = {
  stage: number | null; st_up: boolean | null; signal: string | null; red: number | null; amber: number | null; flags: string[];
  recent: { at: string; label: string; severity: string; subject: string; url: string | null }[]; results: { date: string; subject: string; url: string | null } | null;
};
type Hold = typeof HOLD_VIEW & { p: string };
const VIEW: Hold = { ...HOLD_VIEW, p: "1y" };
const SHOW = [{ value: "picture", label: "Picture" }, { value: "list", label: "List" }];
/** the columns there to be added, off until picked */
/** On a phone the past year's line stands on the row's first line, before its value. */
const phoneCols = (cols: Column<Row>[]): Column<Row>[] => { const year = cols.find((c) => c.key === "year"); return year ? [cols[0], { ...year, brief: true }, ...cols.slice(1).filter((c) => c !== year)] : cols; };
/** The ways the sectors could be put in order in their table; the first is the largest. */
const SECTOR_WAYS: SortWay<{ sector: string; count: number; value: number; pct: number | null }>[] = [{ value: "small", label: "Smallest first", of: (a) => a.value }, { value: "name", label: "By name", of: (a) => a.sector }, { value: "count", label: "Most holdings", of: (a) => a.count, down: true }];
const EXTRA = ["sector", "acct", "kind", "trend", "filings", "results"];
type FactsReply = { rows: Record<string, Facts>; filings: boolean; filings_plan: string; checked: number; count: number };
type Unmatched = { line: number | null; text: string; reason: string };
type Saved = { symbol: string; exchange?: string | null; qty: number; avg: number | null };
type ImportReply = { broker: string; imported: number; saved: boolean; duplicate?: boolean; overlap?: string[]; saved_lines?: Saved[]; unmatched: Unmatched[]; unmatched_count: number; over_limit: string[]; limit: number; holdings: View };

const MAX_MB = 2;
const BROKERS = "Zerodha (Console or Kite), Groww, Upstox, Angel One, ICICI Direct and HDFC Securities";
const usd = (v: number | null | undefined) => money(v, "USD", 0);
/** "Connect Zerodha, Upstox or your statement inbox once": the brokers this account may log in to, else the inbox alone. */
const connectOffer = (v: { zerodha_open?: boolean; brokers_open?: string[] } | null | undefined) => {
  const open = v?.brokers_open ?? (v?.zerodha_open === false ? [] : ["Zerodha"]);
  return open.length ? `Connect ${orList([...open, "your statement inbox"])} once` : "Connect your statement inbox once";
};
const isUS = (r: Row) => r.market === "US";
const cur = (r: Row) => r.currency ?? "INR";
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };

const Trend = ({ f }: { f?: Facts }) => (!f || f.stage == null ? <span className="k-muted">–</span> : <>Stage {f.stage} · ST {f.st_up ? "up" : "down"}</>);

function FilingsCell({ f, allowed, plan }: { f?: Facts; allowed: boolean; plan?: string }) {
  if (!allowed) return <span className="k-muted">{plan ?? "Basic"}</span>;
  if (!f || f.red == null) return <span className="k-muted">–</span>;
  if (f.red) return <span>{f.red} red flag{f.red === 1 ? "" : "s"}</span>;
  return <>{f.amber ? `${f.amber} to look at` : "No red flags"}</>;
}

/** The limits the server keeps (HoldingItem in models.py), checked here first so they're said under the box. */
const QTY: Limits = { min: 0, above: true, max: 1e9 };
const AVG: Limits = { min: 0, max: 1e8, optional: true };

// feat110: the Portfolio X-ray tab is its own chunk, fetched only when the tab opens
const XrayTab = lazy(() => import("./XrayTab"));

/** The X-ray's tables in one file, each under its own name. */
function saveReport(parts: { name: string; columns: Column<never>[]; rows: never[] }[], day: string) {
  downloadCsv(csvName("X-ray of your holdings", day), ["X-ray of your holdings", day], parts.flatMap((p) => { const t = tableCsv(p.columns, p.rows); return [[], [p.name], t.head, ...t.rows]; }));
}

function HoldingsPageInner() {
  const phone = usePhone();
  useEvenPairs();
  const { view: f, set, reset } = useViewState<Hold>("holdings", VIEW, HOLD_ALLOWED, ["q"]);
  const [secBy, setSecBy] = useState("");
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "xray" ? "xray" : "positions";
  const one = useOnePerson();
  const [box, setBox] = useInbox(tab === "positions" && one), [mail, setMail] = useState(false);      // the statement inbox, one part with Mutual funds and Settings
  const { fail, notify, markets, me } = useApp();
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [facts, setFacts] = useState<FactsReply | null>(null);
  const [history, setHistory] = useState<HoldHistory | null>(null), [noDays, setNoDays] = useState(false);
  const [importing, setImporting] = useState(params.get("do") === "import"), [adding, setAdding] = useState(params.get("do") === "add");      // the title row's two boxes
  // MONEY-2: a file adds to what's held unless "Start again" is chosen, and that asks first, naming what it replaces
  const [mode, setMode] = useState<"replace" | "add">("add");
  const [replacing, setReplacing] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [readingFrom, setReadingFrom] = useState<string | null>(null);   // the broker chip reading now (its loading bar)
  const [pending, setPending] = useState<File | null>(null);              // a file picked, waiting for Add or Start again (R15 #4)
  const [overlapFile, setOverlapFile] = useState<File | null>(null);      // a file naming stocks already held, waiting for the user's word (LIVE10B-024)
  const [reading, setReading] = useState(false);        // a file is being read: only then does the upload button say "Reading…" (LIVE1B-047)
  const [result, setResult] = useState<(ImportReply & { replaced: boolean; usKept: number }) | null>(null);
  const [edit, setEdit] = useState<Row | null>(null);
  const editAt = useRef(0);                        // the edited row's place, so focus lands on its neighbour if it's removed
  const [asking, setAsking] = useState(false);
  const [add, setAdd] = useState<{ symbol: string; qty: string; avg: string; market: Mkt }>({ symbol: "", qty: "", avg: "", market: "IN" });
  const [addErr, setAddErr] = useState<Partial<Record<"symbol" | "qty" | "avg", string>>>({});
  const [picked, setPicked] = useState("");        // the symbol picked from the suggestions (what the box shows until you type)
  const [boxes, setBoxes] = useState(0);           // a new number empties the stock box

  const factsSeq = useRef(0);
  const loadFacts = useCallback((v: View) => {
    const n = ++factsSeq.current;
    setFacts(null);
    if (v.rows.length) api<FactsReply>("/holdings/facts").then((f) => n === factsSeq.current && setFacts(f)).catch(() => n === factsSeq.current && setFacts({ rows: {}, filings: true, filings_plan: "Basic", checked: 0, count: 0 }));
  }, []);
  const [actionsAt, setActionsAt] = useState(0);         // reload the corporate actions whenever the holdings change
  // a bonus or split waiting for an answer stands over the picture, and is read a moment after the holdings: the picture waits for that read
  // (a few seconds at most), so a notice doesn't push it down the screen as it lands
  const [actionsReady, setActionsReady] = useState(!one);
  useEffect(() => {
    if (!view || actionsReady) return;
    if (!view.rows.length) { setActionsReady(true); return; }      // nothing held: no dividends card to wait for, now or after an add
    const t = window.setTimeout(() => setActionsReady(true), 3000);
    return () => window.clearTimeout(t);
  }, [view, actionsReady]);
  const readSeq = useRef(0);                       // one more with every full reading, so a price update begun before it is dropped
  const put = useCallback((v: View) => { readSeq.current++; setView(v); }, []);
  const daysSeq = useRef(0);
  const loadDays = useCallback((v: View) => {
    const n = ++daysSeq.current;
    setNoDays(false);
    if (v.rows.length) api<HoldHistory>("/holdings/history").then((h) => n === daysSeq.current && setHistory(h)).catch(() => n === daysSeq.current && setNoDays(true));
    else setHistory(null);
  }, []);
  const show = useCallback((v: View) => { put(v); loadFacts(v); loadDays(v); setActionsAt((n) => n + 1); }, [put, loadFacts, loadDays]);
  const load = useCallback(() => {
    setError(null);
    api<View>("/holdings").then(show).catch((e) => { setError(e instanceof Error ? e.message : "Your holdings couldn't be read."); fail(e); });
  }, [show, fail]);
  useEffect(() => { load(); }, [load]);
  // the prices, values and the day's change again each minute while the stocks' markets trade (LIVE-1). Only the view is replaced:
  // the filings and trend facts, the dividends and corporate actions and the uploads are not read again, and an edit's answer that
  // lands first is never overwritten by a price update that was begun before it.
  useMarketRefresh(["IN", "US"], () => {
    const n = readSeq.current;
    api<View>("/holdings").then((v) => { if (n === readSeq.current) setView(v); }).catch(() => undefined);
  }, !!view && view.rows.length > 0 && !busy);

  // a connected Zerodha is read again from here, not only from Settings; a login that has ended goes to Zerodha's own sign-in (LIVE1C-057)
  const refreshZerodha = async () => {
    setBusy(true); setReadingFrom("zerodha");
    try {
      const r = await api<{ count: number }>("/connect/kite/refresh", { method: "POST" });
      notify(`Read ${r.count} holding${r.count === 1 ? "" : "s"} from Zerodha.`);
      load();
    } catch (e) {
      if ((e as { code?: string }).code === "login_needed") {
        try { const r = await api<{ url: string }>("/connect/kite/login"); window.location.href = r.url; return; } catch (e2) { fail(e2); }
      } else fail(e);
    } finally { setBusy(false); setReadingFrom(null); }
  };

  // Upstox and Dhan, read again from here the same way
  const refreshBroker = async (b: { key: string; name: string }) => {
    setBusy(true); setReadingFrom(b.key);
    try {
      const r = await api<{ count: number }>(`/connect/${b.key}/refresh`, { method: "POST" });
      notify(`Read ${r.count} holding${r.count === 1 ? "" : "s"} from ${b.name}.`);
      load();
    } catch (e) {
      if ((e as { code?: string }).code === "login_needed") {
        try { const r = await api<{ url: string }>(`/connect/${b.key}/login`); window.location.href = r.url; return; } catch (e2) { fail(e2); }
      } else fail(e);
    } finally { setBusy(false); setReadingFrom(null); }
  };

  const { problem, clear: clearProblem, refused, reject } = useUploadProblem();     // a refused file's reason stays beside the upload (RC6-010)
  const pick = async (files: FileList | null, reset: () => void) => {
    const f = files?.[0];
    if (!f) return;
    // LIVE1B-002: the last file's answer goes the moment another is picked, so a refusal never sits under an old "saved" line
    setResult(null); clearProblem(); setOverlapFile(null);
    if (f.size > MAX_MB * 1024 * 1024) { reject(`That file is larger than ${MAX_MB} MB. A holdings export is much smaller; check it's the right file.`); reset(); return; }
    // nothing held yet: the file is the holdings either way, read at once. With holdings, the file waits for Add or Start again,
    // which show only now (R15 #4, owner 7 Nov: the choice took a row before any file was picked)
    reset();
    if (rows.length) { setMode("add"); setPending(f); return; }
    await upload(f, "replace");
  };
  /** The picked file, read the way chosen; held Indian stocks and "Start again" are asked first (MONEY-2). */
  const readPending = async () => {
    const f = pending;
    if (!f) return;
    setPending(null);
    if (mode === "replace" && rows.some((r) => !isUS(r))) { setReplacing(f); return; }
    await upload(f, mode);
  };
  const upload = async (f: File, how: "replace" | "add", overlapOk = false) => {
    setBusy(true); setReading(true); setOverlapFile(null);
    try {
      let data: string;
      // MONEY-6a: the browser failing to open the file is said as that: nothing was sent, so nothing changed
      try { data = await dataUrl(f); } catch {
        reject(`${f.name} couldn't be opened here, so nothing was sent and your holdings are unchanged. Pick the file again (if it was changed after you picked it, pick the saved copy).`);
        return;
      }
      const r = await api<ImportReply>("/holdings/import", { method: "POST", body: { filename: f.name, data, mode: how, overlap_ok: overlapOk } });
      if (r.overlap?.length) setOverlapFile(f);
      track("holdings imported", { rows: r.imported, method: how });
      setResult({ ...r, replaced: how === "replace", usKept: r.holdings.us?.count ?? 0 });
      setImporting(false);                          // what it read is said on the page itself
      show(r.holdings);
    } catch (e) {
      // a failure after the file was sent may have come after it was saved: the holdings are read again, so the page
      // shows what is saved rather than an error over a list that has quietly changed (MONEY-6a)
      if (!refused(e)) { fail(e); load(); }
    } finally {
      setBusy(false); setReading(false);
    }
  };

  /** Send only what changed: the server applies it to the holdings as saved now, so a sync that landed while the page was
   * open stays. A symbol no listed company has comes back to `onMissing` (said under the box) or as a toast. */
  const save = async (changes: Change[], done?: string, onMissing?: (msg: string) => void, onFields?: (f: { qty?: string; avg?: string }) => void) => {
    setBusy(true);
    try {
      const r = await api<{ unmatched: Unmatched[]; notes?: string[]; holdings: View }>("/holdings", { method: "PUT", body: { changes } });
      show(r.holdings);
      if (r.notes?.length) done = [done, ...r.notes].filter(Boolean).join(" ");
      // a line stopped for its size (LIVE1B-003) is said under the quantity box; a symbol no company has, under the symbol box
      const sized = r.unmatched.find((u) => u.reason.endsWith("Check the quantity."));
      const missing = sized ? null : r.unmatched.length
        ? `${r.unmatched.map((u) => u.text).join(", ")}: ${r.unmatched[0].reason.startsWith("No US") ? "no US-listed company has that ticker" : "no listed company on NSE or BSE has that symbol"}. Pick one from the suggestions.` : null;
      if (sized) { if (onFields) onFields({ qty: sized.reason }); else if (onMissing) setAddErr((x) => ({ ...x, qty: sized.reason })); else notify(sized.reason); }
      else if (missing) (onMissing ?? notify)(missing);
      else if (done) notify(done);
      return !r.unmatched.length;
    } catch (e) {
      const f = (e as ApiError).fields;
      if (f && (f.qty || f.avg) && (onFields || onMissing)) (onFields ?? ((x) => setAddErr((y) => ({ ...y, ...x }))))({ ...(f.qty ? { qty: f.qty } : {}), ...(f.avg ? { avg: f.avg } : {}) });
      else fail(e);
      return false;
    } finally { setBusy(false); }
  };

  const addOne = async () => {
    const errs = problems({
      symbol: add.symbol.trim() ? null : "Type a name or symbol, then pick the company.",
      qty: qtyProblem(add.qty, add.market, QTY), avg: numberProblem(add.avg, { ...AVG, unit: add.market === "US" ? "$" : "₹" }),
    });
    setAddErr(errs);
    if (Object.keys(errs).length) return;
    const q = Number(add.qty.replace(/,/g, "")), a = add.avg.trim() ? Number(add.avg) : null;
    if (await save([{ op: "add", symbol: add.symbol.trim(), qty: q, avg: a, market: add.market }], `${add.symbol.trim().toUpperCase()} added.`,
      (msg) => setAddErr({ symbol: msg }))) {
      if (!rows.length) setAdding(true);            // the first one: the form goes from the page into its button's box, still open for the next
      setAdd({ symbol: "", qty: "", avg: "", market: add.market }); setPicked(""); setBoxes((n) => n + 1); setAddErr({});
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api("/holdings", { method: "DELETE" });
      setResult(null); setFacts(null);
      put(await api<View>("/holdings"));
      notify("Your holdings are deleted.");
    } catch (e) { fail(e); } finally { setBusy(false); setAsking(false); }
  };

  const rows = useMemo(() => view?.rows ?? [], [view]), some = rows.length > 0;
  const t = view?.totals;
  const actions = useHoldingsActions<View>({ version: actionsAt, held: some && one, onHoldings: put, onLoaded: () => setActionsReady(true) });
  const withFilings = facts ? rows.filter((r) => (facts.rows[r.symbol]?.recent.length ?? 0) > 0) : [];
  const rate = useMemo(() => rateOf(view?.usd_inr), [view?.usd_inr]);
  // a filter on what the exchange filings or the price trend say waits for them, rather than leaving nothing
  const left = useMemo(() => filterHoldings(rows, facts ? f : { ...f, trend: "", fil: "", res: "" }, facts?.rows ?? null, rate, istToday()), [rows, facts, f, rate]);
  const narrowed = left.length < rows.length;
  const year = (r: Row) => { const c = history?.stocks[`${marketOf(r)}:${r.symbol}`]?.c.filter((x): x is number => x != null).slice(-250) ?? []; return c.length > 20 ? c : null; };

  const cols: Column<Row>[] = [
    { key: "stock", header: "Stock", rowHeader: true, cell: (r) => (
      <>
        {r.kind && r.kind !== "stock" ? <b>{r.symbol}</b> : <Link className="link" to={`/research/${isUS(r) ? "US" : "IN"}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>}
        {r.exchange === "BSE" && <span className="k-note"> BSE</span>}{isUS(r) && <span className="k-note"> US</span>}
        {r.kind_label && <> <span className={`badge kind-${r.kind}`} title="Instrument type">{r.kind_label}</span></>}
        <div className="k-note k-clip">{r.name}</div>
        {!isUS(r) && (!r.kind || r.kind === "stock") && <SurvBadges region="IN" symbol={r.symbol} />}{!isUS(r) && r.kind === "etf" && <EtfGapBadge symbol={r.symbol} price={r.price} day={r.session} />}
      </>) },
    { key: "value", header: "Value", numeric: true, brief: true, cell: (r) => money(r.value ?? r.invested, cur(r), 0) },
    // a missing figure says why, so a dash is never a puzzle (R1-053)
    { key: "pnl", header: "Unrealised P&L", numeric: true, line: true, cell: (r) => (r.pnl == null
      ? <>–<span className="k-sub-line">{r.price == null ? "no price yet" : "no average price"}</span></>
      : <><span className={tone(r.pnl)}>{r.pnl > 0 ? "+" : ""}{money(r.pnl, cur(r), 0)}</span><span className="k-sub-line"><Signed value={r.pnl}>{pct(r.pnl_pct)}</Signed></span></>) },
    // a price from another session (a US stock's last session, seen during India's) says which day its change is from
    // the column says whose move it is in a word (the totals above name the day), so the table still fits a laptop
    { key: "day", header: t?.session && t.session < istToday() ? "Last session" : "Today", numeric: true, cell: (r) => (r.day == null ? "–" : <><span className={tone(r.day)}>{money(r.day, cur(r), 0)}</span><span className="k-sub-line"><Signed value={r.day}>{pct(r.day_pct, 2)}</Signed></span>
      {r.session && t?.session && r.session !== t.session && <span className="k-sub-line">{fmtDate(r.session, { year: false })} session</span>}</>) },
    { key: "weight", header: "Weight", numeric: true, tight: false, cell: (r) => (r.weight == null ? "–" : `${r.weight.toFixed(1)}%`) },
    // what a broker's holdings page shows first: the quantity with its average cost and the last price under it
    { key: "qty", header: "Qty · avg → last", numeric: true, tight: false, cell: (r) => <>{qtyText(r.qty)}<span className="k-sub-line">{price(r.avg, cur(r))} → {price(r.price, cur(r))}</span></> },
    { key: "year", header: "Past year", sortable: true, narrow: false, sortValue: (r) => { const c = year(r); return c && (c[c.length - 1] / c[0] - 1) * 100; }, csvHeader: "Past year (%)", csv: (r) => { const c = year(r); return c ? Math.round((c[c.length - 1] / c[0] - 1) * 1000) / 10 : ""; },
      cell: (r) => { const c = year(r); return c ? <span className="hold-year"><Spark values={c} height={24} tone={c[c.length - 1] >= c[0] ? "up" : "down"} label={`${r.symbol}, the past year: ${pct((c[c.length - 1] / c[0] - 1) * 100)}`} /></span> : <span className="k-muted">–</span>; } },
      { key: "sector", header: "Sector", cell: (r: Row) => r.sector },
      { key: "acct", header: "Account", cell: (r: Row) => accountOf(r) },
      { key: "kind", header: "Kind", cell: (r: Row) => r.kind_label ?? "Shares" },
      { key: "trend", header: "Trend", cell: (r: Row) => <Trend f={facts?.rows[r.symbol]} /> },
      { key: "filings", header: "Filings, 3 months", cell: (r: Row) => <FilingsCell f={facts?.rows[r.symbol]} allowed={facts?.filings !== false} plan={facts?.filings_plan} /> },
      { key: "results", header: "Results meeting", cell: (r: Row) => { const f = facts?.rows[r.symbol]; return f?.results ? <a className="link" href={safeHref(f.results.url)} target="_blank" rel="noreferrer">{dateOnly(f.results.date)}</a> : <span className="k-muted">–</span>; } },
    { key: "edit", header: "", action: true, corner: true, cell: (r) => <button type="button" className="btn quiet sm" data-row-edit onClick={() => { editAt.current = rows.indexOf(r); setEdit(r); }} aria-label={`Edit ${r.symbol}`}>Edit</button> },
  ];
  const savedCols: Column<Saved>[] = [
    { key: "stock", header: "Stock", rowHeader: true, cell: (x) => <>{x.symbol}{x.exchange === "BSE" && <span className="k-note"> BSE</span>}</> },
    { key: "qty", header: "Quantity", numeric: true, cell: (x) => qtyText(x.qty) },
    { key: "avg", header: "Average price", numeric: true, cell: (x) => (x.avg == null ? "–" : price(x.avg, x.exchange === "US" ? "USD" : "INR")) },
  ];
  const unmatchedCols: Column<Unmatched & { i: number }>[] = [
    { key: "line", header: "Where", rowHeader: true, cell: (u) => fileLine(u.line) },
    { key: "text", header: "What the file says", cell: (u) => u.text || "–" },
    { key: "why", header: "Why", wrap: true, cell: (u) => <span className="k-muted">{u.reason}</span> },
  ];

  // the Zerodha chip, unless the empty state below already says Zerodha is connected and returned nothing (R35: said twice)
  const zerodhaChip = !!view?.zerodha && !(rows.length === 0 && zerodhaEmpty(view.zerodha));
  const importInfo = <>Download your holdings as Excel or CSV from {BROKERS} (usually Portfolio › Holdings › Download), then upload it here (up to {MAX_MB} MB). Any other CSV works too with columns for Symbol (or ISIN), Quantity and Average price. A connected broker is read again with a tap on its chip.</>;
  const importForm = (
    <>
        {/* R15 #4 (owner, 7 Nov: "make this whole thing small buttons and like tickers"): one row, the upload button and a chip for each
            connected broker ("● Zerodha · 13 h ago ↻", a tap reads it now, the loading bar in the chip meanwhile); wraps on a phone */}
        <div className="k-source-row" data-main-action="">
          <UploadButton label="Upload holdings file" busy={reading} accept=".csv,.xlsx,.xls,.txt,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" ariaLabel="Holdings file" onFiles={pick} />
          {zerodhaChip && view?.zerodha && (
            <SourceChip testId="zerodha-refresh" name="Zerodha" when={view.zerodha.read_at ? ago(view.zerodha.read_at) : undefined} busy={readingFrom === "zerodha"}
              onRead={() => { if (!busy) void refreshZerodha(); }} label="Read from Zerodha now"
              title={`Zerodha is connected${view.zerodha.read_at ? `, last read ${ago(view.zerodha.read_at)}` : ""}. A tap reads it now.`} />
          )}
          {(view?.brokers ?? []).map((b) => (
            <SourceChip key={b.key} testId={`${b.key}-refresh`} name={b.name} when={b.read_at ? ago(b.read_at) : undefined} off={!b.live} busy={readingFrom === b.key}
              onRead={() => { if (!busy) void refreshBroker(b); }} label={`Read from ${b.name} now`}
              title={`${b.name} is connected${b.read_at ? `, last read ${ago(b.read_at)}` : ""}${b.live ? "" : ". Its login has ended, so the next read asks you to log in again"}.`} />
          ))}
        </div>
        {pending && (<>
          <div className="k-source-row" role="group" aria-label="The file picked" data-testid="holdings-pending">
            <span className="k-small"><b>{pending.name}</b></span>
            <Seg label="What the file does" options={[{ value: "add", label: "Add to my holdings" }, { value: "replace", label: "Start again with this file" }]} value={mode} onChange={(m) => setMode(m as typeof mode)} />
            <button type="button" className="btn sm" onClick={() => void readPending()}>Read this file</button>
            <button type="button" className="btn quiet sm" onClick={() => setPending(null)}>Cancel</button>
          </div>
          {/* LIVE10B-024: what the chosen way does, before the file is read */}
          <p className="k-note" data-testid="holdings-mode-note">{mode === "add" ? "Adds this file's stocks to what you hold. If the file names a stock you already hold, you're asked before anything is added." : "Your Indian holdings become this file's stocks; US stocks stay."}</p>
        </>)}
        {zerodhaChip && <p className="k-note" data-testid="zerodha-note">Zerodha ends its login each morning, so one tap a day keeps it current; <Link to="/settings#accounts">a statement inbox in Settings</Link> does it without a tap.</p>}
        <UploadProblem problem={problem} />
        {(problem || (result && !result.saved && !result.duplicate && !result.overlap?.length)) && (
          // MONEY-6a: a refused file says what is read, not only why this one wasn't
          <p className="k-note" data-testid="holdings-format">A file of your own needs the columns <b>Symbol</b> (or ISIN), <b>Quantity</b> and <b>Average price</b>, one stock a line (e.g. INFY, 10, 1500); the names may be in any case. Files read as they are: {BROKERS}.</p>
        )}
        {!view?.zerodha && !(view?.brokers ?? []).length && (
          // the brokers named are the ones this account may log in to (LIVE1B-042: none offered where it isn't there)
          <p className="k-note" data-testid="connect-offer">Prefer not to upload each time? <Link to="/settings#accounts">{connectOffer(view)}</Link> and this stays up to date by itself.</p>
        )}
    </>
  );
  const guide = <BrokerGuide where="holdings" onUpload={() => document.querySelector<HTMLInputElement>('main input[aria-label="Holdings file"]')?.click()} />;
  // what a file held, on the page itself (Release 246): the box it was picked in shuts, and an empty account's form has gone by then
  const resultCard = result && (
      <Card label="The file you added" className="hold-result" testId="holdings-result">
          <div className="k-stack" role="status">
            <p className="k-small">
              <b>Read as {aFile(result.broker)}:</b>{" "}
              {result.duplicate ? "you added this same file before, so your holdings are unchanged. To read it again, choose Start again with this file."
                : result.overlap?.length ? `nothing added yet: you already hold ${result.overlap.join(", ")}. Adding puts this file's quantities on top of what you hold; a newer copy of the same account's file belongs in Start again with this file.`
                : result.saved ? `${result.imported} stock${result.imported === 1 ? "" : "s"} saved.${result.replaced && result.usKept > 0 ? ` Your ${result.usKept} US stock${result.usKept === 1 ? " is" : "s are"} kept: a file replaces your Indian holdings only.` : ""}`
                : "nothing matched, so your saved holdings are unchanged."}
              {result.unmatched_count > 0 && ` ${result.unmatched_count} line${result.unmatched_count === 1 ? "" : "s"} couldn't be matched (below).`}
            </p>
            {overlapFile && (result.overlap?.length ?? 0) > 0 && (
              <div className="k-source-row" data-testid="holdings-overlap">
                <button type="button" className="btn sm" disabled={busy} onClick={() => { const f = overlapFile; setOverlapFile(null); setReplacing(f); }}>Start again with this file</button>
                <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void upload(overlapFile, "add", true)}>Add these shares too</button>
              </div>
            )}
            {(result.saved_lines?.length ?? 0) > 0 && (
              <Disclosure summary={`Show the ${result.saved_lines!.length} stock${result.saved_lines!.length === 1 ? "" : "s"} saved from this file`}>
                <DataTable label="Stocks saved from this file" columns={savedCols} rows={result.saved_lines!} rowKey={(x) => `${x.exchange ?? ""}:${x.symbol}`} />
              </Disclosure>
            )}
            {result.over_limit.length > 0 && (
              <p className="k-small">{leftOutLine(planIdOf(me?.plan), me?.plan_info.name ?? "", result.limit, result.over_limit)} <PlanInline /></p>
            )}
            {result.unmatched.length > 0 && <DataTable label="Lines that couldn't be matched" columns={unmatchedCols} rows={result.unmatched.map((u, i) => ({ ...u, i }))} rowKey={(u) => String(u.i)} />}
            {result.unmatched.length > 0 && <p className="k-note">Add any of these by hand (Add a stock) with its NSE symbol or BSE code.</p>}
          </div>
      </Card>
  );
  const addForm = (
    <>
          <div className="k-source-row"><Seg label="Where it's listed" options={[{ value: "IN", label: "India (NSE/BSE)" }, { value: "US", label: "United States" }]} value={add.market}
              onChange={(m) => { setAdd({ ...add, market: m as Mkt, symbol: add.market === m ? add.symbol : "" }); if (add.market !== m) { setPicked(""); setBoxes((n) => n + 1); } }} /></div>
          <div className="hold-add"><FormGrid onSubmit={(e) => { e.preventDefault(); void addOne(); }}>
            <Field label={add.market === "IN" ? "NSE symbol or BSE code" : "US ticker"} info="Type a name or a symbol and pick from the suggestions, or type an exact symbol." error={addErr.symbol}>
              {(id, tie) => <StockPicker key={`${add.market}-${boxes}`} id={id} tie={tie} market={add.market} value={picked} placeholder={add.market === "IN" ? "Name or symbol, e.g. Reliance" : "Name or ticker, e.g. Apple"}
                onText={(text) => { setAdd((x) => ({ ...x, symbol: text })); setAddErr((x) => ({ ...x, symbol: undefined })); }}
                onPick={(s, region) => { setPicked(s); setAdd((x) => ({ ...x, symbol: s, market: region })); setAddErr((x) => ({ ...x, symbol: undefined })); }} />}
            </Field>
            {/* each number is checked as it's typed, with its limit named (lib/validate) */}
            <Field label="Quantity" inputMode="decimal" placeholder="10" value={add.qty} error={addErr.qty} rule={add.market === "US" ? "More than 0; fractions are fine" : "Whole shares, 1 or more"}
              onChange={(e) => { setAdd({ ...add, qty: e.target.value }); setAddErr((x) => ({ ...x, qty: e.target.value.trim() ? qtyProblem(e.target.value, add.market, QTY) ?? undefined : undefined })); }} />
            <Field label="Average price" optional unit={add.market === "US" ? "$" : "₹"} inputMode="decimal" placeholder={add.market === "US" ? "180" : "2,450"} value={add.avg} error={addErr.avg}
              onChange={(e) => { const v = e.target.value.replace(/,/g, ""); setAdd({ ...add, avg: v }); setAddErr((x) => ({ ...x, avg: numberProblem(v, { ...AVG, unit: add.market === "US" ? "$" : "₹" }) ?? undefined })); }} />
            <FormActions><button type="submit" className="btn" disabled={busy} aria-busy={busy || undefined}>{busy ? "Adding…" : "Add"}</button></FormActions>
          </FormGrid></div>
          {add.market === "US" && <p className="k-note">US stocks are valued in dollars, and added to your totals in rupees at the day's exchange rate. Sales of them are worked out from the trades on the <Link className="link" to="/money/us-tax">US stocks tax page</Link>, not from this list.</p>}
    </>
  );
  // what makes the gain, and all the page's words about what is left out of the totals
  const gains = gainRows(rows, rate);
  const gained = () => { if (!view || !t) return null; return (
          <BehindPart label="What made your gain">
            <div className="h-gain">
            {gainSaid(gains) && <p className="k-note">{gainSaid(gains)}</p>}
            <GainBars label="Gain by stock, most gained first" scroll={rows.length > 8 ? 420 : undefined} testId="h-gains" rows={gains.map((g) => ({ id: g.id, name: g.symbol, to: g.to, value: g.value, text: `${(g.value ?? 0) > 0 ? "+" : ""}${inr(g.value)}`, pct: g.pct == null ? undefined : pct(g.pct), why: g.why }))}
              total={t.pnl == null ? null : { text: `${t.pnl > 0 ? "+" : ""}${inr(t.pnl)}`, pct: pct(t.pnl_pct), value: t.pnl }} />
            <NoteBoxes label="What the totals leave out" cols={1} notes={[
              t.pnl_partial && <>{pnlLabel("Unrealised P&L", t.pnl_partial)}: on the {t.pnl_partial.priced} with a price; the rest are at cost.</>,
              t.no_cost && <>
                Not in these totals: {t.no_cost.symbols.join(", ")} ({t.no_cost.count === 1 ? "no buy price" : "no buy prices"}), worth {inr(t.no_cost.value)} now{view.usd_inr && rows.some((r) => isUS(r) && t.no_cost!.symbols.includes(r.symbol)) ? ` (at ${dollarRate(view.usd_inr, view.usd_inr_at)})` : ""}, except Today, which includes {t.no_cost.count === 1 ? "its" : "their"} change.
                Add {t.no_cost.count === 1 ? "its buy price" : "their buy prices"} with Edit to count {t.no_cost.count === 1 ? "it" : "them"}.</>,
              view.us && usTodayNote(markets, view.us, view.usd_inr, new Date(), false) && <span data-testid="us-today"><NoBreak text={usTodayNote(markets, view.us, view.usd_inr, new Date(), false)!} /></span>,
              t.session && (t.other_session?.length ?? 0) > 0 && <>Today is the {fmtDate(t.session, { year: false })} session. {t.other_session!.join(", ")} {t.other_session!.length === 1 ? "has" : "have"} not traded in it yet, so {t.other_session!.length === 1 ? "its" : "their"} last change is left out of Today.</>,
              view.us && view.us.count > 0 && <span aria-label="US stocks">
                {/* RC2B-045: one US stock's value, cost and gain are its row in the table below; the sentence adds the dollar totals only for two or more */}
                <b>US {view.us.count === 1 ? "stock" : `stocks (${view.us.count})`}</b>{view.us.count > 1 && <>: {usd(view.us.value)} · invested {usd(view.us.invested)}
                {view.us.pnl != null && <> · <span className={tone(view.us.pnl)}>{usd(view.us.pnl)} ({pct(view.us.pnl_pct)})</span></>}</>}
                {view.us.count > 1 ? " · " : ": "}{view.us.in_total && view.usd_inr ? `in the rupee totals above at ${dollarRate(view.usd_inr, view.usd_inr_at)}` : "not in the rupee totals above: the exchange rate isn't available right now"}
                {view.us_prices === false && " · US prices are offline right now, so these are at cost"}. Sales of US stocks come from the trades on the <Link className="link" to="/money/us-tax">US stocks tax page</Link>, not from this list.</span>]} />
            </div>
          </BehindPart>); };
  // the file itself: how many stocks, where from and when, and how old
  const file = () => { if (!view || !t) return null; return (
          <BehindPart label="Your holdings file">
            <SlimRow icon="doc" tint="blue" name={`${t.count} stock${t.count === 1 ? "" : "s"}`} testId="h-file-row" actions={<><button type="button" className="btn quiet sm" onClick={() => { setImporting(true); window.scrollTo({ top: 0 }); }}>Import again</button><button type="button" className="btn danger sm h-delete" onClick={() => setAsking(true)}><Trash size={16} />Delete my holdings</button></>}>
              {importedLine(view.sources, { source: view.source, at: view.updated_at }, (d) => fmtDate(d, { year: false, tz: IST }), sourceWords, (d) => ((daysOld(d) ?? 99) < 7 ? ago(d) : null)).replace(/^\W+/, "").replace(/^./, (c) => c.toUpperCase())}
              {(() => { const n = priceNote(view.prices, view.closes, rows, (d) => fmtDate(d, { weekday: true, year: false })); return n && ` · ${n}`; })()}
              {old && <span data-testid="holdings-old"> · {old.words} {old.days} days old: the prices are today's, the shares and quantities as imported. Import again to bring in any trades since.</span>}
            </SlimRow>
          </BehindPart>); };
  const xray = tab === "xray" && (some || (!view && !error));
  const toTab = (v: string) => { const n = new URLSearchParams(params); if (v === "xray") n.set("tab", "xray"); else n.delete("tab"); setParams(n, { replace: true }); };
  // the title row stands from the first frame: the buttons open their boxes, or with nothing held yet lead to the same forms on the page itself
  const empty = !!view && !some;
  // (a file box itself is hidden behind its button and can't take the focus: it is opened, as a press on its button would)
  const goTo = (sel: string) => { const el = document.querySelector<HTMLInputElement>(sel); (el?.closest("label") ?? el)?.scrollIntoView({ block: "center" }); if (el?.type === "file") el.click(); else el?.focus({ preventScroll: true }); };
  const importName = <span>Import<span className="pop-rest"> a file</span></span>, addName = <span>Add<span className="pop-rest"> a stock</span></span>;
  const seg = <Seg label="My Holdings view" value={xray ? "xray" : "positions"} onChange={toTab} options={[{ value: "positions", label: "Positions" }, { value: "xray", label: "X-ray", disabled: !some }]} />;
  const head = xray ? (
      <CalmHead eyebrow="Money · Portfolio" title="X-ray of your holdings" asOf={dateOnceIn(view ?? error, view?.prices_at)} asOfTz={rows.length > 0 && rows.every(isUS) ? marketTz("US") : undefined} asOfLabel={view?.us_prices_at ? "India prices as of" : "Prices as of"}
        lede="Against the index, what a few holdings carry, and how far they fell." info="Worked from your own stored holdings, trades and funds. Facts, not advice, and only you can see them." infoLabel="About the X-ray">
        {seg}
      </CalmHead>
  ) : (<>
      <CalmHead eyebrow="Money · Portfolio" title="My Holdings" label="My Holdings" asOf={dateOnceIn(view ?? error, view?.prices_at)} asOfTz={rows.length > 0 && rows.every(isUS) ? marketTz("US") : undefined}
        asOfLabel={view?.us_prices_at ? "India prices as of" : "Prices as of"}
        actions={view?.us_prices_at ? <Badge>US prices as of {asOfText(view.us_prices_at, { tz: marketTz("US") })}</Badge> : undefined}
        lede="Each stock at its latest price: the last close when the market is shut."
        info={<><p>Your broker's holdings file, valued at the latest prices: each stock's value, gain or loss, and your sector mix. Facts, not advice. Only you can see your holdings.</p><TrendWords /></>} infoLabel="About your holdings">
        {seg}
        <InboxButton box={box} open={mail} onOpen={setMail} />
        {empty ? <button type="button" className="viz-pick pop-btn" onClick={() => goTo('main input[aria-label="Holdings file"]')}><Upload size={16} />{importName}</button>
          : <PopButton label="Import from your broker" text={importName} icon={<Upload size={16} />} wide disabled={!view || !one} at={[importing, setImporting]} testId="holdings-import">
              <div className="hold-box" data-arrange="off"><CardHead title="Import from your broker" info={importInfo} />{importForm}{guide}</div></PopButton>}
        {empty ? <button type="button" className="viz-pick pop-btn" data-filled="" onClick={() => goTo("#h-add input")}><Plus size={16} />{addName}</button>
          : <PopButton label="Add a stock by hand" text={addName} icon={<Plus size={16} />} wide filled disabled={!view || !one} at={[adding, setAdding]} testId="holdings-add"><div className="hold-box" data-arrange="off"><CardHead title="Add a stock by hand" />{addForm}</div></PopButton>}
      </CalmHead>
      {mail && box && <InboxPanel box={box} set={setBox} what="holdings" />}
  </>);
  const accounts = useMemo(() => [{ value: "", label: "All" }, ...[...new Set(rows.map(accountOf))].sort().map((x) => ({ value: x, label: x }))], [rows]);
  const sectors = useMemo(() => [{ value: "", label: "All" }, ...[...new Set(rows.map((r) => r.sector))].sort().map((x) => ({ value: x, label: x }))], [rows]);
  const off = (k: (typeof HOLD_FILTERS)[number]) => () => set({ [k]: "" });
  const noFilings = facts?.filings === false;
  // a phone has two rows of controls before the picture (30 Dec 2026; there were five): the page's own buttons, then "More filters", which holds every filter, beside Picture and List
  const which = (<>
      <FindBox label="Find a holding" value={f.q} onChange={(q) => set({ q })} />
      <Pick label="Account" value={f.acct} fallback="" onChange={(acct) => set({ acct })} options={accounts} disabled={!some} />
      <Pick label="Market" value={f.mkt} fallback="" onChange={(mkt) => set({ mkt })} options={HOLD_MARKETS} disabled={!some} />
      <Pick label="Sector" value={f.sec} fallback="" onChange={(sec) => set({ sec })} options={sectors} disabled={!some} />
      <Pick label="Gain or loss" value={f.gain} fallback="" onChange={(gain) => set({ gain })} options={HOLD_GAINS} disabled={!some} custom={{ kind: "range", unit: "%", ...holdsOf(rows.map((r) => r.pnl_pct)) }} />
      <Pick label="Trend" value={f.trend} fallback="" onChange={(trend) => set({ trend })} options={HOLD_TRENDS} disabled={!some} />
  </>);
  const filters = (
    <FilterBar label="Which holdings" end={<Seg label="Show my holdings as" value={f.show} options={SHOW} onChange={(show) => set({ show })} />} onReset={() => reset([...HOLD_FILTERS])} count={narrowed ? `${left.length} of ${rows.length} holdings` : undefined} moreSet={[f.worth, f.wt, f.mv, f.kind, f.fil, f.res, ...(phone ? [f.q, f.acct, f.mkt, f.sec, f.gain, f.trend] : [])].filter(Boolean).length}
      chips={filterChips([{ label: "Account", value: f.acct, onRemove: off("acct") }, { label: "Market", value: f.mkt, options: HOLD_MARKETS, onRemove: off("mkt") }, { label: "Sector", value: f.sec, onRemove: off("sec") }, { label: "Gain or loss", value: f.gain, options: HOLD_GAINS, unit: "%", onRemove: off("gain") },
        { label: "Trend", value: f.trend, options: HOLD_TRENDS, onRemove: off("trend") }, { label: "Holding", value: f.q, onRemove: off("q") }, { label: "Worth", value: f.worth, options: HOLD_WORTH, unit: "₹", onRemove: off("worth") }, { label: "Weight", value: f.wt, options: HOLD_WEIGHTS, unit: "%", onRemove: off("wt") },
        { label: "Last session", value: f.mv, options: HOLD_MOVES, unit: "%", onRemove: off("mv") }, { label: "Kind", value: f.kind, options: HOLD_KINDS, onRemove: off("kind") }, { label: "Filings", value: f.fil, options: HOLD_FILINGS, onRemove: off("fil") }, { label: "Results meeting", value: f.res, options: HOLD_RESULTS, unit: "days", onRemove: off("res") }])}
      more={[...(phone ? [{ name: "Which ones", children: which }] : []), { name: "Its size", children: <><Pick label="Worth" value={f.worth} fallback="" onChange={(worth) => set({ worth })} options={HOLD_WORTH} custom={{ kind: "range", unit: "₹", ...holdsOf(rows.map((r) => worthOf(r, rate))) }} />
          <Pick label="Weight" value={f.wt} fallback="" onChange={(wt) => set({ wt })} options={HOLD_WEIGHTS} custom={{ kind: "range", unit: "%", ...holdsOf(rows.map((r) => r.weight)) }} />
          <Pick label="Kind" value={f.kind} fallback="" onChange={(kind) => set({ kind })} options={HOLD_KINDS} /></> },
        { name: "What has happened", children: <><Pick label="Last session" value={f.mv} fallback="" onChange={(mv) => set({ mv })} options={HOLD_MOVES} custom={{ kind: "range", unit: "%", ...holdsOf(rows.map((r) => r.day_pct)) }} />
          <Pick label="Filings" value={f.fil} fallback="" disabled={noFilings} onChange={(fil) => set({ fil })} options={HOLD_FILINGS} />
          <Pick label="Results meeting" value={f.res} fallback="" disabled={noFilings} onChange={(res) => set({ res })} options={HOLD_RESULTS} custom={{ kind: "days", unit: "days", min: 1, max: 365 }} />
          {noFilings && <PlanNote>Each holding's red flags, recent filings and results date are on the {facts!.filings_plan} plan, with red flags across your watchlist.</PlanNote>}</> }]}>{phone ? null : which}</FilterBar>
  );
  const list = f.show === "list";
  const old = view && t && oldPart(view.sources, view.updated_at, t.count, (d) => daysOld(d), HOLDINGS_OLD_DAYS);
  const said = t && { value: t.value, invested: t.invested, pnl: t.pnl, pnl_pct: t.pnl_pct, day: t.day, day_pct: t.day_pct, dayName: dayLabel(t.session, istToday(), (d) => fmtDate(d, { weekday: true, year: false })),
    pnlNote: t.pnl != null && t.pnl_partial ? `On the ${t.pnl_partial.priced} of ${t.pnl_partial.lines} with a price; the rest are at cost.` : null };
  const nothing = <EmptyState title="No holding matches these filters" action={{ label: "Clear filters", onClick: () => reset([...HOLD_FILTERS]) }}>Try a wider range, or another word.</EmptyState>;
  const allFilings: HeldFiling[] = withFilings.flatMap((r) => facts!.rows[r.symbol].recent.map((x) => ({ symbol: r.symbol, at: x.at, label: x.label, severity: x.severity, subject: x.subject, url: x.url }))).sort((a, b) => b.at.localeCompare(a.at));
  const gainCols: Column<GainRow>[] = [{ key: "s", header: "Stock", cell: (g) => g.symbol }, { key: "g", header: "Unrealised P&L (₹)", cell: (g) => g.value, csv: (g) => g.value ?? "" }, { key: "p", header: "Unrealised P&L (%)", cell: (g) => g.pct, csv: (g) => g.pct ?? "" }, { key: "w", header: "Note", cell: (g) => g.why, csv: (g) => g.why ?? "" }];
  const filingCols: Column<HeldFiling>[] = [{ key: "s", header: "Stock", cell: (x) => x.symbol }, { key: "d", header: "Date", cell: (x) => dateOnly(x.at), csv: (x) => x.at }, { key: "l", header: "Kind", cell: (x) => x.label }, { key: "t", header: "Subject", cell: (x) => x.subject }, { key: "u", header: "Link", cell: (x) => x.url, csv: (x) => x.url ?? "" }];
  const share = view?.allocation ?? [], shareCols: Column<(typeof share)[number]>[] = [{ key: "s", header: "Sector", cell: (a) => a.sector }, { key: "n", header: "Holdings", cell: (a) => a.count, csv: (a) => a.count }, { key: "v", header: "Value (₹)", cell: (a) => inr(a.value), csv: (a) => a.value }, { key: "p", header: "Share (%)", cell: (a) => a.pct, csv: (a) => a.pct }];
  const totalCols: Column<NonNullable<typeof t>>[] = [["Current value (₹)", "value"], ["Invested (₹)", "invested"], ["Unrealised P&L (₹)", "pnl"], ["Unrealised P&L (%)", "pnl_pct"], ["Last session (₹)", "day"], ["Last session (%)", "day_pct"]].map(([header, k]) => ({ key: k, header, cell: (x) => x[k as "value"], csv: (x) => x[k as "value"] }));
  const income = actions.data ? [...actions.data.ahead.map((d) => ({ ...d, when: "ahead" })), ...actions.data.received.map((d) => ({ ...d, when: "last 12 months" }))] : [];
  const incomeCols: Column<(typeof income)[number]>[] = [["Stock", "symbol"], ["Dividend", "label"], ["Ex-date", "ex_date"], ["When", "when"], ["A share (₹)", "amount"], ["Shares", "qty"], ["Amount (₹)", "total"]].map(([header, k]) => ({ key: k, header, cell: (x) => x[k as "label"], csv: (x) => x[k as "label"] }));
  const ready = !!view && !!t && some && actionsReady;
  return (
    <div className="k-page">
      {head}
      {xray && !view ? <Card className="viz-card"><div className="viz-part"><PictureWait high={1060} label="Opening the X-ray" /></div></Card> : xray ? <Suspense fallback={<Card className="viz-card"><div className="viz-part"><PictureWait high={1060} label="Opening the X-ray" /></div></Card>}><XrayTab rows={rows} onReport={saveReport} /></Suspense> : (<>
      {!empty && !error && filters}
      {resultCard}

      {empty && (<>
        <Card id="h-import"><CardHead title="Import from your broker" info={importInfo} />{importForm}</Card>
        {guide}
        {zerodhaEmpty(view!.zerodha) ? (
        // Zerodha was asked and had nothing: say so, instead of "connect Zerodha" to someone who has (R7M-009)
        <EmptyState title={zerodhaEmpty(view!.zerodha) ?? "Zerodha is connected; it returned 0 holdings"}>
          If you hold shares at Zerodha, check that the right account is connected in <Link className="link" to="/settings#accounts">Settings</Link>. You can also upload your broker's holdings file above, or add stocks one at a time below. The tax report doesn't use this connection; it is built from the statements you upload there.
        </EmptyState>
      ) : (
        <EmptyState title="No holdings yet">Upload your broker's holdings file above, or add stocks one at a time below. Their value against what you paid, your sectors, dividends and filings are then drawn here.</EmptyState>
      )}
        <Card id="h-add"><CardHead title="Add a stock by hand" />{addForm}</Card>
      </>)}
      {!view && error && <ErrorState title="Your holdings couldn't be read" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>}
      {!ready && !empty && !error && <Card key="wait" className="viz-card"><div className="viz-part"><PictureWait high={phone ? 1500 : 1020} label="Opening your holdings" /></div></Card>}

      {ready && said && (<>
        <HoldingsNotices {...actions} />
        {list ? (
          <Card id="h-positions" label="Positions" testId="holdings-list">
            <CardHead title="Positions" actions={<div className="viz-controls">
              {!facts && <span className="k-note">Checking each stock's trend and filings…</span>}
              {/* LIVE8B-008: the count against the plan's limit where it bites (at 80% of it or more) */}
              {view!.limit > 0 && rows.length >= Math.ceil(view!.limit * 0.8) && <span className="k-note" data-testid="holdings-count">{rows.length} of {view!.limit} kept</span>}
              <ColumnPick all={cols} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />
              <CsvButton name="holdings positions" label="Positions" columns={shownColumns(cols, f.cols, EXTRA)} rows={left} /></div>} />
            {left.length ? <DataTable label="Positions" columns={phone ? phoneCols(shownColumns(cols, f.cols, EXTRA)) : shownColumns(cols, f.cols, EXTRA)} rows={left} rowKey={(r) => `${r.exchange}:${r.symbol}`} stack tap /> : nothing}
            {facts && facts.count > facts.checked && <p className="k-note">Trend and filings are shown for the {facts.checked} largest positions.</p>}
            {/* the words Plans uses for the filings feature (DP2-009) */}
            {facts && !facts.filings && <PlanNote>Each holding's red flags, recent filings and results date are on the {facts.filings_plan} plan, with red flags across your watchlist.</PlanNote>}
          </Card>
        ) : left.length ? (
          <HoldingsPicture rows={left} narrowed={narrowed} said={said} session={t!.session} rate={rate} history={history} failed={noDays} view={f} set={set} phone={phone}
            notes={<>
              {old && <p className="k-note" data-testid="holdings-old">{old.words} {old.days} days old: the prices are today's, the shares and quantities as imported. Import again to bring in any trades since.</p>}
              {!!history?.parted?.length && <p className="k-note" data-testid="holdings-parted">{history.parted.map((p) => `${p.symbol} split off a business on ${fmtDate(p.ex_date)}`).join("; ")}. The line's earlier prices are set level with the first price after it. The buy price stays as you paid it, so a gain or loss here leaves out the new company's shares until you add them.</p>}
              {t!.no_cost && <p className="k-note" data-testid="holdings-nocost">{t!.no_cost.count} with no buy price {t!.no_cost.count === 1 ? "isn't" : "aren't"} counted, worth {inr(t!.no_cost.value)} now.</p>}
            </>} />
        ) : <Card className="viz-card"><div className="viz-part">{nothing}</div></Card>}
        <Behind page="holdings" rows={[
          { id: "h-summary", open: "main", name: "What made your gain", count: t!.count, what: "each stock's gain or loss, and what is left out of the totals", csv: { name: "holdings gains", columns: gainCols, rows: gains }, body: gained },
          { id: "h-sectors", open: "side", name: "By sector", count: share.length, what: "each sector's value, share and holdings", csv: { name: "holdings by sector", columns: shareCols, rows: share }, body: () => (
            <BehindPart label="By sector" tools={share.length > 1 && <Pick label="Sort" testId="h-sector-sort" value={secBy} fallback="" onChange={setSecBy} options={[{ value: "", label: "Largest first" }, ...SECTOR_WAYS.map(({ value, label }) => ({ value, label }))]} />}>
              {/* a fund's line is what it holds (DG-003), so a count is of holdings, not "stocks"; a line with no price is at cost */}
              <Rows label="Holdings by sector" scroll={share.length > 8 ? 640 : undefined} testId="h-sector-rows">{sortRows(share, SECTOR_WAYS, secBy).map((a) => { const i = share.indexOf(a), held = rows.filter((r) => r.sector === a.sector).map((r) => r.symbol); return (
                <BoxRow key={a.sector} name={share.length > 1 ? <Link className="h-sec" to={`?sec=${encodeURIComponent(a.sector)}`}>{a.sector}</Link> : a.sector} value={inr(a.value)} under={a.pct == null ? undefined : `${a.pct}%`} below={<SplitBar thin label={a.sector} of={share.reduce((x, y) => x + y.value, 0)} parts={[{ id: a.sector, name: a.sector, value: a.value, tint: i < PARTS.length ? PARTS[i] : "grey" }]} />}>{held.length ? heldLine(held, 8, true) : `${a.count} holding${a.count === 1 ? "" : "s"}`}</BoxRow>); })}</Rows>
              <p className="k-note">Share of the current value{rows.some((r) => r.value == null) ? " (at cost where there's no price)" : ""}, by the exchange's sector for each company and by what each fund holds.</p>
            </BehindPart>) },
          dividendLines(actions.data) > 0 && { id: "holdings-dividends", open: "wide", name: "Dividends", count: dividendLines(actions.data), what: `${inr(actions.data!.ahead_total)} announced, ${inr(actions.data!.received_total)} in the last 12 months (estimated)`, csv: { name: "holdings dividends", columns: incomeCols, rows: income },
            body: () => <BehindPart label="Dividends"><HoldingsDividends data={actions.data!} /></BehindPart> },
          withFilings.length > 0 && { id: "h-filings", open: "wide", scrolls: true, name: "Recent filings", count: allFilings.length, what: `from the companies' own exchange filings, for ${withFilings.length} stock${withFilings.length === 1 ? "" : "s"}`, csv: { name: "holdings filings", columns: filingCols, rows: allFilings },
            body: () => <BehindPart label="Recent filings"><HoldingsFilings filings={allFilings} flags={withFilings.map((r) => ({ symbol: r.symbol, flags: facts!.rows[r.symbol].flags })).filter((x) => x.flags.length > 0)} /></BehindPart> },
          { id: "h-file", open: "wide", name: "Your holdings file", what: "where it came from, when, and how to bring it again or delete it", csv: { name: "holdings totals", label: "The totals", columns: totalCols, rows: [t!] }, body: file },
          { id: "h-made", name: "How these figures are made, and kept", what: "the days drawn, the prices, and who sees them", body: () => (
            <HowMade>
              <p>Your holdings are stored with your account only, used only for your own pages and emails (such as X-ray, Net worth and the My Stocks newsletter), and never shared. Values use the latest prices; P&amp;L is before charges and taxes. Nothing here is investment advice.</p>
              <p>The line through the past is worked from each stock's daily closes{history?.days.length ? ` since ${fmtDate(history.days[0])}` : ""}. A holdings file says what you hold and what it cost, not when you bought it, so a stock is drawn at today's shares and cost on every day, unless the trades you uploaded for <Link className="link" to="/tax-report">Capital gains tax</Link> add up to exactly what you hold: then its shares and cost step on the days of those trades.</p>
              <p>"Over the period" and "Worst fall" leave aside money put in or taken out. The index line puts the same money in the index: what your holdings were worth on the first day drawn, and each rupee put in or taken out since. US stocks are in rupees at today's rate on every day. On a phone the smallest blocks are drawn a little larger than their share, so that each can be pressed.</p>
              {(history?.left_out.length ?? 0) > 0 && <p>Not in the line: {history!.left_out.join(", ")}, with no buy price or no past prices.</p>}
            </HowMade>) },
        ]} />
      </>)}
      </>)}

      {edit && (
        <EditHolding row={edit} busy={busy} onClose={() => setEdit(null)} fallback={() => afterRemove(editAt.current)}
          onSave={async (q, a) => {
            const bad: { f?: { qty?: string; avg?: string } } = {};      // a limit the server holds, said under the box in the dialog (LIVE1B-003)
            if (await save([editChange(edit, q, a)], `${edit.symbol} updated.`, undefined, (f) => { bad.f = f; })) setEdit(null);
            return bad.f;
          }}
          onRemove={async () => { if (await save([{ op: "remove", symbol: edit.symbol, market: edit.market ?? "IN" }], `${edit.symbol} removed.`)) setEdit(null); }} />
      )}
      {replacing && (() => {
        const held = rows.filter((r) => !isUS(r)).length, us = rows.length - held;
        return <ConfirmDialog title="Start again with this file?" confirmLabel="Replace my holdings" onClose={() => setReplacing(null)}
          onConfirm={() => { const f = replacing; setReplacing(null); void upload(f, "replace"); }}>
          This replaces your {held}{us ? " Indian" : ""} holding{held === 1 ? "" : "s"} with the stocks in {replacing.name}.{us ? ` Your ${us} US stock${us === 1 ? " is" : "s are"} kept.` : ""} To keep them and add this file's stocks, choose Add to my holdings.
        </ConfirmDialog>;
      })()}
      {asking && <ConfirmDialog title="Delete my holdings?" confirmLabel="Delete my holdings" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>Every saved position is removed from StratLab. Your broker account isn't touched.</ConfirmDialog>}
    </div>
  );
}

/** Where focus goes once a removed row's dialog closes: the next row's Edit button (the last one if it was last; on a phone its row's own button), else the
 * Positions heading, else the page's heading. */
function afterRemove(at: number): HTMLElement | null {
  const edits = document.querySelectorAll<HTMLElement>("[data-row-edit]");
  if (edits.length) {
    const next = edits[Math.min(at, edits.length - 1)];        // on a phone it is inside a shut row: the row's own button, which opens it
    return next.checkVisibility?.() === false ? next.closest("tr")?.querySelector<HTMLElement>(".k-tap-btn") ?? next : next;
  }
  const h = document.querySelector<HTMLElement>('section[aria-label="Positions"] h2') ?? document.querySelector<HTMLElement>("main h1");
  h?.setAttribute("tabindex", "-1");
  return h;
}

function EditHolding({ row, busy, onClose, onSave, onRemove, fallback }: {
  row: Row; busy: boolean; onClose: () => void; onSave: (qty: number, avg: number | null) => Promise<{ qty?: string; avg?: string } | void>; onRemove: () => void; fallback: () => HTMLElement | null;
}) {
  const [q, setQ] = useState(String(row.qty));
  const [a, setA] = useState(row.avg == null ? "" : String(row.avg));
  const [srv, setSrv] = useState<{ qty?: string; avg?: string }>({});
  // LIVE1B-048: a position and its average price are gone with one click beside Save, so Remove asks first
  const [asking, setAsking] = useState(false);
  const qn = Number(q.replace(/,/g, "")), an = a.trim() ? Number(a) : null;
  const qErr = qtyProblem(q, row.market ?? "IN", QTY, row.qty) ?? srv.qty, aErr = numberProblem(a, { ...AVG, unit: row.market === "US" ? "$" : "₹" }) ?? srv.avg;
  const ok = !qErr && !aErr;
  return (
    <Modal title={`Edit ${row.symbol}`} onClose={onClose} fallback={fallback}>
      <FormGrid onSubmit={(e) => { e.preventDefault(); if (ok && !busy) void onSave(qn, an).then((bad) => setSrv(bad ?? {})); }}>
        <Field label="Quantity" inputMode="decimal" value={q} error={qErr} onChange={(e) => { setQ(e.target.value); setSrv((x) => ({ ...x, qty: undefined })); }} />
        <Field label="Average price" optional unit={row.market === "US" ? "$" : "₹"} inputMode="decimal" value={a} error={aErr} onChange={(e) => { setA(e.target.value.replace(/,/g, "")); setSrv((x) => ({ ...x, avg: undefined })); }} />
        {row.via && <p className="k-note" data-testid="synced-note">{syncedNote(row.via)}</p>}
        {asking ? (
          <div className="k-stack" role="group" aria-label={`Remove ${row.symbol}`}>
            <p className="k-small">Remove {row.symbol} from your holdings? Its quantity and average price are deleted from StratLab. Your broker account isn't touched.</p>
            <FormActions>
              <button type="button" className="btn danger" disabled={busy} onClick={onRemove}><Trash size={16} />Yes, remove {row.symbol}</button>
              <button type="button" className="btn quiet" disabled={busy} onClick={() => setAsking(false)}>Keep it</button>
            </FormActions>
          </div>
        ) : (
          <FormActions>
            <button type="submit" className="btn" disabled={busy || !ok} aria-busy={busy || undefined}>Save</button>
            <button type="button" className="btn danger sm" disabled={busy} onClick={() => setAsking(true)}><Trash size={16} />Remove from holdings</button>
          </FormActions>
        )}
      </FormGrid>
    </Modal>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function HoldingsPage() {
  return <MemberScope family><HoldingsPageInner /></MemberScope>;
}
