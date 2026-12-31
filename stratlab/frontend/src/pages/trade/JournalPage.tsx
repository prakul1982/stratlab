import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { endLabel, ET, IST, dayIn, fall, istToday, marketTz, money, fmtDate, tzLabel, dateOnceIn } from "../../lib/format";
import { track } from "../../lib/analytics";
import { CHECKS, checksLine, heroSummary, upDown } from "../../lib/tradeUi";
import { Info, STATUS_NAME } from "../../components/ui";
import { Plus, Trash } from "../../components/Icons";
import { journalEmpty } from "../../lib/journalEmpty";
import { JOURNAL_COVERS, JOURNAL_LEDE, journalSavedNote, journalVsTax } from "../../lib/journalTax";
import { breakBy, HELD, JOURNAL_FILTERS, JOURNAL_VIEW, narrow, narrowed, periodDays, periods, PLANNED, SIDES, sumUp, TRADES, type JRow, type JSummary, type JTrade } from "../../lib/journalView";
import { TYPED, useViewState } from "../../lib/viewState";
import { BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, holdsOf, Pick, PictureWait, PopButton, shownColumns } from "../../components/viz";
import { checkName, Enough } from "../../components/test/FourChecks";
import { PairLines } from "../../components/trade/PickBoxes";
import { TradeBoxes } from "../../components/trade/TradeBoxes";
import { Box, BoxRow, FactBoxes, FigureTiles, Rows, Tag, type IconName, type Tint } from "../../components/kit/blocks";
import { JournalPicture, signedMoney } from "../../components/journal/JournalPicture";
import { Badge, Card, CardHead, ChipSet, ConfirmDialog, CsvButton, DataTable, DateField, Disclosure, EmptyState, ErrorState, Field, FormGrid, Notice, PlanNote, Seg, Select, Signed, TimeInput, UploadButton, type Column, UploadProblem, useUploadProblem, usePhone, ScrollList } from "../../components/kit";
import { Modal } from "../../components/ui";
import type { CheckStatus, VerdictKind } from "../../lib/types";
import "./trade.css";
import "./journal.css";
import "../../components/test/runpicture.css";
import { PlanActions } from "../../components/PlanInterest";
import { turns } from "../../lib/saves";

/* The real-trade journal (Trade space): import a tradebook or tax P&L, see every round trip with its charges, keep a
 * note on each, and see the running result with every trade under it, the stats and the backtest verdict's honesty checks run on the real trades. Each market (India,
 * US stocks, crypto) is worked out on its own, in its own currency; within India a segment (equity delivery or
 * intraday, futures, options, commodity, currency) can be picked. The tax report's F&O, commodity and currency totals
 * show beside the trades. Facts about past trades only. Built from the kit (components/kit). */

type Trade = JTrade;
type Row = JRow;
type Check = { id: string; title: string; status: CheckStatus; detail: string; data: any };
type Summary = JSummary;
type Open = { symbol: string; side: string; qty: number; since: string; avg: number; realised: number };
type TaxTotal = { fy: number; seg: string; label: string; trades: number; pnl: number; charges: number; net: number; turnover: number; first: string; last: string };
type Journal = {
  as_of: string; updated_at: string | null; full: boolean; limit: number | null; count: number; total: number; beyond_limit: number; removed: number;
  trades: Trade[]; open: Open[]; unmatched: Open[]; overlap: number; summary: Summary;
  verdict: { verdict: VerdictKind; headline: string; summary: string; passed: number; total: number; checks: Check[] } | null;
  breakdowns: Record<string, Row[]> | null;
  r: { n: number; of: number; avg: number | null; buckets: { label: string; n: number }[]; planned_rr: number | null; planned_n: number; hit_target: number } | null;
  files: { name: string; broker: string; trades: number; at: string }[];
  settings: { capital: number | null; brokerage_delivery: number; brokerage_other: number; show?: Show };
  practice_count: number; real_count: number; show: Show; /** how many the plan keeps, before a period is picked, and the days they span */ kept: number; first: string | null; last: string | null;
  market: string; markets: { id: string; label: string; currency: string; symbol: string; n: number }[]; currency: string; segment: string;
  segment_counts: Record<string, number>; tax_totals: TaxTotal[];
  /** tax report trade lines not in the journal yet (LIVE10B-011): the newer ones are offered only while there are some */
  tax_new?: number;
  links: Record<string, string>; paper: { id: string; name: string; status: string; symbol?: string }[]; tags: string[];
  emotions: string[]; mistakes: string[]; segments: Record<string, string>; assumptions: string; plan_name: string;
};
type Show = "all" | "real" | "practice";
type Imported = { added: number; duplicates: number; over: number; problems: { line: number; text: string; reason: string }[]; problem_count: number;
  skipped: { name: string; reason: string }[]; broker: string; journal: Journal };
type Compared = { tag: string; session: { id: string; name: string }; note: string;
  real: Record<string, number | null>; paper: Record<string, number | null> };

/** The money of the market being shown: rupees for India, dollars for US stocks and crypto. */
const CurrencyCtx = createContext("INR");
function useMoney() {
  const cur = useContext(CurrencyCtx);
  return useMemo(() => {
    const m = (v: number | null | undefined, dp = 0) => money(v, cur, dp);
    return { cur, m, signed: (v: number | null | undefined) => signedMoney(v, cur) };
  }, [cur]);
}
const tone = (v: number | null | undefined): "up" | "down" | undefined => (v == null || v === 0 ? undefined : v > 0 ? "up" : "down");

const day = (iso: string) => fmtDate(iso.slice(0, 10));
const when = (iso: string) => (iso.length > 10 ? `${day(iso)} ${iso.slice(11, 16)}` : day(iso));
const qtyText = (q: number) => q.toLocaleString("en-IN", { maximumFractionDigits: 4 });
/** An R-multiple with a true minus, as every other figure here (DB-041: "average -2.21R"). */
const rText = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}R`;
const trades = (n: number) => `${n.toLocaleString("en-IN")} trade${n === 1 ? "" : "s"}`;
const fyLabel = (fy: number) => `FY ${fy}-${String(fy + 1).slice(2)}`;
const MAX_MB = 20;

function holdText(t: Trade) {
  if (t.hold_s != null) {
    const m = t.hold_s / 60;
    if (m < 60) return `${Math.max(1, Math.round(m))} min`;
    if (t.hold_days === 0) return `${(m / 60).toFixed(1)} h`;
  }
  return t.hold_days === 0 ? "Same day" : `${t.hold_days.toLocaleString("en-IN")} day${t.hold_days === 1 ? "" : "s"}`;      // "2,744 days" (LIVE9B-024)
}

/** A trade's day, with its time under it when the file has one. */
const DayCell = ({ iso }: { iso: string }) => <><span className="j-day">{day(iso)}</span>{iso.length > 10 && <span className="k-sub-line">{iso.slice(11, 16)}</span>}</>;
const HAD = "stratlab.journal.had";
const VIEWS: [string, string][] = [["weekday", "Day of week (entry day)"], ["hour", "Time of day"], ["tag", "Setup"], ["instrument", "Instrument"], ["hold", "Holding time"],
  ["segment", "Segment"], ["side", "Long or short"], ["mistake", "Mistakes"], ["emotion", "Feelings"]];
const SEGMENT_ORDER = ["eq_delivery", "eq_intraday", "fut", "opt", "com", "cur"];

export function JournalPage() {
  const { notify, fail } = useApp();
  const [j, setJ] = useState<Journal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Imported | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Trade | null>(null);
  const [adding, setAdding] = useState(false);
  const [setup, setSetup] = useState(false);
  const [askDelete, setAskDelete] = useState(false);
  const [mode, setMode] = useState<"add" | "replace">("add");
  const { view: f, set, reset } = useViewState("journal", JOURNAL_VIEW, { market: undefined, segment: undefined, won: TRADES.map((x) => x.value), side: SIDES.map((x) => x.value), held: [...HELD.map((x) => x.value), TYPED], plan: PLANNED.map((x) => x.value) }, ["q"]), phone = usePhone();
  const { market, segment } = f, { start, end } = periodDays(f.period);
  // trades the tax report already has from the person's tradebooks: offered here, so an empty journal says so
  const [taxTrades, setTaxTrades] = useState(0);
  const [taxLast, setTaxLast] = useState<string | null>(null);
  const seq = useRef(0);
  useEffect(() => { api<{ trades: number; last_trade?: string | null }>("/tax").then((t) => { setTaxTrades(t.trades ?? 0); setTaxLast(t.last_trade ?? null); }).catch(() => undefined); }, []);

  const load = useCallback(() => {
    const q = new URLSearchParams({ segment, market, ...(start ? { start } : {}), ...(end ? { end } : {}) });
    const n = ++seq.current;     // the answer to the last filter picked is the one shown, whatever order they come in
    return api<Journal>(`/trade/journal?${q}`).then((x) => { if (n === seq.current) { setJ(x); setError(null); } })
      .catch((e) => { if (n !== seq.current) return; setJ(null); setError("Your journal couldn't be opened just now. Try again in a minute."); fail(e); });     // not the last filter's trades under this one's chips
  }, [fail, market, segment, start, end]);
  useEffect(() => { load(); }, [load]);
  // a market whose last trade has gone (or an old address of one) opens the market that has trades, never an empty page with no way back
  useEffect(() => { if (j && market && j.market === market && !j.markets.some((x) => x.id === market && x.n > 0) && j.markets.some((x) => x.n > 0)) set({ market: "" }); }, [j, market, set]);

  /** What the server sends after a change is its default view; with a market, a segment or a period picked, the page asks again. */
  const adopt = (x: Journal) => { if (market || segment !== "all" || start || end) load(); else setJ(x); };
  // the bar and the page's buttons stand from the first frame, so nothing under the title moves when the trades arrive; a browser that found the journal empty starts without them
  const [hinted] = useState(() => { try { return localStorage.getItem(HAD) !== "0"; } catch { return true; } });
  useEffect(() => { if (j) try { localStorage.setItem(HAD, j.total > 0 ? "1" : "0"); } catch { /* storage is off: the bar stands anyway */ } }, [j]);

  const { problem, clear: clearProblem, refused } = useUploadProblem();     // a refused file's reason stays beside the upload (RC6-010)
  const pick = async (files: FileList | null, reset: () => void) => {
    const list = Array.from(files ?? []).filter((f) => {
      if (f.size <= MAX_MB * 1024 * 1024) return true;
      notify(`${f.name} is larger than ${MAX_MB} MB. Split it by year (or quarter) and upload each one.`);
      return false;
    });
    if (!list.length) { reset(); return; }
    setBusy(true); clearProblem();
    let last: Imported | null = null, added = 0, dup = 0;
    try {
      for (const [i, f] of list.entries()) {
        const q = new URLSearchParams({ filename: f.name.slice(0, 200), mode: i === 0 ? mode : "add" });
        last = await api<Imported>(`/trade/journal/import?${q}`, { method: "POST", file: f });
        added += last.added; dup += last.duplicates;
        track("journal file imported", { rows: last.added, zip: /\.zip$/i.test(f.name) });
      }
    } catch (e) { if (!refused(e)) fail(e); } finally {
      // a later file that failed doesn't hide the files before it: those are stored, so the page shows them, then the error stands
      if (last) { setResult({ ...last, added, duplicates: dup }); adopt(last.journal); setMode("add"); }
      setBusy(false); reset();
    }
  };

  const fromTax = async () => {
    setBusy(true);
    try {
      const r = await api<Imported>("/trade/journal/import-tax", { method: "POST" });
      adopt(r.journal); setResult(null);
      notify(r.added ? `${r.added} trade line${r.added === 1 ? "" : "s"} brought in from the tax report.` : "Those trades are already in your journal.");
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const remove = () => {
    setAskDelete(false);
    if (busy) return;
    setBusy(true);
    api("/trade/journal", { method: "DELETE" }).then(() => { setResult(null); if (market || segment !== "all" || start || end) { reset(); return undefined; } return load(); })
      .then(() => notify("Your journal is deleted.")).catch(fail).finally(() => setBusy(false));
  };

  const line = useMemo(turns, []);          // the settings go whole: two picks in a row take turns, and the newest one's journal is shown
  const showOnly = async (show: Show) => {
    if (!j || show === j.show) return;
    try { const x = await line.send(() => api<Journal>("/trade/journal/settings", { method: "PUT", body: { ...j.settings, show } })); if (!line.due()) adopt(x); } catch (e) { fail(e); }
  };

  const has = !!j && j.total > 0, bar = j ? has : hinted;
  const every = useMemo(() => [...(j?.trades ?? [])].reverse(), [j]), cut = narrowed(f);
  const shown = useMemo(() => (cut ? narrow(every, f) : every), [every, cut, f]);
  const s = useMemo(() => (!j ? null : cut ? sumUp(shown, j.settings.capital) : j.summary), [j, cut, shown]);
  const others = (j?.markets ?? []).filter((x) => x.n > 0), segs = SEGMENT_ORDER.filter((k) => j?.segment_counts[k]);
  const practice = j?.practice_count ?? 0, whose = j ? whoseTrades(j.show, practice) : "";
  const span = periods(j?.first ?? null, j?.last ?? null, (j?.market ?? "in") === "in");
  // the date of the newest trade in the list, not today's date: "Data up to 15 Oct" over trades that end 4 Oct (R20-012)
  const header = (
    <CalmHead eyebrow="Trade · My trades" title="Trade journal" asOf={dateOnceIn(j ?? error, j?.trades.map((t) => t.exit_t.slice(0, 10)).sort().pop())} asOfLabel="Trades up to"
      asOfPending={!j} infoRow
      lede={has && j ? <>{j.count.toLocaleString("en-IN")} round trip{j.count === 1 ? "" : "s"}{f.period ? ` ${/^\d/.test(f.period) ? "in" : "over"} ${span.find((x) => x.value === f.period)?.label ?? "the days picked"}` : ""}, after charges. Checked the way a backtest is.</> : JOURNAL_LEDE} info={JOURNAL_COVERS} infoLabel="Where the trades come from">
      {bar && <>
        <PopButton filled wide text="Upload files" label="Upload your trades" testId="j-upload">{j && <Bring j={j} busy={busy} mode={mode} setMode={setMode} pick={pick} fromTax={fromTax} problem={problem} />}</PopButton>
        <button type="button" className="viz-pick pop-btn" aria-label="Add a trade by hand" onClick={() => setAdding(true)}><Plus size={16} />Add a trade</button>
        <button type="button" className="viz-pick pop-btn" onClick={() => setSetup(true)}>Money and brokerage</button>
      </>}
    </CalmHead>);
  const clearAll = () => reset([...JOURNAL_FILTERS]), off = (k: (typeof JOURNAL_FILTERS)[number]) => () => set({ [k]: JOURNAL_VIEW[k] });
  const P = { market: others.map((x) => ({ value: x.id, label: `${x.label} (${x.n})` })), segment: [{ value: "all", label: "All" }, ...segs.map((k) => ({ value: k, label: `${j!.segments[k]} (${j!.segment_counts[k]})` }))],
    tag: [{ value: "", label: "Any" }, ...(j?.tags ?? []).map((t) => ({ value: t, label: t }))] };
  const chips = filterChips([{ label: "Find", value: f.q, onRemove: off("q") }, others.length > 1 && { label: "Market", value: f.market, options: P.market, onRemove: () => set({ market: "", segment: "all" }) }, { label: "Segment", value: f.segment, fallback: "all", options: P.segment, onRemove: off("segment") },
    { label: "Period", value: f.period, options: span, onRemove: off("period") }, { label: "Trades", value: f.won, options: TRADES, onRemove: off("won") }, { label: "Long or short", value: f.side, options: SIDES, onRemove: off("side") }, { label: "Setup", value: f.tag, options: P.tag, onRemove: off("tag") },
    { label: "Days held", value: f.held, options: HELD, unit: "days", onRemove: off("held") }, { label: "Planned stop", value: f.plan, options: PLANNED, onRemove: off("plan") }]);
  const filters = bar && (
    <FilterBar onReset={clearAll} chips={chips} moreSet={[f.side, f.tag, f.held, f.plan].filter(Boolean).length} more={[
      { name: "The trade", children: <><Pick label="Long or short" value={f.side} fallback="" onChange={(x) => set({ side: x })} options={SIDES} />
        <Pick label="Days held" value={f.held} fallback="" onChange={(x) => set({ held: x })} options={HELD} custom={{ kind: "range", unit: "days", ...holdsOf(every.map((t) => t.hold_days)) }} testId="j-held" /></> },
      { name: "Your notes on it", children: <><Pick label="Setup" value={f.tag} fallback="" onChange={(x) => set({ tag: x })} options={P.tag} /><Pick label="Planned stop" value={f.plan} fallback="" onChange={(x) => set({ plan: x })} options={PLANNED} /></> }]}>
      <FindBox label="Find a trade" value={f.q} onChange={(q) => set({ q })} />
      {practice > 0 && <Pick label="Account" value={j!.show} fallback="real" onChange={(v) => void showOnly(v as Show)} options={[{ value: "real", label: `Real trades (${j!.real_count})` }, { value: "practice", label: `Practice (${practice})` }, { value: "all", label: "Both" }]} />}
      {others.length > 1 && <Pick label="Market" value={j!.market} fallback={others[0].id} onChange={(v) => set({ market: v, segment: "all" })} options={P.market} />}
      {(!j || j.market === "in") && <Pick label="Segment" value={j?.segment ?? "all"} fallback="all" onChange={(x) => set({ segment: x })} options={P.segment} />}
      <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={span} custom={{ kind: "dates", min: j?.first ?? undefined, max: j?.last ?? undefined }} testId="j-period" />
      <Pick label="Trades" value={f.won} fallback="" onChange={(x) => set({ won: x })} options={TRADES} />
    </FilterBar>);
  if (error && !j) return <div className="k-page j-page">{header}{filters}<ErrorState title="Your journal couldn't be opened" action={{ label: "Try again", onClick: () => { setError(null); load(); } }}>{error}</ErrorState></div>;
  if (!j || !s) return <div className="k-page j-page">{header}{filters}<Card key="wait" className="viz-card"><div className="viz-part"><PictureWait high={phone ? 700 : 760} label="Opening your journal" /></div></Card></div>;
  // the newest real (not chart-replay) trade's exit day, beside the tax report's newest (R81-020)
  const newestReal = f.period ? null : j.trades.filter((t) => t.src !== "practice").map((t) => t.exit_t.slice(0, 10)).sort().pop() ?? null;
  const n = s.n, tax = j.tax_totals.length > 0;
  /** A breakdown's own line opens the table broken down the same way, and brings it into view. */
  const toTrades = (by: string) => { set({ by }); document.getElementById("trades")?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); };

  return (
    <CurrencyCtx.Provider value={j.currency}>
      <div className="k-page j-page">
        {header}
        {!has && (
          <Card label="Bring in your trades" className="j-bring">
            <CardHead title="Bring in your trades"
              actions={<>
                <button type="button" className="btn quiet sm" onClick={() => setSetup(true)}>Money and brokerage</button>
                <button type="button" className="btn quiet sm" onClick={() => setAdding(true)}><Plus size={16} />Add a trade by hand</button>
              </>} />
            <Bring j={j} busy={busy} mode={mode} setMode={setMode} pick={pick} fromTax={fromTax} problem={problem} waiting={!has && taxTrades > 0 && j.show !== "practice"} />
          </Card>
        )}
        {result && <Brought r={result} onClose={() => setResult(null)} />}
        {has ? filters : practice > 0 && (
          <FilterBar><Pick label="Account" value={j.show} fallback="real" onChange={(v) => void showOnly(v as Show)} options={[{ value: "real", label: `Real trades (${j.real_count})` }, { value: "practice", label: `Practice (${practice})` }, { value: "all", label: "Both" }]} /></FilterBar>)}

        {!has ? (
          <Card>
            {taxTrades > 0 && j.show !== "practice" ? (
              <EmptyState title={`${taxTrades.toLocaleString("en-IN")} trade${taxTrades === 1 ? "" : "s"} waiting in your tax report`}
                action={{ label: busy ? "Bringing them in…" : "Bring them in", onClick: () => { if (!busy) void fromTax(); } }}>
                The tradebooks you uploaded for tax hold your real trades. Bring them in to see them as round trips with their charges and the checks.
              </EmptyState>
            ) : (
              <EmptyState title={practice > 0 ? (j.show === "practice" ? "No practice trades yet" : "No real trades yet") : "No trades yet"}>
                Upload a tradebook or tax P&amp;L above, or add a trade by hand. Once trades close, the stats and the checks appear here.
              </EmptyState>
            )}
          </Card>
        ) : (
          <>
            {j.beyond_limit > 0 && (
              <Notice actions={<PlanActions source="limit" />}>
                Your plan keeps the last {j.limit} trades, so {j.beyond_limit.toLocaleString("en-IN")} older one{j.beyond_limit === 1 ? " isn't" : "s aren't"} counted. {j.plan_name} counts every trade.
              </Notice>
            )}
            {/* the tax report has trades past the journal's newest (R81-020: "Trades up to 27 Jun 2025" here, "trades up to
                16 Mar 2026" on Money, and nothing said why): the newer ones are one press away; ones already here are skipped */}
            {/* LIVE10B-011: only while bringing them in would add something (a report whose newest line is a buy, or F&O the journal
                doesn't take line by line, kept the offer up after the press, and the press changed nothing) */}
            {(!market || market === "in") && taxLast && newestReal && taxLast.slice(0, 10) > newestReal && (j.tax_new ?? 1) > 0 && (
              <p className="banner" data-testid="j-tax-newer">
                Your tax report has trades up to {fmtDate(taxLast, { tz: "Asia/Kolkata" })}; this journal's go up to {fmtDate(newestReal, { tz: "Asia/Kolkata" })}.{" "}
                <button type="button" className="btn sm" disabled={busy} onClick={() => { if (!busy) void fromTax(); }}>{busy ? "Bringing them in…" : "Bring in the newer ones"}</button>
              </p>
            )}
            {!n ? <Card><EmptyState title="No trade matches these filters" action={{ label: "Clear filters", onClick: clearAll }}>{j.kept.toLocaleString("en-IN")} closed trade{j.kept === 1 ? " is" : "s are"} in this journal. Try a longer period, or fewer filters.</EmptyState></Card> : (
              <JournalPicture onBreak={toTrades} ts={shown} s={s} cur={j.currency} view={f} set={set} rows={cut ? null : j.breakdowns}
                locked={j.full ? null : <Locked plan={j.plan_name} what="Breakdowns by day, time of day, setup, instrument and holding time, and R-multiples" />}
                foot={<>{s.gross <= 0 && <><span>Before charges the trades came to {signedMoney(s.gross, j.currency)}; the charges were on top of that.</span> </>}
                  {j.show !== "real" && practice > 0 && <span>Practice trades come from <Link className="link" to="/trade/replay">chart replay</Link>: a simulation on past candles, not real trades.</span>}</>} />)}
            {n > 0 && (j.verdict ? <VerdictView v={j.verdict} n={j.summary.n} totals={tax} whose={whose} part={cut} ts={cut ? null : shown} /> : <Box id="checks" title="Your trades, checked like a backtest"><Locked plan={j.plan_name} what={`The honesty checks on ${whose} (enough trades, luck or edge, bad luck, charges)`} /></Box>)}
            {n > 0 && <Trades j={j} ts={shown} n={n} cut={cut} by={f.by} setBy={(by) => set({ by })} picked={f.cols} setCols={(cols) => set({ cols })} onEdit={setEditing} />}
          </>
        )}
        <TradeBoxes page="journal" label="More about your journal" rows={[
          has && n > 0 && { id: "figures", icon: "grid", tint: "blue", name: "Every figure", what: "Averages, streaks, the worst fall", body: () => <Stats s={s} /> },
          has && n > 0 && j.r && { id: "risk", icon: "target", tint: "red", name: "Against the risk", what: j.r.n ? `${j.r.n} of ${trades(j.r.of)} with a planned stop` : "Set a planned stop on a trade to see it", body: () => <RChart r={j.r!} /> },
          has && j.full && { id: "paper", icon: "scale", tint: "purple", name: "Paper vs real", what: "One of your setups beside its paper session", body: () => <PaperVsReal j={j} /> },
          has ? (tax || taxTrades > 0) && { id: "tax", icon: "receipt", tint: "gold", name: "From your tax report", tab: "Tax report", what: tax ? "F&O, commodity and currency, a total a year" : "Why its numbers differ from these", count: tax ? j.tax_totals.length : undefined, body: () => (
            <BehindPart label="From your tax report">
              {tax && <TaxTotals rows={j.tax_totals} />}
              <Disclosure summary="Why these numbers differ from your tax report" testId="j-vs-tax">
                <div className="k-stack k-tight">
                  {journalVsTax(tax).map((t) => <p key={t} className="k-small">{t}</p>)}
                  <p className="k-small">Here: {j.summary.n.toLocaleString("en-IN")} closed round trip{j.summary.n === 1 ? "" : "s"}. Your <Link className="link" to="/tax-report">tax report</Link> has the sale lines and the yearly totals.</p>
                </div>
              </Disclosure>
            </BehindPart>) } : tax && { id: "tax", icon: "receipt", tint: "gold", name: "From your tax report", what: "F&O, commodity and currency, a total a year", count: j.tax_totals.length, body: () => <BehindPart label="From your tax report"><TaxTotals rows={j.tax_totals} /></BehindPart> },
          has && (j.open.length > 0 || j.unmatched.length > 0) && { id: "waiting", icon: "clock", tint: "orange", name: "Not counted yet", what: "Still open, or sold with no purchase in your files", count: j.open.length + j.unmatched.length, body: () => <OpenList j={j} /> },
          { id: "ways", icon: "upload", tint: "blue", name: "Ways to bring trades in", what: "Tradebook, tax P&L, any CSV, or your tax report", body: () => (
            <BehindPart label="Ways to bring trades in"><FactBoxes label="Ways to bring trades in" facts={[
              { icon: "doc", tint: "blue", name: "A tradebook", text: "Every purchase and sale, from Zerodha Console, Groww, Upstox, Angel One, ICICI Direct or HDFC Securities." },
              { icon: "receipt", tint: "gold", name: "A tax P&L", text: 'The ZIP or its "Tradewise Exits" files: equity, F&O, commodity and currency, intraday and delivery.' },
              { icon: "grid", tint: "purple", name: "Any CSV", text: "With the columns Date, Symbol, Type (B or S), Quantity and Price. Trades already in the journal are skipped." },
              { icon: "percent", tint: "green", name: "Your tax report here", text: "It keeps equity trade by trade, so those come across. Its F&O, commodity and currency are kept as totals for each year, and the tax P&L's own files bring them in trade by trade." },
              { icon: "plus", tint: "teal", name: "By hand", text: "Any trade, and US stocks and crypto, which are added by hand." }]} /></BehindPart>) },
          { id: "how", icon: "book", tint: "purple", name: "How this works", what: "Pairing, charges and the checks", testId: "j-how", body: () => (
            <BehindPart label="How this works"><FactBoxes label="How this works" facts={[...j.assumptions.split(/(?<=\.)\s+(?=[A-Z])/).map((t, i) => ({ icon: (["swap", "receipt", "clock"] as const)[i] ?? "doc" as const, tint: (["blue", "gold", "orange"] as const)[i] ?? "grey" as const, text: t })),
              { icon: "scale", tint: "purple", text: "The checks are the ones a backtest gets. Facts about past trades, not advice." }]} /></BehindPart>) },
        ]} />

        <section className="k-stack k-tight" aria-label="About these numbers">
          {has && <p className="k-note">{journalSavedNote(j.as_of, j.updated_at, day)}</p>}
          <div className="k-row">
            {j.removed > 0 && <button type="button" className="btn quiet sm" onClick={() => api<Journal>("/trade/journal/restore", { method: "POST" }).then(adopt).catch(fail)}>Show {j.removed} removed trade{j.removed === 1 ? "" : "s"} again</button>}
            {!journalEmpty(j) && <button type="button" className="btn quiet sm danger" onClick={() => setAskDelete(true)}><Trash size={16} />Delete my journal</button>}
          </div>
        </section>

        {editing && <NoteEditor j={j} t={editing} onClose={() => setEditing(null)} onSaved={(x, said) => { adopt(x); setEditing(null); if (said) notify(said); }} />}
        {/* a trade added in another market opens that market's tab, so it is seen (DB-044: "Trade added." and nothing changed) */}
        {adding && <AddTrade onClose={() => setAdding(false)} onSaved={(x, seg) => {
          const to = seg === "us" || seg === "crypto" ? seg : "in";
          const label = j.markets.find((m) => m.id === to)?.label ?? x.markets.find((m) => m.id === to)?.label ?? "India";
          if (to !== j.market) set({ market: to, segment: "all" }); else adopt(x);
          setAdding(false); notify(to !== j.market ? `Trade added to ${label}; showing ${label}.` : "Trade added.");
        }} />}
        {setup && <Settings j={j} onClose={() => setSetup(false)} onSaved={(x) => { adopt(x); setSetup(false); notify("Saved. Charges and drawdowns are worked out again."); }} />}
        {askDelete && (
          <ConfirmDialog title="Delete my journal?" confirmLabel="Delete my journal" onConfirm={remove} onClose={() => setAskDelete(false)}>
            Every imported and added trade, your notes and settings are removed from StratLab. Your broker account isn't touched.
          </ConfirmDialog>
        )}
      </div>
    </CurrencyCtx.Provider>
  );
}

/** Bringing trades in: which files, whether they add to or replace what is here, and the tax report's own. In the small box under "Upload files", and open on an empty journal. */
function Bring({ j, busy, mode, setMode, pick, fromTax, problem, waiting }: { j: Journal; busy: boolean; mode: "add" | "replace"; setMode: (m: "add" | "replace") => void; pick: (files: FileList | null, reset: () => void) => void; fromTax: () => void;
  problem: ReturnType<typeof useUploadProblem>["problem"]; /** the card below offers the tax report's trades as its one button: a second one here said the same (VR1-094) */ waiting?: boolean }) {
  const anyTrades = j.markets.some((x) => x.n > 0);
  return (
    <>
      <p className="k-small k-muted">Upload your broker's tradebook or tax P&amp;L file, or any CSV with the columns Date, Symbol, Type (B or S), Quantity and Price. Add US stocks and crypto by hand.</p>
      {/* LIVE1B-056: the choice is the same two-button control as on Holdings, the tax report and Mutual funds (it was a select as wide as the card) */}
      {anyTrades && <Seg label="What the file does" options={[{ value: "add", label: "Add to my trades" }, { value: "replace", label: "Replace imported trades" }]} value={mode} onChange={(v) => setMode(v as "add" | "replace")} />}
      <div className="k-row j-bring-row">
        <UploadButton label={anyTrades ? "Choose files" : "Upload files"} busy={busy} multiple accept=".csv,.txt,.tsv,.xlsx,.xls,.zip" ariaLabel="Tradebook or tax P&L files" onFiles={pick} />
        {!waiting && <button type="button" className="btn outline" disabled={busy} onClick={fromTax}>Use my tax report's trades</button>}
      </div>
      <UploadProblem problem={problem} />
    </>
  );
}

/** What the last upload brought in, and what it left out. */
function Brought({ r, onClose }: { r: Imported; onClose: () => void }) {
  return (
    <div className="k-stack k-tight j-brought" role="status">
      <p className="k-small"><b>{r.added.toLocaleString("en-IN")} trade line{r.added === 1 ? "" : "s"} added</b>{r.duplicates > 0 && `, ${r.duplicates.toLocaleString("en-IN")} already in the journal (skipped)`}{r.broker !== "CSV" ? ` from a ${r.broker} file` : ""}. <button type="button" className="link" onClick={onClose}>Close</button></p>
      {r.problem_count > 0 && (
        <Disclosure summary={`${r.problem_count} line${r.problem_count === 1 ? "" : "s"} couldn't be read`}>
          <ScrollList label="Lines that couldn't be read"><ul className="k-list">{r.problems.map((p, i) => <li key={i}>Line {p.line} · {p.text}: {p.reason}</li>)}</ul></ScrollList>
        </Disclosure>
      )}
      {r.skipped.length > 0 && (
        <Disclosure summary={`${r.skipped.length} file${r.skipped.length === 1 ? "" : "s"} left out`}>
          <ul className="k-list">{r.skipped.map((p, i) => <li key={i}>{p.name}: {p.reason}</li>)}</ul>
        </Disclosure>
      )}
    </div>
  );
}

function Locked({ plan, what }: { plan: string; what: string }) {
  return <PlanNote><b>{what}</b> are on the {plan} plan. The trade list, your notes and the basic stats below are for everyone.</PlanNote>;
}

function Stats({ s }: { s: Summary }) {
  const { m, signed } = useMoney();
  const st = s.streaks;
  return (
    <BehindPart label="Every figure">
      <FigureTiles label="Stats" cols={4} tiles={[
        { label: "P&L after charges", value: signed(s.net), tone: tone(s.net), note: `${signed(s.gross)} before them` },
        { label: "Win rate", value: s.win_rate == null ? "–" : `${s.win_rate}%`, note: `${s.wins} won, ${s.losses} lost${s.flat ? `, ${s.flat} even` : ""}` },
        // a missing average (no wins, no losses) and a fall of nothing are neutral, not red (LIVE10B-009)
        { label: "Average win", value: m(s.avg_win), tone: s.avg_win ? "up" : undefined }, { label: "Average loss", value: m(s.avg_loss), tone: s.avg_loss ? "down" : undefined },
        { label: "Expectancy", value: signed(s.expectancy), tone: tone(s.expectancy), note: "a trade's average result after charges" },
        { label: "Profit factor", value: s.profit_factor ?? (s.wins ? "No losses" : "–"), note: "made on winners for each 1 lost on losers" },
        ...(s.best != null && s.worst != null ? [{ label: endLabel("Best", "trade", s.best, "in a trade"), value: signed(s.best), tone: tone(s.best) }, { label: endLabel("Worst", "trade", s.worst, "in a trade"), value: signed(s.worst), tone: tone(s.worst) }] : []),
        { label: "Worst fall", value: m(-s.max_dd), tone: s.max_dd ? "down" : undefined, note: s.max_dd_pct != null ? `${s.max_dd_pct}% of capital` : "of the running result, from a high" },
        { label: "Longest streaks", value: `${st.longest_win} won, ${st.longest_loss} lost`, note: st.current.kind ? `now ${st.current.n} ${st.current.kind === "win" ? "win" : "loss"}${st.current.n === 1 ? "" : st.current.kind === "win" ? "s" : "es"}` : undefined },
        { label: "Held on average", value: s.avg_hold_days == null ? "–" : s.avg_hold_days < 1 ? "Under a day" : `${Math.round(s.avg_hold_days).toLocaleString("en-IN")} day${Math.round(s.avg_hold_days) === 1 ? "" : "s"}` },
        { label: "Charges", value: m(s.charges), note: s.charges_pct != null ? `${s.charges_pct}% of gross` : undefined }]} />
      <p className="k-note">Charges are STT/CTT, exchange and SEBI fees, stamp duty, GST and brokerage in India. For US stocks and crypto, the ones you entered. The fall is a % of your capital plus the P&amp;L at that high, once you've entered your capital.</p>
      {s.gross <= 0 && s.n > 0 && <p className="k-small k-muted">Before charges the trades came to <Signed value={s.gross}>{signed(s.gross)}</Signed>; charges of {m(s.charges)} were on top of that.</p>}
    </BehindPart>
  );
}

const CHECK_HELP: Record<string, string> = {
  sample: "Under 15 trades, luck dominates; 30 or more is a fair sample. The same rule as a backtest's verdict.",
  luck: "Your trades' results are kept, but each win or loss is given a random sign 1,000 times. If random signs often make as much as you did, the result could be luck. It also checks the later half of your trades made money too.",
  shuffle: "The order of your trades is reshuffled 1,000 times. The worst falls show how deep a drawdown the same trades could have had with worse luck.",
  costs: "Would the result survive charges twice as high: a costlier broker, more slippage, or a busier market?",
};

/** Whose trades the verdict is about, as the tab says: the real ones, the practice ones, or both (RC2A-034: "Verdict on your real trades" over the
 * Both tab, whose one trade was a practice trade). */
const whoseTrades = (show: Show, practice: number) => (show === "practice" ? "your practice trades" : show === "all" && practice > 0 ? "your trades" : "your real trades");

function VerdictView({ v, n, totals, whose, part, ts }: { v: NonNullable<Journal["verdict"]>; n: number; totals: boolean; whose: string; /** the page's own filters leave some of these trades out of the picture */ part: boolean; /** the trades one by one, oldest first, when they are the ones checked */ ts: JTrade[] | null }) {
  return (
    <Box id="checks" title="Your trades, checked like a backtest" label="Your trades, checked like a backtest" testId="j-checks">
      <section className="j-verdict" aria-label={`Verdict on ${whose}`}>
        <div className="k-stack j-verdict-main">
          <span className="k-eyebrow">Verdict on {whose}</span>
          {/* "too few to judge" isn't a verdict: it's said in smaller type (DB-044: about 100px) */}
          <h3 className={`verdict-head j-verdict-head ${v.verdict}`}>{v.headline}</h3>
          <p className="j-verdict-sum">{heroSummary(v.summary, `${v.headline}`).join(" ")}</p>
          {/* the tax report's yearly F&O totals aren't trades it can judge: say what the verdict covers (R61-004: "Only 11
              trades: too few to judge" over a page with 1,11,201 F&O trades in its totals) */}
          {totals && <p className="k-small k-muted">Judged on the {n.toLocaleString("en-IN")} round trip{n === 1 ? "" : "s"} listed here. The F&amp;O, commodity and currency totals from your tax report aren't trade by trade, so they aren't part of this verdict.</p>}
          {part && <p className="k-small k-muted">The checks are of all {trades(n)} of this period, not only the ones the filters keep.</p>}
        </div>
        <div className="j-strength">
          <span className="k-small k-muted"><b>Strength of evidence</b></span>
          <div className="dots" role="img" aria-label={checksLine(v.passed, v.total)}>
            {Array.from({ length: CHECKS }, (_, k) => <span key={k} className={k < v.passed ? "on" : k >= v.total ? "skip" : ""} />)}
          </div>
          <span className="k-small">{checksLine(v.passed, v.total)}</span>
        </div>
      </section>
      <ul className="rp-four">{v.checks.map((c) => <li key={c.id} data-check={c.id}><CheckCard c={c} ts={ts} /></li>)}</ul>
    </Box>
  );
}

/** Two bars on one scale: the earlier and later halves of the trades. */
function Halves({ a, b, an, bn }: { a: number; b: number; an: number; bn: number }) {
  const { signed } = useMoney(), max = Math.max(Math.abs(a), Math.abs(b), 1);
  return <ul className="rp-two">{([["Earlier", a, an], ["Later", b, bn]] as const).map(([name, v, k]) => (
    <li key={name} title={`${name} ${trades(k)}: ${signed(v)}`}><span>{name}</span><i aria-hidden="true"><em className={v < 0 ? "down" : "up"} style={share(v, max)} /></i><b className={upDown(v)}>{signed(v)}</b><small>{trades(k)}</small></li>))}</ul>;
}
const share = (v: number, max: number) => ({ width: `${Math.max(2, Math.abs(v) / max * 100)}%` });
/** How far the running result fell, on the scale of how far the same trades could have. */
function Shuffled({ d, text }: { d: { yours: number; p95: number; worst: number }; text: (v: number) => string }) {
  const top = Math.max(d.worst, d.p95, d.yours, 1e-9) * 1.02, wide = share(d.p95, top), at = { left: `${Math.min(100, d.yours / top * 100)}%` };
  return <div className="rp-luck" role="img" aria-label={`It fell ${text(d.yours)} at worst; 95 of 100 other orders fell no more than ${text(d.p95)}; the worst fell ${text(d.worst)}`}><i><em style={wide} /><u style={at} /></i></div>;
}

const LOOKS: Record<string, [IconName, Tint]> = { luck: ["lock", "blue"], costs: ["receipt", "purple"], shuffle: ["warn", "orange"], sample: ["list", "teal"] };
const SAYS: Record<string, Tint> = { pass: "green", warn: "orange", fail: "red", skip: "grey" };
function CheckCard({ c, ts }: { c: Check; ts: JTrade[] | null }) {
  const { m, signed } = useMoney();
  const d = c.data;
  return (
    <BoxRow icon={LOOKS[c.id]?.[0] ?? "check"} tint={LOOKS[c.id]?.[1] ?? "grey"} name={<>{checkName(c)} <Info label={`About ${checkName(c)}`}>{CHECK_HELP[c.id]}</Info></>} actions={<Tag tint={SAYS[c.status] ?? "grey"}>{STATUS_NAME[c.status]}</Tag>} below={<div className="rp-one">
        {c.id === "sample" && d && <Enough d={d} most={100} trades={ts?.map((t) => ({ exit_t: t.exit_t, pnl: t.net, symbol: t.symbol }))} />}
        {c.id === "luck" && d && <Halves a={d.earlier} b={d.later} an={d.earlier_n} bn={d.later_n} />}
        {c.id === "shuffle" && d && d.unit === "pct" && <><Shuffled d={d} text={(v) => fall(v)} /><p className="k-small">Yours <span className="nowrap">{fall(d.yours)}</span> · 95% of reshuffles at or above <span className="nowrap">{fall(d.p95)}</span> · worst <span className="nowrap">{fall(d.worst)}</span></p></>}
        {c.id === "shuffle" && d && d.unit === "rupees" && <Shuffled d={d} text={(v) => m(-v)} />}
        {/* LIVE13B-013: with few losses the 95% line and the worst are one figure (all the losses in a row): said once */}
        {c.id === "shuffle" && d && d.unit === "rupees" && (m(-d.p95) === m(-d.worst)
          ? <p className="k-small">Yours <span className="nowrap">{m(-d.yours)}</span> · worst reshuffle <span className="nowrap">{m(-d.worst)}</span>, which is also the level 95% of reshuffles stay at or above</p>
          : <p className="k-small">Yours <span className="nowrap">{m(-d.yours)}</span> · 95% of reshuffles at or above <span className="nowrap">{m(-d.p95)}</span> · worst <span className="nowrap">{m(-d.worst)}</span></p>)}
        {c.id === "costs" && d && <PairLines rows={[["Before charges", <Signed value={d.gross}>{signed(d.gross)}</Signed>], ["Charges", m(d.charges)], ["If charges doubled", <Signed value={d.doubled}>{signed(d.doubled)}</Signed>]]} />}
        {/* LIVE20B-005: "too few" was said three times (headline, summary, this card): the card says what makes a fair sample instead */}
        <p className="k-small k-muted">{c.id === "sample" && c.status === "fail" ? "Under 15 trades, luck can decide the result; 30 or more make a fair sample." : c.detail}</p>
        {c.id === "shuffle" && d?.unit === "rupees" && <p className="k-note">Enter your trading capital (Money and brokerage) to see this as a %.</p>}
    </div>} />
  );
}

/** One breakdown as a table, each row with a bar for its net P&L either side of zero. */
function BreakdownTable({ rows, label }: { rows: Row[]; label: string }) {
  const { m, signed } = useMoney();
  const max = Math.max(1, ...rows.map((r) => Math.abs(r.net)));
  if (!rows.length) return <p className="k-small k-muted">Nothing to show here yet. {label === "Mistakes" || label === "Feelings" ? "Tag trades in their journal entry to see this." : ""}</p>;
  const cols: Column<Row>[] = [
    { key: "k", header: label, rowHeader: true, cell: (r) => r.label ?? r.key },
    { key: "net", header: "Net", numeric: true, cell: (r) => <span className={upDown(r.net)}>{signed(r.net)}</span> },
    { key: "bar", header: <span className="sr-only">Net, drawn</span>, cell: (r) => (
      <svg className="j-bar" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">
        <line x1="50" x2="50" y1="0" y2="12" className="j-zero" />
        <rect className={r.net >= 0 ? "j-pos" : "j-neg"} y="1" height="10" x={r.net >= 0 ? 50 : 50 - (-r.net / max) * 50} width={(Math.abs(r.net) / max) * 50} />
      </svg>) },
    { key: "n", header: "Trades", numeric: true, cell: (r) => r.n },
    { key: "wr", header: "Win rate", numeric: true, cell: (r) => `${r.win_rate}%` },
    { key: "avg", header: "Avg", numeric: true, cell: (r) => <span className={upDown(r.avg)}>{signed(r.avg)}</span> },
  ];
  return <DataTable stack label={`P&L by ${label.toLowerCase()}`} columns={cols} rows={rows} rowKey={(r) => r.key}
    rowAttrs={(r) => ({ title: `${r.label ?? r.key}: ${trades(r.n)}, ${signed(r.net)} after ${m(r.charges)} of charges` })} />;
}

function RChart({ r }: { r: NonNullable<Journal["r"]> }) {
  const max = Math.max(1, ...r.buckets.map((x) => x.n));
  return (
    <BehindPart label="Against the risk">
      <div className="k-card-titlerow"><h3 className="k-sub">R-multiples</h3><Info label="About R-multiples">R is a trade's result divided by the risk you planned: the distance from the entry to your planned stop, times the quantity. A trade that lost exactly what you planned to risk is −1R. Set a stop in a trade's journal entry to include it.</Info></div>
      {r.n === 0 ? <p className="k-small k-muted">No trade has a planned stop yet. Open a trade's journal entry and set its stop to see its R.</p> : (
        <>
          <div className="j-rbars" role="img" aria-label={`R-multiples of ${r.n} trades: ${r.buckets.map((x) => `${x.label} ${x.n}`).join(", ")}`}>
            {r.buckets.map((x, i) => (
              <div key={x.label} className="j-rcol" title={`${x.label}: ${x.n} trade${x.n === 1 ? "" : "s"}`}>
                <span className="k-mono k-note">{x.n || ""}</span>
                <svg className="j-rbar" viewBox="0 0 10 100" preserveAspectRatio="none" aria-hidden="true">
                  <rect className={i < 3 ? "j-neg" : "j-pos"} x="0" width="10" y={100 - (x.n / max) * 100} height={(x.n / max) * 100} />
                </svg>
                <span className="k-note">{x.label}</span>
              </div>
            ))}
          </div>
          <p className="k-small k-muted">{r.n} of {trades(r.of)} {r.n === 1 ? "has" : "have"} a planned stop; average {r.avg != null ? rText(r.avg) : "–"}.{r.planned_rr != null ? ` Planned reward to risk from your targets: ${r.planned_rr} to 1 (${trades(r.planned_n)}); ${r.hit_target} reached the target.` : ""}</p>
        </>
      )}
    </BehindPart>
  );
}

function PaperVsReal({ j }: { j: Journal }) {
  const { fail } = useApp();
  const { m, signed } = useMoney();
  const [tag, setTag] = useState(j.tags[0] ?? "");
  const guess = (t: string) => j.links[t] ?? j.paper.find((p) => p.name.toLowerCase() === t.toLowerCase())?.id ?? "";
  const [sid, setSid] = useState(() => guess(j.tags[0] ?? ""));
  const [got, setGot] = useState<Compared | null>(null);
  useEffect(() => { setSid(guess(tag)); setGot(null); }, [tag]);   // eslint-disable-line react-hooks/exhaustive-deps
  const run = async () => {
    try {
      setGot(await api<Compared>(`/trade/journal/compare?${new URLSearchParams({ tag, session: sid })}`));
      if (j.links[tag] !== sid) api("/trade/journal/links", { method: "PUT", body: { tag, session: sid } }).catch(() => undefined);
    } catch (e) { fail(e); }
  };
  const CMP: [string, string, (v: number | null) => string][] = [["n", "Trades", (v) => String(v ?? "–")], ["win_rate", "Win rate", (v) => (v == null ? "–" : `${v}%`)],
    ["avg_win", "Average win", (v) => m(v)], ["avg_loss", "Average loss", (v) => m(v)], ["expectancy", "Expectancy", (v) => signed(v)],
    ["profit_factor", "Profit factor", (v) => (v == null ? "–" : String(v))], ["net", "P&L after costs", (v) => signed(v)],
    ["max_dd", "Worst fall", (v) => (v == null ? "–" : m(-v))], ["avg_hold_days", "Average holding (days)", (v) => (v == null ? "–" : String(v))]];
  type C = (typeof CMP)[number];
  const cols: Column<C>[] = got ? [
    { key: "l", header: "", rowHeader: true, cell: (c) => c[1] },
    { key: "real", header: `Real: ${got.tag}`, numeric: true, cell: (c) => c[2](got.real[c[0]] as number | null) },
    { key: "paper", header: `Paper: ${got.session.name}`, numeric: true, cell: (c) => c[2](got.paper[c[0]] as number | null) },
  ] : [];
  return (
    <BehindPart label="Paper vs real">
      {!j.tags.length || !j.paper.length ? (
        <p className="k-small k-muted">{!j.paper.length ? <>You have no paper sessions yet. <Link className="link" to="/paper">Paper trade a strategy</Link>, then tag</> : "Tag"} your real trades of the same setup in their journal entry to compare the two side by side.</p>
      ) : (
        <>
          <FormGrid>
            <Field label="Your setup">{(id) => <Select id={id} value={tag} onChange={setTag} options={j.tags.map((t) => ({ value: t, label: t }))} />}</Field>
            <Field label="Paper session">{(id) => <Select id={id} value={sid} onChange={setSid}
              options={[{ value: "", label: "Pick one" }, ...j.paper.map((p) => ({ value: p.id, label: `${p.name}${p.symbol ? ` · ${p.symbol}` : ""}` }))]} />}</Field>
          </FormGrid>
          <div><button type="button" className="btn" disabled={!sid} onClick={run}>Compare</button></div>
          {got && <DataTable label="Paper vs real" columns={cols} rows={CMP} rowKey={(c) => c[0]} />}
          {got && <p className="k-note">{got.note}</p>}
        </>
      )}
    </BehindPart>
  );
}

/** Columns the trades' table can add. */
const MORE = ["gross", "pct", "seg", "side", "tag", "feel", "slip", "stop", "target", "fills"];
/** Every trade, with its note a press away; or, broken down, a line for each day, setup, company or kind. */
function Trades({ j, ts, n, cut, by, setBy, picked, setCols, onEdit }: { j: Journal; /** the trades the filters keep, oldest sale first */ ts: Trade[]; n: number; cut: boolean; by: string; setBy: (v: string) => void; picked: string; setCols: (v: string) => void; onEdit: (t: Trade) => void }) {
  const phone = usePhone(), { m, signed } = useMoney(), market = j.market;
  const rows = useMemo(() => [...ts].reverse(), [ts]);
  const px = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));
  const cost = (t: Trade) => (t.entry && t.qty ? t.net / (t.entry * t.qty) * 100 : null);
  const all: Column<Trade>[] = [
    { key: "trade", header: "Trade", rowHeader: true, wrap: true, csv: (t) => t.symbol, sortValue: (t) => t.symbol, cell: (t) => (
      <><b>{t.symbol}</b>
        {/* a side the file doesn't give is said once over the table, not on every row (LIVE9B-024: the same "not in the file" on all nine rows) */}
        <span className="k-sub-line">{t.side === "long" ? "Long · " : t.side === "short" ? "Short · " : ""}{t.segment_label}{t.note.tag && <> · <b className="j-tag">{t.note.tag}</b></>}</span>
        {t.src === "practice" && <Badge dot={false}>Chart replay</Badge>}
        {t.expired && <span className="k-sub-line">Expired: counted at {money(0, t.currency)}</span>}</>) },
    { key: "in", header: "Bought", numeric: true, csv: (t) => t.entry_t, sortValue: (t) => t.entry_t, cell: (t) => <DayCell iso={t.entry_t} /> },
    { key: "exit", header: "Sold", numeric: true, csv: (t) => t.exit_t, sortValue: (t) => t.exit_t, cell: (t) => <DayCell iso={t.exit_t} /> },
    { key: "held", header: "Held", numeric: true, csv: (t) => t.hold_days, csvHeader: "Days held", sortValue: (t) => t.hold_s ?? t.hold_days * 86400, cell: (t) => <span className="j-day j-held">{holdText(t)}</span> },
    { key: "qty", header: "Quantity", numeric: true, csv: (t) => t.qty, sortValue: (t) => t.qty, cell: (t) => qtyText(t.qty) },
    { key: "px", header: "In", numeric: true, csv: (t) => t.entry, sortValue: (t) => t.entry, cell: (t) => px(t.entry) },
    { key: "out", header: "Out", numeric: true, csv: (t) => t.exit, sortValue: (t) => t.exit, cell: (t) => px(t.exit) },
    { key: "gross", header: "Before charges", numeric: true, csv: (t) => t.gross, sortValue: (t) => t.gross, cell: (t) => <span className={upDown(t.gross)}>{signed(t.gross)}</span> },
    { key: "ch", header: "Charges", numeric: true, csv: (t) => t.charges, sortValue: (t) => t.charges, cell: (t) => (
      <span title={t.charges_from === "file" ? "As your broker listed them" : t.charges_from === "mixed" ? "As your broker listed them where the file had them, else worked out at the published rates" : t.charges_from === "you" ? "As you entered them" : t.charges_from === "none" ? "None entered" : t.charges_from === "replay" ? "Worked out at the published rates when the replay was played" : "Worked out at the published rates"}>{m(t.charges, 2)}{t.no_stt && <span className="k-sub-line">no STT</span>}</span>) },
    { key: "net", header: "After charges", numeric: true, brief: phone, up: !phone, csv: (t) => t.net, sortValue: (t) => t.net, cell: (t) => <span className={upDown(t.net)}>{signed(t.net)}</span> },
    { key: "pct", header: "After charges, % of the cost", numeric: true, csv: (t) => cost(t), sortValue: cost, cell: (t) => { const v = cost(t); return v == null ? "–" : <Signed value={v}>{`${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`}</Signed>; } },
    { key: "r", header: "Against the risk", numeric: true, csv: (t) => t.r, sortValue: (t) => t.r, cell: (t) => (t.r == null ? "–" : <Signed value={t.r}>{rText(t.r)}</Signed>) },
    { key: "seg", header: "Segment", cell: (t) => t.segment_label }, { key: "side", header: "Long or short", cell: (t) => (t.side === "long" ? "Long" : t.side === "short" ? "Short" : "–") },
    { key: "tag", header: "Setup", cell: (t) => t.note.tag || "–" }, { key: "feel", header: "How you felt", wrap: true, cell: (t) => t.note.emotions?.join(", ") || "–" }, { key: "slip", header: "Mistakes", wrap: true, cell: (t) => t.note.mistakes?.join(", ") || "–" },
    { key: "stop", header: "Planned stop", numeric: true, csv: (t) => t.note.stop ?? null, sortValue: (t) => t.note.stop ?? null, cell: (t) => px(t.note.stop) }, { key: "target", header: "Planned target", numeric: true, csv: (t) => t.note.target ?? null, sortValue: (t) => t.note.target ?? null, cell: (t) => px(t.note.target) },
    { key: "fills", header: "Fills", numeric: true, csv: (t) => t.fills, sortValue: (t) => t.fills, cell: (t) => t.fills },
    { key: "note", header: "", action: true, cell: (t) => <button type="button" className="btn quiet sm" onClick={() => onEdit(t)} aria-label={`Journal: ${t.symbol} ${when(t.exit_t)}`}>{Object.keys(t.note).length ? "Edit" : "Note"}</button> },
  ];
  // a column with nothing in it on any row waits under Columns: until a trade has a planned stop, "Against the risk" was a dash in every row
  const extra = ts.some((t) => t.r != null) ? MORE : ["r", ...MORE];
  const cols = shownColumns(all, picked, extra), noStt = rows.filter((t) => t.no_stt).length, view = VIEWS.find(([k]) => k === by), label = view?.[1] ?? "";
  const breakPick = <Pick label="Break the P&L down by" value={view ? by : ""} fallback="" onChange={setBy} options={[{ value: "", label: "Nothing" }, ...VIEWS.map(([k, l]) => ({ value: k, label: l }))]} />;
  const head = { id: "trades", testId: "j-trades", label: "Every trade", title: "Every trade", note: `${n.toLocaleString("en-IN")} closed` };
  if (view) return (
    <Box {...head} tools={breakPick}>
      {!j.breakdowns ? <Locked plan={j.plan_name} what="Breakdowns by day, time of day, setup, instrument and holding time, and R-multiples" /> : <BreakdownTable rows={cut ? breakBy(ts, by) : j.breakdowns[by] ?? []} label={label} />}
      {by === "hour" && j.breakdowns && <p className="k-note">Same-day trades with times in the file, by the hour they were entered ({tzLabel(marketTz(market.toUpperCase()))}).</p>}
    </Box>
  );
  return (
    <Box {...head} tools={<>{breakPick}<ColumnPick all={all} value={picked} onChange={setCols} extra={extra} /><CsvButton name="journal trades" label="Trades" columns={cols} rows={rows} /></>}>
      {rows.some((t) => t.side !== "long" && t.side !== "short") && <p className="k-note" data-testid="j-no-side">{rows.every((t) => t.side !== "long" && t.side !== "short") ? "Your files don't say whether these trades were long or short" : "Trades with no Long or Short under them: your file doesn't say which they were"}. Add it with Note on a trade.</p>}
      {/* site87 (owner: no "Show more"): every trade, the table a block sized to the screen that scrolls inside itself */}
      <DataTable stack compact={phone} label="Trades" columns={cols} rows={rows} rowKey={(t) => t.id} empty="No trade matches that." />
      {noStt > 0 && <p className="k-note" data-testid="j-no-stt">{noStt === 1 ? "1 delivery trade has" : `${noStt.toLocaleString("en-IN")} delivery trades have`} charges, as your broker's file listed them, below the STT alone (0.1% of the purchase and of the sale): the file leaves STT out, so {noStt === 1 ? "its charges are" : "their charges are"} understated here and in the charges check.</p>}
      {j.overlap > 0 && <p className="k-note">{j.overlap} tax P&amp;L line{j.overlap === 1 ? " is" : "s are"} left out: your tradebook has the same trades, with their times.</p>}
      {j.count > j.trades.length && <p className="k-note">The latest {j.trades.length.toLocaleString("en-IN")} trades are listed; {cut ? "the filters look through these" : `the stats count all ${j.count.toLocaleString("en-IN")}`}.</p>}
    </Box>
  );
}

/** The tax report's F&O, commodity and currency, kept there as totals for each financial year. */
function TaxTotals({ rows }: { rows: TaxTotal[] }) {
  const { m, signed } = useMoney();
  const cols: Column<TaxTotal>[] = [
    { key: "fy", header: "Year", rowHeader: true, cell: (r) => fyLabel(r.fy) },
    { key: "seg", header: "Segment", cell: (r) => r.label },
    { key: "n", header: "Trades", numeric: true, cell: (r) => r.trades.toLocaleString("en-IN") },
    { key: "pnl", header: "Before charges", numeric: true, cell: (r) => <span className={upDown(r.pnl)}>{signed(r.pnl)}</span> },
    { key: "ch", header: "Charges", numeric: true, cell: (r) => m(r.charges) },
    { key: "net", header: "After charges", numeric: true, cell: (r) => <span className={upDown(r.net)}>{signed(r.net)}</span> },
    { key: "to", header: "Turnover", numeric: true, cell: (r) => m(r.turnover) },
  ];
  return (
    <div className="k-stack k-tight">
      <DataTable stack label="Totals from your tax report" columns={cols} rows={rows} rowKey={(r) => `${r.fy}-${r.seg}`} />
      <p className="k-note">Totals per year as in your <Link className="link" to="/tax-report">tax report</Link>, which keeps F&amp;O, commodity and currency as one figure for each financial year, not trade by trade: they can't be paired into round trips here, so they aren't counted in the stats above. Upload the tax P&amp;L's trade-by-trade files to count them.</p>
    </div>
  );
}

function OpenList({ j }: { j: Journal }) {
  const { signed } = useMoney();
  return (
    <BehindPart label="Not counted yet">
      {j.open.length > 0 && <Rows label="Still open in your files">{j.open.slice(0, 20).map((o, i) => <BoxRow key={i} icon="clock" tint="orange" name={o.symbol} tags={<Tag>{o.side}</Tag>} value={qtyText(o.qty)} under={o.realised ? `${signed(o.realised)} on the part closed` : undefined}>since {day(o.since)}</BoxRow>)}</Rows>}
      {j.open.length > 0 && <p className="k-note">Still open in your files, so not a closed trade yet.</p>}
      {j.unmatched.length > 0 && <Rows label="Sold with no purchase in your files">{j.unmatched.slice(0, 20).map((o, i) => <BoxRow key={i} icon="question" tint="grey" name={o.symbol} />)}</Rows>}
      {j.unmatched.length > 0 && <p className="k-note">Sold with no purchase in your files: bought before the earliest file, or moved in from another account. Upload the older tradebook to pair them.</p>}
    </BehindPart>
  );
}

function NoteEditor({ j, t, onClose, onSaved }: { j: Journal; t: Trade; onClose: () => void; onSaved: (x: Journal, said?: string) => void }) {
  const { fail } = useApp();
  const { m, signed } = useMoney();
  const n = t.note;
  const [tag, setTag] = useState(n.tag ?? "");
  const [notes, setNotes] = useState(n.notes ?? "");
  const [links, setLinks] = useState((n.links ?? []).join("\n"));
  const [emo, setEmo] = useState<string[]>(n.emotions ?? []);
  const [mis, setMis] = useState<string[]>(n.mistakes ?? []);
  const [stop, setStop] = useState(n.stop != null ? String(n.stop) : "");
  const [target, setTarget] = useState(n.target != null ? String(n.target) : "");
  const [side, setSide] = useState<"" | "long" | "short">(n.side ?? "");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const toggle = (list: string[], set: (x: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const num = (v: string) => { const x = Number(v.replace(/,/g, "")); return v.trim() && Number.isFinite(x) && x > 0 ? x : null; };
  const own = t.src === "manual" || t.src === "practice";
  // a stop or target on the wrong side of the entry is said under its box, not saved and ignored (DB-043); the server
  // checks the same (journal.plan_problem)
  const dir = side || t.side;
  const at = t.entry.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  const sv = num(stop), tv = num(target);
  const stopBad = sv != null && dir && (dir === "long" ? sv >= t.entry : sv <= t.entry) ? `A ${dir}'s planned stop goes ${dir === "long" ? "below" : "above"} its entry of ${at}.` : null;
  const tgtBad = tv != null && dir && (dir === "long" ? tv <= t.entry : tv >= t.entry) ? `A ${dir}'s planned target goes ${dir === "long" ? "above" : "below"} its entry of ${at}.` : null;
  const save = async () => {
    if (stopBad || tgtBad) return;
    setBusy(true);
    try {
      onSaved(await api<Journal>(`/trade/journal/trades/${encodeURIComponent(t.id)}/note`, { method: "PUT", body: {
        tag, notes, links: links.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 5), emotions: emo, mistakes: mis,
        stop: sv, target: tv, side: side || null } }), "Saved.");     // said once it's kept (DB-043: no word after Save)
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const del = async () => {
    setAsking(false);
    if (busy) return;
    setBusy(true);
    try { onSaved(await api<Journal>(`/trade/journal/trades/${encodeURIComponent(t.id)}`, { method: "DELETE" })); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Journal: ${t.symbol}`} onClose={onClose} wide>
      <div className="k-stack">
        <p className="k-small k-muted">{when(t.entry_t)} → {when(t.exit_t)} · {qtyText(t.qty)} · <Signed value={t.net}>{signed(t.net)}</Signed> after {m(t.charges, 2)} of charges</p>
        <FormGrid>
          <Field label="Setup or strategy" value={tag} maxLength={40} list="j-tags" placeholder="Opening range breakout" onChange={(e) => setTag(e.target.value)} />
          {t.src === "pnl" && (
            <Field label="Long or short">{(id) => <Select id={id} value={side} onChange={(v) => setSide(v as "" | "long" | "short")}
              options={[{ value: "", label: "Not in the file" }, { value: "long", label: "Long (bought first)" }, { value: "short", label: "Short (sold first)" }]} />}</Field>
          )}
          <Field label="Planned stop" inputMode="decimal" value={stop} error={stopBad} placeholder={String(Math.round(t.entry * (dir === "short" ? 1.02 : 0.98) * 100) / 100)} onChange={(e) => setStop(e.target.value)} />
          <Field label="Planned target" inputMode="decimal" value={target} error={tgtBad} onChange={(e) => setTarget(e.target.value)} />
        </FormGrid>
        <datalist id="j-tags">{j.tags.map((x) => <option key={x} value={x} />)}</datalist>
        <Field label="Notes" wide>{(id) => <textarea id={id} className="k-textarea" value={notes} maxLength={2000} onChange={(e) => setNotes(e.target.value)} placeholder="Why you took it, what happened" />}</Field>
        <Field label="Screenshots or links (one per line, up to 5)" wide>{(id) => <textarea id={id} className="k-textarea short" value={links} rows={2} onChange={(e) => setLinks(e.target.value)} placeholder="https://…" />}</Field>
        <div className="k-stack k-tight">
          <span className="k-small k-muted"><b>How you felt</b></span>
          <ChipSet label="How you felt" options={j.emotions.map((x) => ({ value: x, label: x }))} on={emo} onToggle={(v) => toggle(emo, setEmo, v)} />
        </div>
        <div className="k-stack k-tight">
          <span className="k-small k-muted"><b>Mistakes</b></span>
          <ChipSet label="Mistakes" options={j.mistakes.map((x) => ({ value: x, label: x }))} on={mis} onToggle={(v) => toggle(mis, setMis, v)} />
        </div>
        <div className="k-row j-spread">
          <button type="button" className="btn" disabled={busy || !!stopBad || !!tgtBad} onClick={save}>Save</button>
          <button type="button" className="btn quiet sm danger" onClick={() => setAsking(true)}><Trash size={16} />{own ? "Delete trade" : "Remove trade"}</button>
        </div>
      </div>
      {asking && (
        <ConfirmDialog title={own ? "Delete this trade?" : "Leave this trade out of the journal?"} confirmLabel={own ? "Delete trade" : "Remove trade"} onConfirm={del} onClose={() => setAsking(false)}>
          {own ? "Its journal entry goes with it. This can't be undone." : "You can show removed trades again at the foot of the page."}
        </ConfirmDialog>
      )}
    </Modal>
  );
}

const ADD_SEGMENTS = [{ value: "eq", label: "Equity" }, { value: "fut", label: "Futures" }, { value: "opt", label: "Options" }, { value: "com", label: "Commodity" },
  { value: "cur", label: "Currency" }, { value: "us", label: "US stocks (dollars)" }, { value: "crypto", label: "Crypto (dollars)" }];

/** The day a new trade defaults to, by the market it is in: India's, New York's, or UTC's for crypto. */
const dayFor = (segment: string) => dayIn(new Date(), segment === "us" ? ET : segment === "crypto" ? "UTC" : IST) ?? "";
/** A segment change keeps the form, and moves a date that is still the old market's "today" to the new market's. */
function moveSegment<T extends { segment: string; entry_date: string; exit_date: string }>(f: T, segment: string): T {
  const was = dayFor(f.segment), now = dayFor(segment);
  return { ...f, segment, entry_date: f.entry_date === was ? now : f.entry_date, exit_date: f.exit_date === was ? now : f.exit_date };
}

function AddTrade({ onClose, onSaved }: { onClose: () => void; onSaved: (x: Journal, segment: string) => void }) {
  const { fail, notify } = useApp();
  // the Indian segments come first; picking US stocks or crypto moves a still-default date to that market's day. Never a
  // day ahead of the reader's own (DB-044: on a Saturday evening outside India it offered Sunday, "tomorrow")
  const local = dayIn(new Date(), Intl.DateTimeFormat().resolvedOptions().timeZone) ?? istToday();
  const today = [istToday(), local].sort()[0];
  const [f, setF] = useState({ symbol: "", segment: "eq", side: "long", entry_date: today, entry_time: "", exit_date: today, exit_time: "", qty: "", entry_price: "", exit_price: "", charges: "" });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const abroad = f.segment === "us" || f.segment === "crypto";
  // times are the exchange's own clock: India's for the Indian segments, New York's for US stocks
  const zone = f.segment === "us" ? tzLabel(ET) : f.segment === "crypto" ? undefined : tzLabel(IST);
  // what's missing is said under its own box, not only in a toast (R5O-029)
  const [bad, setBad] = useState<Partial<Record<"symbol" | "qty" | "entry_price" | "exit_price" | "entry_date" | "exit_date", string>>>({});
  const save = async () => {
    const n = (v: string) => Number(v.replace(/,/g, ""));
    const price = (v: string) => (!v.trim() ? "Enter the price." : !(Number.isFinite(n(v)) && n(v) > 0) ? "Enter a price above 0." : undefined);
    const problems = { symbol: f.symbol.trim() ? undefined : "Enter the symbol.", qty: n(f.qty) > 0 ? undefined : "Enter a quantity above 0.",
      entry_price: price(f.entry_price), exit_price: price(f.exit_price),
      // a day ahead of today, or an entry after the exit, is said under its box (LIVE10B-008: an entry on 20 Nov, after a 17 Nov exit, said nothing)
      entry_date: f.entry_date > today ? "This day hasn't come yet." : f.entry_date > f.exit_date ? "The entry is after the exit." : undefined,
      exit_date: f.exit_date > today ? "This day hasn't come yet." : undefined };
    setBad(problems);
    if (problems.entry_date || problems.exit_date) { notify("Check the dates."); return; }
    if (Object.values(problems).some(Boolean)) { notify("Fill in the symbol, quantity and both prices."); return; }
    setBusy(true);
    try {
      onSaved(await api<Journal>("/trade/journal/trades", { method: "POST", body: {
        ...f, qty: n(f.qty), entry_price: n(f.entry_price), exit_price: n(f.exit_price), charges: f.charges.trim() ? n(f.charges) : null,
        entry_time: f.entry_time || null, exit_time: f.exit_time || null } }), f.segment);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <Modal title="Add a trade" onClose={onClose}>
      <div className="k-stack">
        <FormGrid>
          {/* a short example in the box, the option's form in the (i) (DB-044: the placeholder was cut off) */}
          <Field label="Symbol" error={bad.symbol} value={f.symbol} maxLength={40} placeholder={abroad ? (f.segment === "us" ? "AAPL" : "BTCUSD") : "INFY"}
            infoLabel="How to write a contract" info={abroad ? undefined : "A share's symbol (INFY), or a contract's as your broker writes it: NIFTY26OCT25000CE for an option, NIFTY26OCTFUT for a future."} onChange={set("symbol")} />
          <Field label="Segment">{(id) => <Select id={id} value={f.segment} onChange={(v) => setF(moveSegment(f, v))} options={ADD_SEGMENTS} />}</Field>
          <Field label="Long or short">{(id) => <Select id={id} value={f.side} onChange={(v) => setF({ ...f, side: v })} options={[{ value: "long", label: "Long (bought first)" }, { value: "short", label: "Short (sold first)" }]} />}</Field>
          <Field label="Quantity" error={bad.qty} inputMode="decimal" value={f.qty} onChange={set("qty")} />
          <DateField label="Entry date" value={f.entry_date} max={today} error={bad.entry_date} onChange={(d) => set("entry_date")({ target: { value: d } })} />
          <Field label="Entry time" optional>{(id) => <TimeInput id={id} label="Entry time" zone={zone} value={f.entry_time} onChange={(v) => setF({ ...f, entry_time: v })} allowEmpty />}</Field>
          <Field label="Entry price" error={bad.entry_price} inputMode="decimal" value={f.entry_price} onChange={set("entry_price")} />
          <DateField label="Exit date" value={f.exit_date} max={today} error={bad.exit_date} onChange={(d) => set("exit_date")({ target: { value: d } })} />
          <Field label="Exit time" optional>{(id) => <TimeInput id={id} label="Exit time" zone={zone} value={f.exit_time} onChange={(v) => setF({ ...f, exit_time: v })} allowEmpty />}</Field>
          <Field label="Exit price" error={bad.exit_price} inputMode="decimal" value={f.exit_price} onChange={set("exit_price")} />
          <Field label={abroad ? "Charges ($)" : "Charges (₹)"} optional inputMode="decimal" value={f.charges} onChange={set("charges")}
            info={abroad ? "No charges are worked out for US stocks or crypto: enter what your broker or exchange charged, or leave it empty for none." : "Worked out at the published rates when left empty."} />
        </FormGrid>
        {abroad && <p className="k-note">{f.segment === "us" ? "US stocks" : "Crypto"} are kept as their own market, in dollars: their stats are worked out apart from your Indian trades.</p>}
        <div><button type="button" className="btn" disabled={busy} onClick={save}>Add trade</button></div>
      </div>
    </Modal>
  );
}

function Settings({ j, onClose, onSaved }: { j: Journal; onClose: () => void; onSaved: (x: Journal) => void }) {
  const { fail } = useApp();
  const [cap, setCap] = useState(j.settings.capital != null ? String(j.settings.capital) : "");
  const [del, setDel] = useState(String(j.settings.brokerage_delivery));
  const [oth, setOth] = useState(String(j.settings.brokerage_other));
  const save = async () => {
    const n = (v: string) => Number(v.replace(/,/g, ""));
    try {
      onSaved(await api<Journal>("/trade/journal/settings", { method: "PUT", body: {
        capital: cap.trim() ? n(cap) : null, brokerage_delivery: n(del) || 0, brokerage_other: Number.isFinite(n(oth)) ? n(oth) : 20 } }));
    } catch (e) { fail(e); }
  };
  const field = (label: string, value: string, set: (v: string) => void, extra?: { optional?: boolean; info?: ReactNode; placeholder?: string }) =>
    <Field label={label} inputMode="decimal" value={value} onChange={(e) => set(e.target.value)} {...extra} wide />;
  return (
    <Modal title="Money and brokerage" onClose={onClose}>
      <div className="k-stack">
        {field("Trading capital (₹)", cap, setCap, { optional: true, placeholder: "5,00,000", info: "Shows the worst fall and the bad-luck drawdown as a % of it." })}
        {field("Brokerage on a delivery order (₹)", del, setDel)}
        {field("Brokerage on an intraday, F&O, commodity or currency order (₹)", oth, setOth, { info: "A flat amount on each line of a tradebook, whatever its size. A broker that charges 0.03% up to ₹20 charges less on a small order: enter what you usually pay. Tax P&L lines keep the charges your broker listed." })}
        {/* DB-044: these are rupees for Indian trades; US stocks and crypto keep the charges entered with them */}
        <p className="k-note">These apply to your Indian trades. A delivery sale also pays the depository (DP) charge of ₹15.34 a stock a day. US stocks and crypto use the charges you enter with each trade.</p>
        <div><button type="button" className="btn" onClick={save}>Save</button></div>
      </div>
    </Modal>
  );
}
