import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { changeDay } from "../lib/freeChange";
import { Link, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { aFile, ago, dateOnly, inr, price, qty as qtyText, signTone } from "../lib/format";
import { fileLine } from "../lib/fileLine";
import { Download, Lock, Trash, Upload, Wallet } from "../components/Icons";
import { track } from "../lib/analytics";
import { InputsPanel } from "../components/TaxIncome";
import { Card, CardHead, ConfirmDialog, DataTable, EmptyState, ErrorState, Notice, Seg, UploadButton, type Column, UploadProblem, usePhone, useUploadProblem } from "../components/kit";
import { fyRole, movedYearNote, openFy, otherYears, taxYearEmpty, yearHasTrades } from "../lib/fy";
import { useAskedFy, useTellFy } from "../lib/useFy";
import { download as saveFile } from "../lib/share";
import { TaxesPaidCard } from "../components/TaxesPaid";
import { FiledReturnCard } from "../components/FiledReturn";
import { SlimRow } from "../components/kit/blocks";
import { MemberScope } from "../components/MemberScope";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns, useOpenRow } from "../components/viz";
import { taxFigure } from "../lib/moneyHome";
import { brokersIn, daysHeld, GAIN_SPEC, kindsIn, passes, sorted, TAX_DAYS, TAX_FILTERS, TAX_GAINS, TAX_GROUPS, TAX_SORTS, TAX_TERMS, TAX_TONES, TAX_VIEW, usable, type TaxLook } from "../lib/taxPicture";
import { fundSalesLine, lossesBrought, lossLines, notCounted, paidSaid, rateText, type Inputs, type Lot, type Report, type Sale, type Year } from "../lib/taxReport";
import { TYPED, useViewState } from "../lib/viewState";
import { GainsTaxed, useAdvanceYear, YourTax } from "./money/TaxYear";
import { TaxSales } from "./money/TaxSales";
import { BelowCost, ByRate, FundsAndUs, IntradayFno, LossesUsed, RATE_COLS, StepByStep, ToCheck } from "./money/TaxParts";

/* /tax-report: capital gains on shares and funds from the tradebooks you upload, matched first in, first out, with the
 * exemption and set-off, F&O and intraday kept apart, and the year's total tax estimate. Estimates, never advice.
 * Rebuilt to the approved design on 30 Dec 2026: the year's tax as one sum with the next payment, how the gains are taxed, one list of sales (money/TaxYear.tsx, money/TaxSales.tsx),
 * and the rest of the report in boxes that open in place (money/TaxParts.tsx). */

type Problem = { line: number | null; text: string; reason: string };
type Skipped = { name: string; reason: string };
type Check = { section: string; file: number | null; summary: number | null; ok: boolean; what?: "pnl" | "turnover" };
type BizReply = { lines: number; added: number; replaced: number; same: number; overlap?: number; years: number[] };
type ImportReply = {
  broker: string; kind: "trades" | "pnl" | "business"; read: number; added: number; duplicates: number; over_limit: number; problems: Problem[]; problem_count: number;
  not_listed: string[]; skipped: Skipped[]; check: Check[]; files: { name: string; section: string; lines: number }[]; report: Report;
  business: BizReply; picked?: number;
};

const MAX_MB = 10;          // a file, the server's cap too
const FNO_MB = 20;          // an F&O, commodity or currency file on its own (by its name), the server's cap too
const MAX_TOTAL_MB = 25;    // everything picked at once
const isBusiness = (name: string) => !/\.zip$/i.test(name) && /f\s*&\s*o|(^|[^a-z])fno([^a-z]|$)|futures|options|derivative|commodit|currenc/i.test(name);
const capMb = (name: string) => (isBusiness(name) ? FNO_MB : MAX_MB);
const BROKERS = "Zerodha (Console tradebook, or the tax P&L ZIP as it downloads), Groww, Upstox, Angel One, ICICI Direct and HDFC Securities";
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };

/** Several files' replies as one: counts added up, lists joined. */
function combine(a: ImportReply | null, b: ImportReply): ImportReply {
  if (!a) return b;
  return {
    ...b, picked: (a.picked ?? 1) + 1, read: a.read + b.read, added: a.added + b.added, duplicates: a.duplicates + b.duplicates,
    over_limit: b.over_limit, problems: [...a.problems, ...b.problems].slice(0, 200), problem_count: a.problem_count + b.problem_count,
    not_listed: [...new Set([...a.not_listed, ...b.not_listed])], skipped: [...a.skipped, ...b.skipped], check: [...a.check, ...b.check], files: [...a.files, ...b.files],
    business: {
      lines: a.business.lines + b.business.lines, added: a.business.added + b.business.added, replaced: a.business.replaced + b.business.replaced,
      same: a.business.same + b.business.same, overlap: (a.business.overlap ?? 0) + (b.business.overlap ?? 0), years: [...new Set([...a.business.years, ...b.business.years])].sort(),
    },
  };
}

/** The year to open on: the one already open if it has sales, else the Money pages' shared year (the year being filed,
 * lib/fy), or the latest year with trades when that one has none (`from`: the year it moved from, said in one line). */
const hasTrades = (y: Year) => yearHasTrades(y);
function bestYear(r: Report, cur: number | null, asked: number | null): { fy: number; from: number | null } {
  const open = r.years.find((y) => y.fy === cur);
  if (open && hasTrades(open)) return { fy: open.fy, from: null };
  return openFy(r.years.map((y) => y.fy), r.current_fy, (fy) => r.years.some((y) => y.fy === fy && hasTrades(y)), undefined, cur == null ? asked : null);
}

const vals = (o: { value: string }[], typed?: boolean) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
const TAX_ALLOWED = { term: vals(TAX_TERMS), regime: ["", "new", "old"], gain: vals(TAX_GAINS, true), days: vals(TAX_DAYS, true), group: vals(TAX_GROUPS), sort: vals(TAX_SORTS), tone: vals(TAX_TONES) };
const SALE_EXTRA = ["broker"];

/** LIVE14B-008: what the report showed on this browser's last visit (a picture, and the "Prices as of" pill), so the first frame holds their place. With
 * nothing kept the picture's place is held (most visits are by someone with trades) and the pill's is not: whichever way the first guess is wrong, the page moves by one
 * line at most. A visit with none forgets it. */
const HOLD_KEY = "stratlab.tax.hold.v1";
export function taxHold(): { head: boolean; pill: boolean } {
  try {
    const v = JSON.parse(localStorage.getItem(HOLD_KEY) ?? "null");
    return v && typeof v === "object" ? { head: v.head !== false, pill: v.pill !== false } : { head: true, pill: false };
  } catch { return { head: true, pill: false }; }
}
function keepTaxHold(v: { head: boolean; pill: boolean }) {
  try { localStorage.setItem(HOLD_KEY, JSON.stringify(v)); } catch { /* a private window: the first guess again next time */ }
}

function TaxReportPageInner() {
  const { fail, notify, me } = useApp();
  // FREE-TIER: the report on screen is for everyone; its CSV and PDF downloads are Basic's (a Free account in its grace still has them)
  const canExport = me?.plan_info?.features?.tax_export !== false;
  const [rep, setRep] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fy, setFy] = useState<number | null>(null);
  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const [mode, setMode] = useState<"add" | "replace">("add");
  const [replacing, setReplacing] = useState<File[] | null>(null);       // files that would replace the stored trades, asked first (LIVE10B-032)
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportReply | null>(null);
  const [asking, setAsking] = useState(false);
  const [getting, setGetting] = useState<"csv" | "xlsx" | "pdf" | null>(null);
  const [uploading, setUploading] = useState(false), [income, setIncome] = useState(false), [saving, setSaving] = useState(false);      // the title row's boxes
  // what was looked at once (the other regime's tax, a stock's name) isn't kept for the next visit
  const { view: look, set, reset } = useViewState<TaxLook>("tax", TAX_VIEW, TAX_ALLOWED, ["q", "regime"]);
  const phone = usePhone(), { hash } = useLocation();

  const tellFy = useTellFy(), asked = useAskedFy();         // a link's year ("?fy=2025", as in tax tools) is the year it opens on
  const open = useCallback((r: Report, cur: number | null) => {
    const b = bestYear(r, cur, asked);
    if (b.fy !== cur) setMovedFrom(b.from);
    return b.fy;
  }, [asked]);
  const show = useCallback((r: Report) => { setRep(r); setFy((cur) => open(r, cur)); }, [open]);
  const load = useCallback(() => {
    setError(null);
    api<Report>("/tax").then(show).catch((e) => { setError(e instanceof Error ? e.message : "Your tax report couldn't be read."); fail(e); });
  }, [show, fail]);
  useEffect(() => { load(); }, [load]);

  const { problem, clear: clearProblem, refused } = useUploadProblem();     // a refused file's reason stays beside the upload (RC6-010)
  const pick = async (files: FileList | null, reset: () => void) => {
    const all = Array.from(files ?? []);
    if (!all.length) return;
    if (all.reduce((n, f) => n + f.size, 0) > MAX_TOTAL_MB * 1024 * 1024) {
      notify(`Those files come to more than ${MAX_TOTAL_MB} MB together. Upload a few at a time.`);
      reset();
      return;
    }
    const list = all.filter((f) => f.size <= capMb(f.name) * 1024 * 1024);
    for (const f of all) if (f.size > capMb(f.name) * 1024 * 1024) notify(`${f.name} is larger than ${capMb(f.name)} MB. Split it by year (or quarter) and upload each one.`);
    if (!list.length) { reset(); return; }
    // "Start again" over stored trades is asked first, as holdings asks (LIVE10B-032: every trade went at once with no question)
    if (mode === "replace" && (rep?.trades ?? 0) > 0) { reset(); setReplacing(list); return; }
    await send(list);
    reset();
  };
  const send = async (list: File[]) => {
    setBusy(true); clearProblem();
    let got: ImportReply | null = null;
    try {
      for (const [i, f] of list.entries()) {
        // the file itself is the body; with several files, only the first one replaces: the rest are added to it
        const q = new URLSearchParams({ filename: f.name.slice(0, 200), mode: i === 0 ? mode : "add" });
        const one = await api<ImportReply>(`/tax/import?${q}`, { method: "POST", file: f });
        got = combine(got, one);
        track("tax file imported", { rows: one.added, method: mode, zip: /\.zip$/i.test(f.name) });
      }
    } catch (e) { if (!refused(e)) fail(e); } finally {
      // a later file that failed doesn't hide the files before it: those are stored, so the page shows them, then the error stands
      if (got) { setResult(got); setRep(got.report); setFy(open(got.report, null)); setMode("add"); setUploading(false); }
      setBusy(false);
    }
  };

  const download = async (format: "csv" | "xlsx" | "pdf") => {
    if (fy == null) return;
    setGetting(format);
    try {
      const r = await api<Response>(`/tax/export?fy=${fy}&format=${format}`, { raw: true });
      saveFile(await r.blob(), `stratlab-tax-FY-${fy}-${String(fy + 1).slice(2)}.${format}`);      // MONEY-3: the one save helper
      setSaving(false);
    } catch (e) { fail(e); } finally { setGetting(null); }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api("/tax", { method: "DELETE" });
      setResult(null);
      show(await api<Report>("/tax"));
      notify("Your tax data is deleted.");
    } catch (e) { fail(e); } finally { setBusy(false); setAsking(false); }
  };

  const setFmv = async (symbol: string, value: number | null) => {
    try { show(await api<Report>("/tax/fmv", { method: "PUT", body: { symbol, fmv: value } })); notify(value ? `${symbol}: 31 Jan 2018 price saved.` : `${symbol}: back to the looked-up price.`); }
    catch (e) { fail(e); }
  };

  const saveInputs = async (year: number, v: Omit<Inputs, "saved">) => {
    try { show(await api<Report>("/tax/inputs", { method: "PUT", body: { fy: year, ...v } })); setIncome(false); notify("Saved. The estimate is updated."); track("tax inputs saved", { regime: v.regime, age: v.age, resident: v.resident }); }
    catch (e) { fail(e); }
  };

  const y = useMemo(() => rep?.years.find((x) => x.fy === fy) ?? null, [rep, fy]);
  const name = (k: string) => rep?.names[k]?.symbol ?? k;
  const has = !!rep && (rep.trades > 0 || rep.business_lines > 0 || (rep.mf?.count ?? 0) > 0);
  const [hold] = useState(taxHold);
  useEffect(() => { if (rep) keepTaxHold({ head: has, pill: !!rep.below_cost.open }); }, [rep, has, y]);
  // a link to the income boxes ("#tax-inputs", from Tax tools too) opens them
  useEffect(() => { if (hash === "#tax-inputs" && rep) setIncome(true); }, [hash, rep]);

  const rows = useMemo(() => y?.rows ?? [], [y]), f = useMemo(() => usable(look, rows), [look, rows]);
  const label = useCallback((k: string) => rep?.names[k]?.symbol ?? k, [rep]);
  const left = useMemo(() => sorted(rows.filter((r) => passes(r, f, `${label(r.key)} ${rep?.names[r.key]?.name ?? ""}`)), f.sort, label), [rows, f, label, rep]);
  const narrowed = TAX_FILTERS.some((k) => f[k] !== TAX_VIEW[k]), clear = () => reset([...TAX_FILTERS]), off = (k: (typeof TAX_FILTERS)[number]) => () => set({ [k]: "" });

  const brokers = brokersIn(rows), kinds = kindsIn(rows);
  const allSaleCols: Column<Sale & { i: number }>[] = [
    // LIVE21B-012: a fund's long name wraps, two lines at most on a laptop (all of it in its title and on a phone's card), so it never holds the table wider than its card
    { key: "stock", header: "Stock", rowHeader: true, wrap: true, csv: (r) => name(r.key), cell: (r) => (
      <><span className="tax-name" title={name(r.key)}><b>{name(r.key)}</b></span>{rep?.kinds?.[r.key] && <> <span className="badge kind-etf">{rep.kinds[r.key]}</span></>}{r.bonus && <span className="k-note"> bonus</span>}
        {r.gf === "applied" && <span className="k-note"> grandfathered</span>}{r.gf === "missing" && <span className="k-note k-down"> 31 Jan 2018 price missing</span>}</>) },
    { key: "bought", header: "Bought", numeric: true, tight: false, sortValue: (r) => r.bought, csv: (r) => r.bought, cell: (r) => dateOnly(r.bought) },
    { key: "sold", header: "Sold", numeric: true, line: true, sortValue: (r) => r.sold, csv: (r) => r.sold, cell: (r) => dateOnly(r.sold) },
    { key: "qty", header: "Quantity", numeric: true, narrow: false, sortValue: (r) => r.qty, csv: (r) => r.qty, cell: (r) => qtyText(r.qty) },
    { key: "each", header: "Cost a share", numeric: true, sortValue: (r) => r.cost / (r.qty || 1), csvHeader: "Cost a share (₹)", csv: (r) => Math.round(r.cost / (r.qty || 1) * 100) / 100, cell: (r) => <>{price(r.cost / (r.qty || 1), "INR")}<span className="k-sub-line">{inr(r.cost)} in all</span></> },
    { key: "price", header: "Sale price", numeric: true, tight: false, sortValue: (r) => r.sale / (r.qty || 1), csvHeader: "Sale price a share (₹)", csv: (r) => Math.round(r.sale / (r.qty || 1) * 100) / 100, cell: (r) => <>{price(r.sale / (r.qty || 1), "INR")}<span className="k-sub-line">{inr(r.sale)} in all</span></> },
    { key: "gain", header: "Gain or loss", numeric: true, up: true, brief: true, sortValue: (r) => r.gain, csvHeader: "Gain or loss (₹)", csv: (r) => r.gain, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
    { key: "term", header: "Term", line: true, csv: (r) => (r.term === "LT" ? "Long-term" : "Short-term"), cell: (r) => <><span className="nowrap">{r.term === "LT" ? "Long-term" : "Short-term"}</span><span className="k-sub-line">{rateText(r.rate)}{r.rate == null ? " rate" : ""}</span></> },
    { key: "days", header: "Days held", numeric: true, narrow: false, sortValue: daysHeld, csv: daysHeld, cell: (r) => daysHeld(r).toLocaleString("en-IN") },
    ...(brokers.length ? [{ key: "broker", header: "Broker", csv: (r: Sale) => r.broker ?? "", cell: (r: Sale) => r.broker ?? "–" }] : []),
    { key: "cost", header: "Cost", csvOnly: true, csvHeader: "Cost with charges (₹)", csv: (r) => r.cost, cell: (r) => inr(r.cost) },
    { key: "sale", header: "Sale", csvOnly: true, csvHeader: "Sale after charges (₹)", csv: (r) => r.sale, cell: (r) => inr(r.sale) },
    { key: "rate", header: "Rate", csvOnly: true, csv: (r) => rateText(r.rate), cell: (r) => rateText(r.rate) },
  ];
  const saleCols = shownColumns(allSaleCols, f.cols, SALE_EXTRA), shownCols = new Set(saleCols.map((c) => c.key)), listed = useMemo(() => left.map((r, i) => ({ ...r, i })), [left]);
  const lotCols: Column<Lot & { i: number }>[] = [
    { key: "stock", header: "Stock", rowHeader: true, cell: (r) => <><Link className="link" to={`/research/IN/${encodeURIComponent(r.key)}`}><b>{name(r.key)}</b></Link>{r.bonus && <span className="k-note"> bonus</span>}</> },
    { key: "loss", header: "Below cost by", numeric: true, csvHeader: "Below cost by (₹)", csv: (r) => r.loss, cell: (r) => <span className="k-down">{inr(r.loss)}{r.loss_pct != null && <span className="k-note"> {r.loss_pct.toFixed(1).replace("-", "\u2212")}%</span>}</span> },
    // one minus sign with the rupees, and a separator in the days (LIVE10B-033: "-19.5%" beside "−₹1,168", "1042 days")
    { key: "held", header: "Held", numeric: true, cell: (r) => `${r.days.toLocaleString("en-IN")} day${r.days === 1 ? "" : "s"}` },
    { key: "term", header: "Term today", cell: (r) => (r.term === "LT" ? "Long-term" : <>Short-term<span className="k-sub-line">long-term from {dateOnly(r.long_from)}</span></>) },
    { key: "bought", header: "Bought", numeric: true, cell: (r) => dateOnly(r.bought) },
    { key: "qty", header: "Qty", numeric: true, narrow: false, cell: (r) => qtyText(r.qty) },
    { key: "each", header: "Cost a share", numeric: true, cell: (r) => price(r.cost_each, "INR") },
    { key: "now", header: "Price now", numeric: true, cell: (r) => price(r.price, "INR") },
  ];
  const rateRows = y ? [...y.buckets, ...lossLines(y)] : [], lotRows = (rep?.below_cost.rows ?? []).map((r, i) => ({ ...r, i })), usedLoss = (y ? lossesBrought(y) : []).reduce((n, p) => n + p.used, 0);
  const others = y ? [y.mutual_funds && `${y.mutual_funds.count} of funds`, y.units?.count && `${y.units.count} of ETFs`, y.us?.count && `${y.us.count} of US shares`].filter(Boolean).map(String) : [];
  const problemCols: Column<Problem & { i: number }>[] = [
    { key: "line", header: "Where", rowHeader: true, cell: (u) => fileLine(u.line) },
    { key: "text", header: "What the file says", cell: (u) => u.text || "–" },
    { key: "why", header: "Why", wrap: true, cell: (u) => <span className="k-muted">{u.reason}</span> },
  ];

  const years = (rep?.years ?? []).map((x) => ({ value: String(x.fy), label: `${x.label}${x.fy === rep!.current_fy ? " (this year)" : ""}${!has || hasTrades(x) ? "" : " · no trades"}` }));
  const inputs = y && <InputsPanel key={y.fy} y={y} onSave={saveInputs} />;
  const openIncome = useCallback(() => setIncome(true), []);
  // the year's next payment and what is paid, for the card on top and the box that holds them; only the year running and the one being filed have them
  const advance = useAdvanceYear(rep && y && y.fy >= rep.current_fy - 1 && !taxYearEmpty(y) ? y.fy : null, y ? taxStamp(y) : ""), paid = paidSaid(advance);
  const openRow = useOpenRow("tax-report"), openPart = useCallback((id: string, part?: string) => {
    openRow(id); requestAnimationFrame(() => document.getElementById(`${id}-tab`)?.scrollIntoView({ block: "start", behavior: "smooth" }));
    if (part) window.setTimeout(() => document.getElementById(part)?.scrollIntoView({ block: "center", behavior: "smooth" }), 420);          // a part further down the box, once it stands open
  }, [openRow]);
  // To check opens on its own when something in it waits for the reader, once a visit and never over a part they came for
  const checks = rep ? rep.holdings_check.length + rep.unmatched_sales.length + rep.pre_2018.length : 0, offered = useRef(false);
  useEffect(() => { if (!has || !checks || offered.current) return; offered.current = true; if (!hash && !new URLSearchParams(window.location.search).get("open")) openRow("tax-check"); }, [has, checks, hash, openRow]);
  // (the file box itself is hidden behind its button and can't take the focus: it is opened, as a press on its button would)
  const pickFile = () => { const el = document.querySelector<HTMLInputElement>('main input[aria-label="Tradebook or tax P&L file"]'); el?.closest("label")?.scrollIntoView({ block: "center" }); el?.click(); };
  const uploadInfo = <>Download the equity tradebook (every trade) or the tax P&amp;L as Excel, CSV or ZIP from {BROKERS}, then upload it here. You can pick several files, from several brokers, at once (up to {MAX_MB} MB each, {FNO_MB} MB for an F&amp;O file on its own); trades already uploaded are skipped. Any other CSV works with the columns Date, Symbol (or ISIN), Type (buy or sell), Quantity and Price. F&amp;O, commodity and currency results are read from Zerodha's tax P&amp;L for now (the ZIP, or its "Tradewise Exits" files), or a P&amp;L file with the contract, exit date and profit.</>;
  const uploadForm = (
    <>
      <div className="k-row">
        <UploadButton quiet={!has} label="Upload tradebook or tax P&L" busy={busy} multiple accept=".csv,.xlsx,.xls,.txt,.zip,text/csv,application/zip,application/x-zip-compressed,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" ariaLabel="Tradebook or tax P&L file" onFiles={pick} />
        <span className="k-note">Excel, CSV or ZIP, from any broker.</span>
      </div>
      {has && <Seg label="What the file does" options={[{ value: "add", label: "Add to my trades" }, { value: "replace", label: "Start again with this file", short: "Start again" }]} value={mode} onChange={(m) => setMode(m as typeof mode)} />}
      <UploadProblem problem={problem} />
      {has && rep && rep.files.length > 0 && (
        <p className="k-note">
          {rep.trades.toLocaleString("en-IN")} trade{rep.trades === 1 ? "" : "s"}{rep.business_lines > 0 && ` and ${rep.business_lines.toLocaleString("en-IN")} F&O lines`} from {rep.files.length} file{rep.files.length === 1 ? "" : "s"}: {rep.files.map((f) => `${f.name} (${f.broker})`).join(", ")}{rep.updated_at ? ` · files updated ${ago(rep.updated_at)}` : ""}
          {/* LIVE10B-034: the fund sales in the report come from the CAS on Mutual funds, not from these files: said here, with the files */}
          {fundSalesLine(rep.mf)}
        </p>
      )}
    </>
  );
  const what = y ? taxFigure(y, look.regime) : null, other = !!what?.both && look.regime !== "" && look.regime !== y?.total.regime;

  // today's prices only value open lots: with none open, nothing here is at today's price, so no "Prices as of" (R64-010)
  return (
    <div className="k-page" data-plan-notes="">{/* each lock is worded where it applies (the downloads' link, Taxes paid): the page's own note, about
      downloads an account with no trades can't see, came in late above everything and pushed the page down 190 px on a phone (Release 236) */}
      <CalmHead eyebrow="Money · Tax" title="Capital gains tax" label="Tax report" asOf={rep?.below_cost.open ? rep.prices_at : undefined} asOfPending={!rep && !error && hold.pill} asOfLabel="Prices as of"
        info="Every sale is matched to its cost, for the tax year you pick: to the shares bought first (first in, first out). Worked out from the files you uploaded and the income you entered, with the exemption and set-off. An estimate, not advice. Add F&O and your other income for the year's total tax. Only you can see your trades." infoLabel="About the tax report">
        <Pick label="Tax year" testId="tax-year" value={String(fy ?? "")} options={years.length ? years : [{ value: "", label: "…" }]} disabled={!rep} onChange={(x) => { setFy(Number(x)); tellFy(Number(x)); setMovedFrom(null); }} />
        {(what?.both || !rep) && <Pick label="Regime" testId="tax-regime" value={what?.regime ?? "new"} fallback={y?.total.regime ?? "new"} options={[{ value: "new", label: "New" }, { value: "old", label: "Old" }]} disabled={!rep} onChange={(regime) => set({ regime: regime === y?.total.regime ? "" : regime })} />}
        {/* the report on screen is for everyone; what a Free account can't do is one link, not three dead buttons */}
        {/* (Release 251: the lock stays when there are no trades yet; going away once they were read, it pulled the page up) */}
        {(has && y || !error && (!canExport || !rep && hold.head)) && (!canExport ? <Link className="viz-pick pop-btn" to="/plans" data-testid="tax-export-locked" title="The tax report's CSV and PDF downloads are on Basic. The report on screen stays free."><Lock />Downloads: on Basic</Link> : (
          <PopButton label="Download the year" text="Download" icon={<Download size={16} />} testId="tax-download" disabled={!y} at={[saving, setSaving]}>
            <span className="k-small k-muted">{y?.label}: every sale with the year's figures, or a summary to print.</span>
            <button type="button" className="btn quiet sm" disabled={!!getting} onClick={() => download("xlsx")}><Download size={16} />{getting === "xlsx" ? "Making the Excel file…" : "Download Excel"}</button>
            <button type="button" className="btn quiet sm" disabled={!!getting} onClick={() => download("csv")}><Download size={16} />{getting === "csv" ? "Making the CSV…" : "Download CSV"}</button>
            <button type="button" className="btn quiet sm" disabled={!!getting} onClick={() => download("pdf")}><Download size={16} />{getting === "pdf" ? "Making the PDF…" : "Download PDF summary"}</button>
            {canExport && me?.free_change?.moves.some((m) => /tax report/i.test(m)) && <p className="k-small k-muted" data-testid="tax-export-moves">The CSV and PDF downloads move to Basic on {changeDay(me.free_change.on)}; the report on screen stays free.</p>}
          </PopButton>))}
        <PopButton label="Your income" text="Your income" icon={<Wallet size={16} />} wide="form" disabled={!y} at={[income, setIncome]} testId="tax-income"><div className="hold-box">{inputs}</div></PopButton>
        {rep && !has ? <button type="button" className="viz-pick pop-btn" data-filled="" onClick={pickFile}><Upload size={16} />Upload trades</button>
          : <PopButton label="Upload your trades" text="Upload trades" icon={<Upload size={16} />} wide filled disabled={!rep} at={[uploading, setUploading]} testId="tax-upload">
              <div className="hold-box" data-arrange="off"><CardHead title="Upload your trades" info={uploadInfo} />{uploadForm}</div></PopButton>}
      </CalmHead>


      {rep && has && y && !hasTrades(y) && (() => {
        const other = rep.years.filter((x) => x.fy !== y.fy && hasTrades(x)).sort((a, b) => b.fy - a.fy)[0];
        return other ? (
          <Notice label="A year with trades" action={{ label: `Show ${other.label}`, onClick: () => { setFy(other.fy); tellFy(other.fy); setMovedFrom(null); } }}>
            No trades in {y.label}. {other.label} has trades in your files.
          </Notice>
        ) : null;
      })()}
      {rep && y && movedFrom != null && movedFrom !== y.fy && <p className="k-small k-muted" data-testid="tax-moved-year">{movedYearNote(movedFrom, y.fy, rep.current_fy, "trades")}</p>}
      {result && <Card label="What was read" testId="tax-read">
        <div className="k-stack" role="status">
          <p className="k-small">
            <b>{result.picked ? `Read ${result.picked} files` : `Read as ${aFile(result.broker, result.kind === "trades" ? "tradebook" : "tax P&L")}`}:</b>{" "}
            {result.added} trade{result.added === 1 ? "" : "s"} added{result.duplicates > 0 && `, ${result.duplicates} already uploaded (skipped)`}.
            {result.business.lines > 0 && (result.business.overlap && !result.business.added && !result.business.replaced && !result.business.same
              ? ` ${result.business.lines.toLocaleString("en-IN")} F&O, commodity and currency line${result.business.lines === 1 ? "" : "s"} read but not added: the dates overlap an earlier file's (below).`
              : ` ${result.business.lines.toLocaleString("en-IN")} F&O, commodity and currency line${result.business.lines === 1 ? "" : "s"} added up as business income${result.business.same && !result.business.added && !result.business.replaced ? " (already uploaded, unchanged)" : result.business.replaced ? " (in place of the figures from an earlier file for the same dates)" : ""}.`)}
            {(result.report.not_counted ?? 0) > 0 && <> <b data-testid="tax-upload-not-counted">{notCounted(result.report.not_counted ?? 0)}</b></>}
            {result.problem_count > 0 && ` ${result.problem_count} line${result.problem_count === 1 ? "" : "s"} left out (below).`}
            {result.over_limit > 0 && ` Only the first ${rep?.max_trades.toLocaleString("en-IN")} trades are kept.`}
          </p>
          {result.files.length > 0 && <p className="k-note">From the ZIP: {result.files.map((f) => `${f.section} (${f.lines.toLocaleString("en-IN")} line${f.lines === 1 ? "" : "s"})`).join(", ")}.</p>}
          {result.check.length > 0 && (
            <ul className="k-list" aria-label="Totals checked against your broker's summary">
              {result.check.map((c, i) => (
                <li key={i}>
                  {c.ok ? <>{c.section}: {inr(c.file)} {c.what === "turnover" ? "netted per contract" : "before charges"}, the same as your broker's summary sheet.</>
                    : c.file == null ? <span className="k-down">{c.section}: your broker's summary shows {inr(c.summary)}, but the ZIP has no tradewise file for it, so it isn't included.</span>
                    : <span className="k-down">{c.section}: {inr(c.file)} read, but your broker's summary sheet shows {inr(c.summary)}. Check the file is complete.</span>}
                </li>
              ))}
            </ul>
          )}
          {result.skipped.length > 0 && (
            <div className="k-stack">
              <p className="k-note">Left out of the tax report:</p>
              <ul className="k-list muted" aria-label="Files left out">
                {result.skipped.map((s, i) => <li key={i}><b>{s.name}</b>: {s.reason}</li>)}
              </ul>
            </div>
          )}
          {result.not_listed.length > 0 && <p className="k-note">No listed company matched {result.not_listed.slice(0, 8).join(", ")}{result.not_listed.length > 8 ? "…" : ""}. Their gains still count, without today's prices or bonus and split data.</p>}
          {result.problems.length > 0 && <DataTable label="Lines left out" columns={problemCols} rows={result.problems.map((u, i) => ({ ...u, i }))} rowKey={(u) => String(u.i)} />}
          {rep && y && otherYears(rep.years, y.fy).length > 0 && <SlimRow icon="calendar" tint="blue" testId="tax-read-years" name={`This page shows ${y.label}${fyRole(y.fy, rep.current_fy) ? `, ${fyRole(y.fy, rep.current_fy)}` : ""}`}
            actions={otherYears(rep.years, y.fy).slice(0, 3).map((o) => <button key={o.fy} type="button" className="btn quiet sm" onClick={() => { setFy(o.fy); tellFy(o.fy); setMovedFrom(null); }}>Show {o.label}</button>)}>
            Your files also have {otherYears(rep.years, y.fy).slice(0, 3).map((o) => `${o.count > 0 ? `${o.count.toLocaleString("en-IN")} sale${o.count === 1 ? "" : "s"}` : "trades"} in ${o.label}${fyRole(o.fy, rep.current_fy) ? ` (${fyRole(o.fy, rep.current_fy)})` : ""}`).join(", ")}.</SlimRow>}
        </div>
      </Card>}

      {!rep && (error
        ? <ErrorState title="Your tax report couldn't be read" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>
        : <Card className="viz-card"><div className="viz-part"><PictureWait high={hold.head ? (phone ? 1100 : 820) : 160} label="Opening your tax report" /></div></Card>)}

      {/* Release 236: a year with nothing entered says what to add; salary and other income can be entered with no trade file */}
      {rep && y && taxYearEmpty(y) && <Headline y={y} has={has} onIncome={openIncome} />}
      {rep && !has && y && (
        <>
          {!taxYearEmpty(y) && <EmptyState title="No trades yet">Upload a tradebook or tax P&amp;L to see each sale, its gain and its tax by financial year. Your salary and other income can go in first, under Your income.</EmptyState>}
          <Card id="tax-first"><CardHead title="Upload your trades" info={uploadInfo} />{uploadForm}</Card>
        </>
      )}

      {rep && y && (
        <Behind page="tax-report" title="More about this year" rows={[
          !taxYearEmpty(y) && { id: "tax-total", open: "wide", name: `Your tax for ${y.label}`, what: "the whole year's tax, where it comes from, and what to pay next", body: () => (
            <BehindPart label="Total tax estimate" testId="tax-picture"><YourTax y={y} payable={rep.payable?.fy === y.fy ? rep.payable : null} advance={advance} other={other ? what!.regime as "new" | "old" : null} onIncome={openIncome} onOpen={openPart} /></BehindPart>) },
          !taxYearEmpty(y) && has && { id: "tax-gains", open: "wide", name: "How your gains are taxed", what: "each rate's gains, what is tax-free and the tax on the rest", csv: { name: "tax gains by rate", label: "Gains by rate", columns: RATE_COLS, rows: rateRows }, body: () => <BehindPart label="How your gains are taxed"><GainsTaxed y={y} /></BehindPart> },
          rows.length > 0 && { id: "tax-sales", open: "wide", name: "Your sales", count: left.length, what: "every sale from the day bought to the day sold, with its cost, gain and term", csv: { name: "tax sales", label: "Realised sales", columns: saleCols, rows: listed }, body: () => (
            <BehindPart label="Each sale" info="Cost includes brokerage and charges from your files; sale is after them. STT isn't deductible, so it isn't included. Each figure is rounded to the rupee, so a line or a total can differ by ₹1.">
            <FilterBar label="Which sales" count={narrowed ? `${left.length} of ${rows.length} sales` : undefined} onReset={clear} moreSet={[f.kind, f.gain, f.days].filter(Boolean).length}
              chips={filterChips([{ label: "Stock", value: f.q, onRemove: off("q") }, { label: "Broker", value: f.broker, options: brokers, onRemove: off("broker") }, { label: "Kind", value: f.kind, options: kinds, onRemove: off("kind") }, { label: "Term", value: f.term, options: TAX_TERMS, onRemove: off("term") },
                { label: "Gain or loss", value: f.gain, options: TAX_GAINS, unit: "₹", onRemove: off("gain") }, { label: "Days held", value: f.days, options: TAX_DAYS, unit: "days", onRemove: off("days") }])}
              more={[{ name: "The sale", children: <>{kinds.length > 0 && <Pick label="Kind" testId="tax-kind" value={f.kind} fallback="" options={kinds} onChange={(kind) => set({ kind })} />}
                <Pick label="Gain or loss" testId="tax-gain" value={f.gain} fallback="" options={TAX_GAINS} onChange={(gain) => set({ gain })} custom={{ ...GAIN_SPEC, ...holdsOf(rows.map((r) => r.gain)) }} />
                <Pick label="Days held" testId="tax-days" value={f.days} fallback="" options={TAX_DAYS} onChange={(days) => set({ days })} custom={{ kind: "range", unit: "days", step: 1, ...holdsOf(rows.map(daysHeld)) }} /></> },
                /* the calm rule: one row of drop-downs, so how a row looks waits here */
                { name: "How a sale is shown", children: <><Pick label="Colour by" value={f.tone} fallback="term" options={TAX_TONES} onChange={(tone) => set({ tone })} />
                <ColumnPick all={allSaleCols} value={f.cols} extra={SALE_EXTRA} onChange={(cols) => set({ cols })} /></> }]}>
              <FindBox label="Find a stock" value={f.q} onChange={(q) => set({ q })} />
              {brokers.length > 0 && <Pick label="Broker" testId="tax-broker" value={f.broker} fallback="" options={brokers} onChange={(broker) => set({ broker })} />}
              <Pick label="Term" value={f.term} fallback="" options={TAX_TERMS} onChange={(term) => set({ term })} />
              <Pick label="Sort" value={f.sort} fallback="bought" options={TAX_SORTS} onChange={(sort) => set({ sort })} />
              <Pick label="Group by" value={f.group === "broker" && !brokers.length ? "" : f.group} fallback="" options={brokers.length ? TAX_GROUPS : TAX_GROUPS.filter((g) => g.value !== "broker")} onChange={(group) => set({ group })} />
            </FilterBar>
              <TaxSales label={y.label} fy={y.fy} rows={left} all={rows.length} view={f} shown={shownCols} name={name} kind={(k) => rep.kinds?.[k]} clear={clear} />
              {y.count > y.rows.length && <p className="k-note">The first {y.rows.length.toLocaleString("en-IN")} of the year's {y.count.toLocaleString("en-IN")} sales are here. The download has all of them.</p>}
              {(rep.corp_left ?? 0) > 0 && (
                <p className="k-note" data-testid="tax-corp-left">
                  The bonuses and splits of {rep.corp_left} {rep.corp_left === 1 ? "company" : "companies"} couldn't be read yet, so the shares you bought before one are counted as they were bought. Open the report again in a minute.
                </p>)}
            </BehindPart>) },
          !taxYearEmpty(y) && y.total.available && { id: "tax-steps", name: "Step by step", icon: "list", tint: "blue", what: `how ${inr(y.total.total)} is made`, body: () => <BehindPart label="Step by step"><StepByStep y={y} /></BehindPart> },
          has && { id: "tax-rates", name: "Gains by rate, and how they add up", tab: "By rate", icon: "percent", tint: "blue", what: y.buckets.length ? `${y.buckets.length} rate${y.buckets.length === 1 ? "" : "s"} used` : "no gains this year", csv: { name: "tax gains by rate", label: "Gains by rate, added up", columns: RATE_COLS, rows: rateRows }, body: () => <BehindPart label="Gains by rate"><ByRate y={y} /></BehindPart> },
          /* Release 225 (P0-4): read again whenever the year's estimate changes: after an income was saved it kept "Estimated tax ₹0, nothing left to pay" */
          !taxYearEmpty(y) && { id: "tax-paid", name: "Taxes paid and still to pay", tab: "Taxes paid", icon: "wallet", tint: "green", what: paid?.n ? `${inr(paid.amount)} in ${paid.n} entr${paid.n === 1 ? "y" : "ies"}` : "advance tax, TDS and what is left", due: advance?.tds_ask ? "say if TDS was cut from your salary" : undefined, body: () => <BehindPart label="Taxes paid"><TaxesPaidCard key={y.fy} fy={y.fy} stamp={taxStamp(y)} onChanged={load} /></BehindPart> },
          { id: "tax-filed", name: "Losses brought forward from your filed return", tab: "Past losses", icon: "line", tint: "orange", what: usedLoss > 0 ? `${inr(usedLoss)} used` : rep.filed?.returns.length ? `${rep.filed.returns.length} return${rep.filed.returns.length === 1 ? "" : "s"} kept` : "from returns you filed", body: () => (
            <BehindPart label="Losses brought forward"><LossesUsed y={y} /><FiledReturnCard filed={rep.filed} years={[...new Set([rep.current_fy - 1, ...rep.years.map((x) => x.fy).filter((x) => x < rep.current_fy)])].sort((a, b) => b - a)} onChanged={load} /></BehindPart>) },
          has && { id: "tax-below", name: "Open lots below cost", tab: "Below cost", icon: "download", tint: "red", what: lotRows.length ? `${lotRows.length} open lot${lotRows.length === 1 ? "" : "s"}` : "no open lots", csv: { name: "open lots below cost", columns: lotCols, rows: lotRows }, body: () => <BehindPart label="Open lots below cost"><BelowCost rep={rep} columns={lotCols} rows={lotRows} /></BehindPart> },
          has && { id: "tax-fno", name: "Intraday, F&O, and which return", tab: "Intraday and F&O", icon: "candles", tint: "purple", what: y.intraday.count || y.business.trades ? `${inr(y.intraday.pnl + y.business.net)} after charges` : "none this year", body: () => <BehindPart label="Intraday and F&O"><IntradayFno y={y} /></BehindPart> },
          has && { id: "tax-other", name: "Funds, ETFs and US shares", tab: "Funds and US shares", icon: "globe", tint: "gold", what: others.length ? others.join(", ") : "rules of their own", body: () => <BehindPart label="Funds, ETFs and US shares"><FundsAndUs y={y} rep={rep} name={name} /></BehindPart> },
          has && { id: "tax-check", name: "Worth checking", tab: "To check", icon: "warn", tint: checks ? "orange" : "grey", what: "nothing left to check", due: checks ? `${checks} thing${checks === 1 ? "" : "s"} to look at` : undefined, body: () => <BehindPart label="Worth checking"><ToCheck rep={rep} name={name} onSave={setFmv} /></BehindPart> },
          { id: "tax-made", name: "How this report works", body: () => (
            <HowMade>
              <h3 className="k-sub">The set-off rules</h3>
              <ul className="k-list">{rep.rules.map((r, i) => <li key={i}>{r}</li>)}</ul>
              <h3 className="k-sub">How this report works</h3>
              <ul className="k-list muted">{rep.notes.map((r, i) => <li key={i}>{r}</li>)}</ul>
              {!!rep.unit_notes?.length && <><h3 className="k-sub">ETFs, REITs, InvITs and gold bonds</h3>
                <ul className="k-list muted" aria-label="ETF, REIT, InvIT and gold bond rules">{rep.unit_notes.map((r, i) => <li key={i}>{r}</li>)}</ul></>}
              {has && <>
                <p>Your trades are stored with your account only, used only for your own pages (such as this one, Tax tools and X-ray), and never shared. Delete them at any time.</p>
                <button type="button" className="btn danger k-btn-end" onClick={() => setAsking(true)}><Trash size={16} />Delete my tax data</button></>}
            </HowMade>) },
        ]} />)}
      {rep && y && <p className="k-small k-muted" data-testid="tax-notes"><b>Estimate only.</b> An estimate from the files you uploaded and the income you entered, not tax advice. Check it with a chartered accountant (CA) before you file or pay tax.</p>}
      {replacing && <ConfirmDialog title="Start again with this file?" confirmLabel="Replace my trades" onClose={() => setReplacing(null)}
        onConfirm={() => { const l = replacing; setReplacing(null); void send(l); }}>
        This replaces your {(rep?.trades ?? 0).toLocaleString("en-IN")} trade{rep?.trades === 1 ? "" : "s"} with the ones in {replacing.length === 1 ? replacing[0].name : `these ${replacing.length} files`}. To keep them and add this file's, choose Add to my trades.
      </ConfirmDialog>}
      {asking && <ConfirmDialog title="Delete my tax data?" confirmLabel="Delete my tax data" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>Every uploaded trade and file is removed from StratLab. Your broker account isn't touched.</ConfirmDialog>}
    </div>
  );
}

/** What the year's tax still has to be worked out on (P0-4): when any of it changes, "Still to pay" is read again. */
const taxStamp = (y: Year) => JSON.stringify([y.total.total, y.total.rounded, y.inputs, y.stcg, y.ltcg, y.intraday.pnl, y.business.net, y.carry_forward]);

/** A year with nothing entered: what to add, in the figures' place. */
function Headline({ y, has, onIncome }: { y: Year; has: boolean; onIncome: () => void }) {
  return (
    <Card compact label="The year's tax">
      <div className="k-stack" data-testid="tax-head-empty">
        <b>{!has && "No trades yet. "}Your tax for <span className="nowrap">{y.label}</span> isn't known yet</b>
        <span className="k-small">Nothing is entered for it: <a className="link" href="#tax-inputs" onClick={onIncome}>add your salary and other income</a>, or upload {has ? "your trades" : "a tradebook or tax P&L to see each sale, its gain and its tax"}.</span>
      </div>
    </Card>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function TaxReportPage() {
  return <MemberScope><TaxReportPageInner /></MemberScope>;
}
