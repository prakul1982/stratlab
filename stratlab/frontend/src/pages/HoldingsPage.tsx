import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, dataUrl, type ApiError } from "../lib/api";
import { numberProblem, problems, qtyProblem, type Limits } from "../lib/validate";
import { useApp } from "../lib/app";
import { useMarketRefresh } from "../lib/marketLive";
import { usTodayNote } from "../lib/marketHours";
import { aFile, ago, asOf as asOfText, dateOnly, daysOld, fmtDate, HOLDINGS_OLD_DAYS, inr, IST, istToday, marketTz, money, pct, price, qty as qtyText, safeHref, signTone, sourceWords, dateOnceIn } from "../lib/format";
import { Modal } from "../components/ui";
import { NoBreak } from "../components/NoBreak";
import { Trash } from "../components/Icons";
import { track } from "../lib/analytics";
import { HoldingsActionsPanel } from "../components/HoldingsActions";
import { SurvBadges } from "../components/Surveillance";
import { EtfGapBadge } from "../components/EtfGap";
import { useMoreColumns } from "../components/MoreColumns";
import { Badge, CardNote, Card, CardHead, CsvButton, ConfirmDialog, DataTable, Delta, Disclosure, EmptyState, ErrorState, Field, FigureTable, FormActions, FormGrid, PageHeader, PageNav, PlanNote, Seg, ShareTable, Signed, Skeleton, StockPicker, UploadButton, type Column, UploadProblem, usePhone, useUploadProblem } from "../components/kit";
import { PlanInline } from "../components/PlanInterest";
import { zerodhaEmpty, type ZerodhaRead } from "../lib/zerodha";
import { orList } from "../lib/brokers";
import { BrokerGuide } from "../components/BrokerGuide";
import { SourceChip } from "../components/kit/SourceChip";
import { dayLabel, dollarRate, editChange, importedLine, oldPart, pnlLabel, priceNote, syncedNote, type Change, type Closes, type HoldingSource, type Mkt } from "../lib/holdingsEdit";
import { MemberScope } from "../components/MemberScope";

/* /holdings: the stocks you hold, valued at today's prices: each one's value, gain or loss, trend and filings, the sector
 * mix, dividends and corporate actions, from a broker file or typed in. Facts, not advice. Built from the kit
 * (components/kit), amounts from lib/format. */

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

function HoldingsPageInner() {
  const phone = usePhone();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "xray" ? "xray" : "positions";
  const { fail, notify, markets } = useApp();
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [facts, setFacts] = useState<FactsReply | null>(null);
  const more = useMoreColumns("holdings", 4);     // sector, trend, filings and results: one click away, so the table fits a laptop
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
  // the dividends card arrives a moment after the holdings: the cards below it wait for it (a few seconds at most), so
  // it doesn't push them down the screen as it lands
  const [actionsReady, setActionsReady] = useState(false);
  useEffect(() => {
    if (!view || actionsReady) return;
    if (!view.rows.length) { setActionsReady(true); return; }      // nothing held: no dividends card to wait for, now or after an add
    const t = window.setTimeout(() => setActionsReady(true), 3000);
    return () => window.clearTimeout(t);
  }, [view, actionsReady]);
  const readSeq = useRef(0);                       // one more with every full reading, so a price update begun before it is dropped
  const put = useCallback((v: View) => { readSeq.current++; setView(v); }, []);
  const show = useCallback((v: View) => { put(v); loadFacts(v); setActionsAt((n) => n + 1); }, [put, loadFacts]);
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

  const rows = view?.rows ?? [];
  const t = view?.totals;
  const withFilings = facts ? rows.filter((r) => (facts.rows[r.symbol]?.recent.length ?? 0) > 0) : [];

  const cols: Column<Row>[] = [
    { key: "stock", header: "Stock", rowHeader: true, cell: (r) => (
      <>
        {r.kind && r.kind !== "stock" ? <b>{r.symbol}</b> : <Link className="link" to={`/research/${isUS(r) ? "US" : "IN"}/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>}
        {r.exchange === "BSE" && <span className="k-note"> BSE</span>}{isUS(r) && <span className="k-note"> US</span>}
        {r.kind_label && <> <span className={`badge kind-${r.kind}`} title="Instrument type">{r.kind_label}</span></>}
        <div className="k-note k-clip">{r.name}</div>
        {!isUS(r) && (!r.kind || r.kind === "stock") && <SurvBadges region="IN" symbol={r.symbol} />}{!isUS(r) && r.kind === "etf" && <EtfGapBadge symbol={r.symbol} price={r.price} day={r.session} />}
      </>) },
    { key: "value", header: "Value", numeric: true, cell: (r) => money(r.value ?? r.invested, cur(r), 0) },
    // a missing figure says why, so a dash is never a puzzle (R1-053)
    { key: "pnl", header: "Unrealised P&L", numeric: true, cell: (r) => (r.pnl == null
      ? <>–<span className="k-sub-line">{r.price == null ? "no price yet" : "no average price"}</span></>
      : <><span className={tone(r.pnl)}>{money(r.pnl, cur(r), 0)}</span><span className="k-sub-line"><Signed value={r.pnl}>{pct(r.pnl_pct)}</Signed></span></>) },
    // a price from another session (a US stock's last session, seen during India's) says which day its change is from
    // the column says whose move it is in a word (the totals above name the day), so the table still fits a laptop
    { key: "day", header: t?.session && t.session < istToday() ? "Last session" : "Today", numeric: true, cell: (r) => (r.day == null ? "–" : <><span className={tone(r.day)}>{money(r.day, cur(r), 0)}</span><span className="k-sub-line"><Signed value={r.day}>{pct(r.day_pct, 2)}</Signed></span>
      {r.session && t?.session && r.session !== t.session && <span className="k-sub-line">{fmtDate(r.session, { year: false })} session</span>}</>) },
    { key: "weight", header: "Weight", numeric: true, cell: (r) => (r.weight == null ? "–" : `${r.weight.toFixed(1)}%`) },
    // what a broker's holdings page shows first: the quantity with its average cost and the last price under it
    { key: "qty", header: "Qty · avg → last", numeric: true, cell: (r) => <>{qtyText(r.qty)}<span className="k-sub-line">{price(r.avg, cur(r))} → {price(r.price, cur(r))}</span></> },
    ...(more.on ? [
      { key: "sector", header: "Sector", cell: (r: Row) => r.sector },
      { key: "trend", header: "Trend", cell: (r: Row) => <Trend f={facts?.rows[r.symbol]} /> },
      { key: "filings", header: "Filings, 3 months", cell: (r: Row) => <FilingsCell f={facts?.rows[r.symbol]} allowed={facts?.filings !== false} plan={facts?.filings_plan} /> },
      { key: "results", header: "Results meeting", cell: (r: Row) => { const f = facts?.rows[r.symbol]; return f?.results ? <a className="link" href={safeHref(f.results.url)} target="_blank" rel="noreferrer">{dateOnly(f.results.date)}</a> : <span className="k-muted">–</span>; } },
    ] : []),
    { key: "edit", header: "", action: true, corner: true, cell: (r) => <button type="button" className="btn quiet sm" data-row-edit onClick={() => { editAt.current = rows.indexOf(r); setEdit(r); }} aria-label={`Edit ${r.symbol}`}>Edit</button> },
  ];
  const savedCols: Column<Saved>[] = [
    { key: "stock", header: "Stock", rowHeader: true, cell: (x) => <>{x.symbol}{x.exchange === "BSE" && <span className="k-note"> BSE</span>}</> },
    { key: "qty", header: "Quantity", numeric: true, cell: (x) => qtyText(x.qty) },
    { key: "avg", header: "Average price", numeric: true, cell: (x) => (x.avg == null ? "–" : price(x.avg, x.exchange === "US" ? "USD" : "INR")) },
  ];
  const unmatchedCols: Column<Unmatched & { i: number }>[] = [
    { key: "line", header: "Line", rowHeader: true, cell: (u) => u.line ?? "–" },
    { key: "text", header: "What the file says", cell: (u) => u.text || "–" },
    { key: "why", header: "Why", wrap: true, cell: (u) => <span className="k-muted">{u.reason}</span> },
  ];

  // the Zerodha chip, unless the empty state below already says Zerodha is connected and returned nothing (R35: said twice)
  const zerodhaChip = !!view?.zerodha && !(rows.length === 0 && zerodhaEmpty(view.zerodha));
  const importPart = (
    <>
      <Card id="h-import">
        <CardHead title="Import from your broker" info={<>Download your holdings as Excel or CSV from {BROKERS} (usually Portfolio › Holdings › Download), then upload it here (up to {MAX_MB} MB). Any other CSV works too with columns for Symbol (or ISIN), Quantity and Average price. A connected broker is read again with a tap on its chip.</>} />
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
        {result && (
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
              <p className="k-small">Your plan keeps {result.limit} stocks, so {result.over_limit.length} were left out: {result.over_limit.join(", ")}. <PlanInline /></p>
            )}
            {result.unmatched.length > 0 && <DataTable label="Lines that couldn't be matched" columns={unmatchedCols} rows={result.unmatched.map((u, i) => ({ ...u, i }))} rowKey={(u) => String(u.i)} />}
            {result.unmatched.length > 0 && <p className="k-note">Add any of these by hand below with its NSE symbol or BSE code.</p>}
          </div>
        )}
      </Card>

      <BrokerGuide where="holdings" onUpload={() => document.querySelector<HTMLInputElement>('main input[aria-label="Holdings file"]')?.click()} />

    </>
  );
  const head = (
      <PageHeader eyebrow="Money · Portfolio" title="My Holdings" asOf={dateOnceIn(view ?? error, view?.prices_at)} asOfTz={rows.length > 0 && rows.every(isUS) ? marketTz("US") : undefined}
        asOfLabel={view?.us_prices_at ? "India prices as of" : "Prices as of"}
        actions={view?.us_prices_at ? <Badge>US prices as of {asOfText(view.us_prices_at, { tz: marketTz("US") })}</Badge> : undefined}
        lede="Your broker's holdings file, valued at the latest prices (the last close when the market is shut): each stock's value, gain or loss, and your sector mix."
        info="Facts, not advice. Only you can see your holdings." infoLabel="About your holdings" />
  );
  const tabs = view && rows.length > 0 && (
    <Seg label="My Holdings view" value={tab} onChange={(v) => { const n = new URLSearchParams(params); if (v === "xray") n.set("tab", "xray"); else n.delete("tab"); setParams(n, { replace: true }); }}
      options={[{ value: "positions", label: "Positions" }, { value: "xray", label: "X-ray" }]} />
  );
  if (tab === "xray" && view && rows.length > 0) return (
    <div className="k-page">
      {head}
      {tabs}
      <Suspense fallback={<Card><Skeleton label="Opening the X-ray" /></Card>}><XrayTab /></Suspense>
    </div>
  );
  return (
    <div className="k-page">
      {head}
      {tabs}

      {/* LIVE7B-013: someone with holdings sees their own figures first; the import and the broker guide (about 420px) come after them.
          With none yet, the import is the page's first card. Placed once the holdings are read, so it never jumps from top to bottom */}
      {view && rows.length === 0 && importPart}
      {!view && (error
        ? <ErrorState title="Your holdings couldn't be read" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>
        : <Card><Skeleton label="Opening your holdings" /></Card>)}
      {view && rows.length === 0 && (zerodhaEmpty(view.zerodha) ? (
        // Zerodha was asked and had nothing: say so, instead of "connect Zerodha" to someone who has (R7M-009)
        <EmptyState title={zerodhaEmpty(view.zerodha) ?? "Zerodha is connected; it returned 0 holdings"}>
          If you hold shares at Zerodha, check that the right account is connected in <Link className="link" to="/settings#accounts">Settings</Link>. You can also upload your broker's holdings file above, or add stocks one at a time below. The tax report doesn't use this connection; it is built from the statements you upload there.
        </EmptyState>
      ) : (
        <EmptyState title="No holdings yet">Upload your broker's holdings file above, or add stocks one at a time below.</EmptyState>
      ))}

      {view && t && rows.length > 0 && (
        <>
          <PageNav items={[{ id: "h-summary", label: "Where you stand" }, { id: "h-positions", label: "Positions" }, { id: "h-import", label: "Import a file" }, { id: "h-add", label: "Add a stock" }, ...(withFilings.length > 0 ? [{ id: "h-filings", label: "Filings" }] : [])]} />
          <Card id="h-summary">
            <CardHead title="Where your stocks stand" />
            {/* TABLE-SWEEP: the totals as a table (the figure, the amount and its change), not four tiles.
                Owner (18 Nov, "what ui is this"): on a laptop the four totals are one row across the card, each amount under its own
                heading with its change under it, and the notes under the table; the half-width table with an empty half beside it is gone.
                A phone keeps the stacked table (four columns do not fit 390 px). */}
            {(() => {
              const figs = [
                { key: "value", label: "Current value", value: inr(t.value) },
                { key: "invested", label: "Invested", value: inr(t.invested) },
                { key: "pnl", label: pnlLabel("Unrealised P&L", t.pnl_partial), value: t.pnl == null ? "–" : inr(t.pnl), tone: signTone(t.pnl),
                  note: t.pnl == null ? undefined : <><Delta value={t.pnl}>{pct(t.pnl_pct)}</Delta>{t.pnl_partial ? ` on the ${t.pnl_partial.priced} with a price; the rest are at cost` : ""}</> },
                { key: "day", label: dayLabel(t.session, istToday(), (d) => fmtDate(d, { weekday: true, year: false })), value: t.day == null ? "–" : inr(t.day), tone: signTone(t.day),
                  note: t.day == null ? undefined : <Delta value={t.day}>{pct(t.day_pct, 2)}</Delta> },
              ];
              const notes = (
            <div className="h-sum-notes">
            <p className="k-note">
              {/* "imported from … on 25 Oct": a login's holdings are as of when they were read, not a live connection (LIVE9B-021) */}
              {/* LIVE10B-026: each source once, with one date of its own (the day in India's time; "(3 h ago)" only while it is recent) */}
              {t.count} stock{t.count === 1 ? "" : "s"}{importedLine(view.sources, { source: view.source, at: view.updated_at }, (d) => fmtDate(d, { year: false, tz: IST }), sourceWords,
                (d) => ((daysOld(d) ?? 99) < 7 ? ago(d) : null))}
              {(() => { const n = priceNote(view.prices, view.closes, rows, (d) => fmtDate(d, { weekday: true, year: false })); return n && ` · ${n}`; })()}
            </p>
            {(() => {
              const old = oldPart(view.sources, view.updated_at, t.count, (d) => daysOld(d), HOLDINGS_OLD_DAYS);
              return old && <p className="k-note" data-testid="holdings-old">{old.words} {old.days} days old: the prices are today's, the shares and quantities as imported. Import again to bring in any trades since.</p>;
            })()}
            {t.no_cost && (
              <p className="k-note">
                Not in these totals: {t.no_cost.symbols.join(", ")} ({t.no_cost.count === 1 ? "no buy price" : "no buy prices"}), worth {inr(t.no_cost.value)} now{view.usd_inr && rows.some((r) => isUS(r) && t.no_cost!.symbols.includes(r.symbol)) ? ` (at ${dollarRate(view.usd_inr, view.usd_inr_at)})` : ""}, except Today, which includes {t.no_cost.count === 1 ? "its" : "their"} change.
                Add {t.no_cost.count === 1 ? "its buy price" : "their buy prices"} with Edit to count {t.no_cost.count === 1 ? "it" : "them"}.
              </p>
            )}
            {view.us && usTodayNote(markets, view.us, view.usd_inr, new Date(), false) && <p className="k-note" data-testid="us-today"><NoBreak text={usTodayNote(markets, view.us, view.usd_inr, new Date(), false)!} /></p>}
            {t.session && (t.other_session?.length ?? 0) > 0 && (
              <p className="k-note">Today is the {fmtDate(t.session, { year: false })} session. {t.other_session!.join(", ")} {t.other_session!.length === 1 ? "has" : "have"} not traded in it yet, so {t.other_session!.length === 1 ? "its" : "their"} last change is left out of Today.</p>
            )}
            {view.us && view.us.count > 0 && (
              <p className="k-small" aria-label="US stocks">
                {/* RC2B-045: one US stock's value, cost and gain are its row in the table below; the sentence adds the dollar totals only for two or more */}
                <b>US {view.us.count === 1 ? "stock" : `stocks (${view.us.count})`}</b>{view.us.count > 1 && <>: {usd(view.us.value)} · invested {usd(view.us.invested)}
                {view.us.pnl != null && <> · <span className={tone(view.us.pnl)}>{usd(view.us.pnl)} ({pct(view.us.pnl_pct)})</span></>}</>}
                <span className="k-note">{view.us.count > 1 ? " · " : ": "}{view.us.in_total && view.usd_inr ? `in the rupee totals above at ${dollarRate(view.usd_inr, view.usd_inr_at)}` : "not in the rupee totals above: the exchange rate isn't available right now"}
                  {view.us_prices === false && " · US prices are offline right now, so these are at cost"}. Sales of US stocks come from the trades on the <Link className="link" to="/money/us-tax">US stocks tax page</Link>, not from this list.</span>
              </p>
            )}
            </div>
              );
              if (phone) return (
            <div className="h-sum">
            <FigureTable label="Where your stocks stand" header="Total" valueHeader="Amount" noteHeader="Change" rows={figs} />
              {notes}
            </div>);
              const cols: Column<typeof t>[] = figs.map((f) => ({ key: f.key, header: f.label, cell: () => <>
                <span className={`h-total${f.tone && /up|pos/.test(f.tone) ? " k-up" : f.tone && /down|neg/.test(f.tone) ? " k-down" : ""}`}>{f.value}</span>
                {f.note && <span className="k-sub-line">{f.note}</span>}</> }));
              return (
            <div className="h-sum wide">
              <DataTable label="Where your stocks stand" rows={[t]} rowKey={() => "totals"} columns={cols} />
              {notes}
            </div>);
            })()}
          </Card>
          <HoldingsActionsPanel<View> version={actionsAt} onHoldings={put} onLoaded={() => setActionsReady(true)} />
          {!actionsReady && <Card><Skeleton label="Opening your sectors and positions" /></Card>}
        </>
      )}

      {view && t && rows.length > 0 && actionsReady && (
        <>
          <Card>
            <CardHead title="By sector" />
            {/* a fund's line is what it holds (DG-003), so a count is of holdings, not "stocks"; a line with no price is at cost */}
            <ShareTable label="Holdings by sector" head="Sector" countHead="Holdings" footnote={`Share of the current value${rows.some((r) => r.value == null) ? " (at cost where there's no price)" : ""}, by the exchange's sector for each company and by what each fund holds.`}
              rows={view.allocation.map((a) => ({ key: a.sector, name: a.sector, count: a.count, value: inr(a.value), pct: a.pct }))} />
          </Card>

          <Card id="h-positions" label="Positions">
            <CardHead title="Positions" actions={<>
              {!facts && <span className="k-note">Checking each stock's trend and filings…</span>}
              {/* LIVE8B-008: the count against the plan's limit where it bites (at 80% of it or more) */}
              {view && view.limit > 0 && rows.length >= Math.ceil(view.limit * 0.8) && <span className="k-note" data-testid="holdings-count">{rows.length} of {view.limit} kept</span>}
              {more.toggle}
              {/* LIVE7B-013: the CSV with the table's other controls in its header, not alone on a line under them */}
              <CsvButton name="holdings positions" label="Positions" columns={cols} rows={rows} />
            </>} />
            <DataTable label="Positions" columns={cols} rows={rows} rowKey={(r) => `${r.exchange}:${r.symbol}`} stack />
            {facts && facts.count > facts.checked && <p className="k-note">Trend and filings are shown for the {facts.checked} largest positions.</p>}
            {/* the words Plans uses for the filings feature (DP2-009) */}
            {facts && !facts.filings && <PlanNote>Each holding's red flags, recent filings and results date are on the {facts.filings_plan} plan, with red flags across your watchlist.</PlanNote>}
          </Card>

        </>
      )}

      {/* LIVE19B-007: under the holdings once their sectors and positions are in, never before: drawn under the second loading card, it was
          pushed down when that card gave way to By sector and Positions (1440 CLS 0.052) */}
      {view && rows.length > 0 && actionsReady && importPart}

      {view && actionsReady && (
        <Card id="h-add">
          <CardHead title="Add a stock by hand" actions={
            <Seg label="Where it's listed" options={[{ value: "IN", label: "India (NSE/BSE)" }, { value: "US", label: "United States" }]} value={add.market}
              onChange={(m) => { setAdd({ ...add, market: m as Mkt, symbol: add.market === m ? add.symbol : "" }); if (add.market !== m) { setPicked(""); setBoxes((n) => n + 1); } }} />} />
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
        </Card>
      )}

      {view && t && rows.length > 0 && actionsReady && (
        <>
          {withFilings.length > 0 && (
            <Card id="h-filings">
              <CardHead title="Recent filings" info={<>From the companies' own exchange filings, sorted by fixed rules you can read on the <Link className="link" to="/research/filings">Red flags</Link> page.</>} />
              <Disclosure summary={`Show the filings of ${withFilings.length} stock${withFilings.length === 1 ? "" : "s"}`}>
              <div className="h-filings">
                {withFilings.map((r) => {
                  const f = facts!.rows[r.symbol];
                  return (
                    <div key={r.symbol} className="k-stack">
                      <div className="k-row"><b>{r.symbol}</b>{f.flags.length > 0 && <span className="k-note">Last 3 months: {f.flags.join(" · ")}</span>}</div>
                      {f.recent.map((x, i) => (
                        // MO-2: one grid for every line, so the dates, tags and titles line up in columns (a flex row put each
                        // tag wherever its date ended, and the title a few pixels lower than the tag)
                        <div key={i} className="h-filing k-small">
                          <span className="k-note">{dateOnly(x.at)}</span>
                          <Badge dot={false}>{x.label}</Badge>
                          {x.url ? <a className="link k-any" href={safeHref(x.url)} target="_blank" rel="noreferrer">{x.subject || "Filing"}</a> : <span className="k-any">{x.subject}</span>}
                        </div>
                      ))}
                    </div>
                  );
                })}
              </div>
              </Disclosure>
            </Card>
          )}
        </>
      )}

      {view && rows.length > 0 && actionsReady && (
        <section className="k-stack">
          <CardNote summary="How your holdings are kept"><p>Your holdings are stored with your account only, used for this page and your My Stocks newsletter, and never shared. Values use the latest prices; P&amp;L is before charges and taxes. Nothing here is investment advice.</p></CardNote>
          <button type="button" className="btn danger k-btn-end" onClick={() => setAsking(true)}><Trash size={16} />Delete my holdings</button>
        </section>
      )}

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

/** Where focus goes once a removed row's dialog closes: the next row's Edit button (the last one if it was last), else the
 * Positions heading, else the page's heading. */
function afterRemove(at: number): HTMLElement | null {
  const edits = document.querySelectorAll<HTMLElement>("[data-row-edit]");
  if (edits.length) return edits[Math.min(at, edits.length - 1)];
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
