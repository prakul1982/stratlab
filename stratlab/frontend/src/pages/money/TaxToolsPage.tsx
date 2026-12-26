import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { TaxPassCard } from "../../components/TaxPass";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { asOf as asOfText, dateOnly, inr, money, qty as qtyText, signTone } from "../../lib/format";
import { Info } from "../../components/ui";
import { Bell, Lock, Trash, Upload } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { Card, CardHead, type Column, ConfirmDialog, DataTable, EmptyState, ErrorState, FieldGroup, Meter, Notice, PlanNote, Seg, UploadButton, UploadProblem, useUploadProblem, Notes, FigureTable, Working } from "../../components/kit";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns, type StripFigure } from "../../components/viz";
import { fyLink, fyRole, movedYearNote, openFy } from "../../lib/fy";
import { useAskedFy } from "../../lib/useFy";
import { usePersisted } from "../../lib/persist";
import { useViewState } from "../../lib/viewState";
import { usSharesNote } from "../../lib/usGains";
import { b234Note, type PaidYear } from "../../lib/advanceTax";
import { form } from "../../lib/taxForms";
import { ADVANCE_ALLOWED, ADVANCE_VIEW, AMOUNTS, CUTS, daysAhead, DIVIDEND_ALLOWED, DIVIDEND_FILTERS, DIVIDEND_VIEW, inDays, LOT_GAINS, LOT_TERMS, LOTS_ALLOWED, LOTS_FILTERS, LOTS_VIEW, MARKETS, partLines, passesLot, payers, RUPEES, WITHIN, type TaxParts } from "../../lib/taxTools";
import { LinesTable, NothingYet, PaymentsTable, TaxesPaid, usePaid, type Standing } from "../../components/TaxesPaid";
import { InputsPanel, type TaxInputs } from "../../components/TaxIncome";
import { FiledReturnLoader } from "../../components/FiledReturn";
import { MemberScope, useActiveMember } from "../../components/MemberScope";
import { TaxCalendar } from "../../components/TaxCalendar";
import { AdvancePicture, DividendPicture, LotsPicture, type SideLine } from "./TaxToolsPicture";
import "../../components/holdpic.css";

/* /money/tax-tools: dividends and the TDS on them, advance tax by date, and the long-term exemption, built on the tax
 * report and My Holdings. Estimates and arithmetic on the user's own figures. Release 246 (the calm rule): each tab opens with its picture (TaxToolsPicture.tsx,
 * lib/taxTools.ts), what the year is worked out on is in the row over it, and every table is a part under it. */

// ---------- what the server sends ----------
type Company = {
  symbol: string; name: string; country: "IN" | "US"; count: number; amount: number; amount_usd: number | null; tds_file: number | null;
  first: string; last: string; tds_expected?: number; over_threshold?: boolean; withheld_usd?: number; withheld?: number;
};
type DivYear = {
  fy: number; label: string; total: number; india_total: number; us_total: number; count: number; companies_count: number; unpriced: number; taxed: boolean;
  tds: { threshold: number | null; rate: number; section: string; note?: string | null; expected: number; companies_over: number; in_file: number | null };
  us: { gross_usd: number; gross: number; rate: number; withheld_usd: number; withheld: number } | null;
  companies: Company[]; locked: boolean; source: "files" | "estimated" | "none"; include: boolean; include_saved: boolean; estimate_total: number | null; ais_note?: string | null;
};
type Ahead = { symbol: string; ex_date: string; label: string | null; qty: number; per_share: number; currency: string; amount: number };
type Dividends = {
  years: DivYear[]; current_fy: number; files: { name: string; source: string; rows: number; at: string }[]; updated_at: string | null;
  ahead: Ahead[];
  ahead_total: number; usd_inr: number | null; as_of: string; assumptions: string[]; locked: boolean;
  /** Held stocks whose declared dividends are still being read (the estimate leaves them out until then). */
  checking?: number;
};
type DueDate = { n: number; date: string; pct: number; label: string };
type Instalment = DueDate & {
  base: number; required: number; paid: number; short: number; to_pay: number; interest_234c: number; interest_if_missed: number; months: number;
  tolerated: boolean; status: "passed" | "next" | "later";
};
type Schedule = {
  fy: number; label: string; tax: number; tds: number; tcs?: number; net: number; due: boolean; threshold: number; instalments: Instalment[]; next: number | null; paid: number;
  interest_234c: number; b234: { applies: boolean; paid: number; ninety_pct: number; short: number; months: number; until: string; interest: number;
    self_assessment?: number; unpaid?: number; fully_paid?: boolean; to_today?: boolean }; steps: string[];
};
/** A past year's tax with what's paid taken off and the interest added, as one figure (DH-003). */
type Payable = {
  fy: number; label: string; tax: number; tds: number; advance: number; self_assessment: number; balance: number; refund: number;
  interest_234a: number; interest_234b: number; interest_234c: number; fee_234f: number; total: number; due: string; on: string; past_due: boolean;
  return_needed?: boolean; income?: number; exempt?: number; return?: { answer: string | null; text: string | null } | null; interest_held?: boolean;
  lines: { label: string; amount: number }[];
};
type Advance = {
  fy: number; label: string; dates: DueDate[]; remind: boolean; locked: boolean; as_of: string; assumptions: string[]; threshold: number; current_fy: number;
  /** the reminders are the money calendar's, on Basic (DP2-004) */
  remind_locked?: boolean; remind_plan?: string;
  /** nothing entered for the year: no figure is a verdict (Release 236) */
  empty?: boolean; schedule?: Schedule; inputs?: PaidYear; dividends_in_estimate?: number; dividend_tds?: number; income_saved?: boolean; tds_ask?: { salary: number; tax: number } | null;
  /** tax106: the estimated tax less every tax paid, as still to pay or refund due */
  standing?: Standing; sources?: Record<string, string>;
  payable?: Payable | null; return_due?: string; audit?: boolean;
  /** a year before the one shown still owes tax (DH-020) */
  owed?: { fy: number; label: string; total: number; balance: number; due: string }; opened_on_owed?: boolean;
  /** Release 246: what the year is worked out on (the tax report's own boxes; the regime asked for when it is a look at the other one), and its tax by what it is on */
  income?: TaxInputs; parts?: TaxParts | null;
  /** every plan: the shares of the tax report's total by each date (DH-021) */
  plain?: { tax: number; due: boolean; rows: (DueDate & { amount: number })[] };
};
type LtLot = { key: string; bought: string; qty: number; cost: number; price: number; value: number; gain: number; grandfathered: boolean; bonus: boolean; text: string };
type SoonLot = LtLot & { long_from: string; days_left: number; window: number };
type BelowLot = { key: string; bought: string; qty: number; cost: number; price: number; value: number; loss: number; loss_pct: number | null; days: number; term: "ST" | "LT"; long_from: string | null };
type Ltcg = {
  fy: number; label: string; as_of: string; exemption: { limit: number; used: number; left: number; realised_lt_net: number; realised_st_net: number; realised_us_lt_net?: number; realised_us_st_net?: number };
  /** null while locked: a locked figure is no figure, never a false 0 (DP2-003) */
  open_lt: { lots: number; gains: number; losses: number; with_gain: number } | null; soon_counts: Record<string, number> | null; long: LtLot[]; soon: SoonLot[];
  unpriced: number; facts: string[]; locked: boolean; below_cost: { rows: BelowLot[]; unpriced: number; open: number; st: number; lt: number };
  names: Record<string, { symbol: string }>; prices: boolean; trades: number;
};

const usd = (v: number | null | undefined) => money(v, "USD", 2);
// DH-022: on a phone the third tab's short name keeps the three on one line
const TABS = [["advance", "Advance tax", undefined], ["dividends", "Dividends", undefined], ["ltcg", "Long-term exemption", "Exemption"]] as const;
type Tab = (typeof TABS)[number][0];
const DISCLAIMER = "Estimates and arithmetic on your own figures, not tax advice. Check them with a chartered accountant (CA) before you file or pay tax.";
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };
const Dated = ({ label, iso }: { label: string; iso: string | null | undefined }) => (asOfText(iso) ? <p className="k-note">{label} {asOfText(iso)}.</p> : null);

/** The tab's own buttons, at the end of the page's title row after the switch between the tabs. */
function Actions({ at, children }: { at: HTMLElement | null; children: ReactNode }) { return at && createPortal(children, at); }
const EstimateOnly = () => <p className="k-small k-muted" data-testid="tools-notes"><b>Estimate only.</b> {DISCLAIMER}</p>;

function TaxToolsPageInner() {
  const [params, setParams] = useSearchParams();
  // a link that names a year and no tab comes from a year's dividends (My Holdings, the tax report); else the page opens on what is due (Release 246)
  const tab: Tab = (TABS.find(([t]) => t === params.get("tab"))?.[0]) ?? (params.get("fy") ? "dividends" : "advance");
  // a tab's own filters stay with it: the address keeps the year asked for and nothing else
  const go = (t: Tab) => setParams((p) => { const n = new URLSearchParams(); if (p.get("fy")) n.set("fy", p.get("fy")!); n.set("tab", t); return n; }, { replace: true });
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  return (
    // each tab says its own lock in the same place, at its top (DP2-012: the page's note showed on two tabs and an inline one on
    // the third); the dividend detail is Basic, the amounts and lots Pro, so one page note can't say both
    <div className="k-page" data-plan-notes="own">
      <CalmHead eyebrow="Money · Tax" title="Tax tools"
        lede="Worked out from your own trades and income."
        info={<>The dividends you received and the TDS on them, the advance tax due by each date, and how much of this year's long-term gains exemption is used. Built on your <Link className="link" to="/tax-report">tax report</Link> and <Link className="link" to="/holdings">holdings</Link>. Only you can see these figures.</>} infoLabel="What these tools cover">
        <Seg label="Tax tools" options={TABS.map(([value, label, short]) => ({ value, label, short }))} value={tab} onChange={(t) => go(t as Tab)} />
        <span className="calm-slot" ref={setSlot} />
      </CalmHead>
      <TaxPassCard source="tax_tools" />
      {tab === "advance" && <AdvanceTab at={slot} />}
      {tab === "dividends" && <DividendsTab at={slot} />}
      {tab === "ltcg" && <LtcgTab />}
    </div>
  );
}

const yearOptions = (years: { fy: number; label: string }[], current: number) => years.map((x) => ({ value: x.fy, label: `${x.label}${fyRole(x.fy, current) ? ` (${fyRole(x.fy, current)})` : ""}` }));
const loading = (label: string, high: number) => <Card className="viz-card"><div className="viz-part"><PictureWait high={high} label={label} /></div></Card>;
/** A first load that failed: what happened and a way to try again, not a skeleton for ever. */
const failedLoad = (title: string, message: string, retry: () => void) => <ErrorState title={title} action={{ label: "Try again", onClick: retry }}>{message}</ErrorState>;

// ---------- dividends ----------
const DIVIDEND_INFO = "Upload your broker's dividend statement as CSV or Excel, with columns for the date, the company (symbol, name or ISIN) and the amount (or quantity and dividend a share); TDS and currency are optional (USD for US dividends). A tax P&L ZIP uploaded to the tax report brings its dividend sheet too. Without a file, the year is estimated from your holdings and the dividends the companies declared.";

function DividendsTab({ at }: { at: HTMLElement | null }) {
  const { fail, notify } = useApp();
  const [v, setV] = useState<Dividends | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [fy, setFy] = useState<number | null>(null);
  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const asked = useAskedFy();             // a link's year ("?fy=2026", from My Holdings) is the year it opens on
  const fyNow = useRef<number | null>(null);            // the year shown, read where a reply lands (no state set inside another's updater)
  fyNow.current = fy;
  const show = useCallback((d: Dividends, fresh = false) => {
    setV(d);
    // the Money pages' one rule (lib/fy openFy): the year being filed, or the latest year with dividends when that has none.
    // MONEY-6b: worked out here, once, not inside setFy's updater (which set a second state from within it); a year no
    // longer in the list (after a delete) is opened afresh
    const keep = !fresh && fyNow.current != null && d.years.some((y) => y.fy === fyNow.current);
    if (keep) return;
    const o = openFy(d.years.map((y) => y.fy), d.current_fy, (fy) => d.years.some((y) => y.fy === fy && y.count > 0), undefined, asked);
    setFy(o.fy);
    setMovedFrom(o.from);
  }, [asked]);
  useEffect(() => {
    let live = true;
    setError(null);
    api<Dividends>("/money/dividends").then((d) => live && show(d)).catch((e) => { if (!live) return; setError((e as Error).message); fail(e); });
    return () => { live = false; };
  }, [show, fail, tries]);

  const { view: f, set, reset } = useViewState("tax-dividends", DIVIDEND_VIEW, DIVIDEND_ALLOWED, ["q"]);
  const [uploading, setUploading] = useState(false);
  const { problem, clear: clearProblem, refused } = useUploadProblem();     // a refused file's reason stays beside the upload (RC6-010)
  const pick = async (files: FileList | null, reset: () => void) => {
    const f = files?.[0];
    if (!f) return;
    if (f.size > 10 * 1024 * 1024) { notify("That file is larger than 10 MB."); reset(); return; }
    setBusy(true); clearProblem();
    try {
      const r = await api<{ read: number; added: number; duplicates: number; problems: { line: number; text: string; reason: string }[]; date_note?: string | null; dividends: Dividends }>(
        `/money/dividends/import?${new URLSearchParams({ filename: f.name.slice(0, 200) })}`, { method: "POST", file: f });
      // MONEY-6c: the note names the file just read, so a file whose lines were all there already isn't taken for the one listed
      setNote(`${f.name}: ${r.added} dividend${r.added === 1 ? "" : "s"} added${r.duplicates ? `, ${r.duplicates} already there from an earlier file (skipped)` : ""}${r.problems.length ? `, ${r.problems.length} line${r.problems.length === 1 ? "" : "s"} left out` : ""}.${r.date_note ? ` ${r.date_note}` : ""}`);
      show(r.dividends, true);
      setUploading(false);
      track("dividends imported", { rows: r.added });
    } catch (e) { if (!refused(e)) fail(e); } finally { setBusy(false); reset(); }
  };
  const include = async (year: number, on: boolean) => {
    try { show(await api<Dividends>("/money/dividends/include", { method: "PUT", body: { fy: year, include: on } })); notify(on ? "Included in the total tax estimate." : "Left out of the total tax estimate."); }
    catch (e) { fail(e); }
  };
  const remove = async () => {
    setBusy(true);
    try { await api("/money/dividends", { method: "DELETE" }); setNote(null); show(await api<Dividends>("/money/dividends"), true); notify("Your uploaded dividends are deleted."); }
    catch (e) { fail(e); } finally { setBusy(false); setAsking(false); }
  };

  const y = v ? v.years.find((x) => x.fy === fy) ?? v.years[0] : undefined;
  const uploadBtn = <UploadButton quiet label="Upload dividends" busy={busy} accept=".csv,.xlsx,.txt,.zip,text/csv" ariaLabel="Dividend file" onFiles={pick} />;
  const savedFrom = v ? `Saved from ${v.files.map((f) => f.name).join(", ")}.` : "";
  const deleteBtn = v && v.files.length > 0 ? <button type="button" className="btn quiet sm" onClick={() => setAsking(true)}><Trash size={16} />Delete uploaded dividends</button> : null;
  const upload = (
    <Actions at={at}><PopButton label="Upload dividends" text="Upload dividends" icon={<Upload size={16} />} wide filled disabled={!v} at={[uploading, setUploading]} testId="tools-upload">
      <div className="hold-box" data-arrange="off">
        <CardHead title="Your dividends" info={DIVIDEND_INFO} infoLabel="About your dividends" />
        <div className="k-row">{uploadBtn}<span className="k-note">Your broker's dividend statement: CSV or Excel.</span></div>
        <UploadProblem problem={problem} />
        {v && v.files.length > 0 && <p className="k-note"><span>{savedFrom}</span> {deleteBtn}</p>}
      </div>
    </PopButton></Actions>);
  const companies = useMemo(() => (y && !y.locked ? y.companies : []), [y]), left = useMemo(() => payers(companies, f), [companies, f]);
  const both = new Set(companies.map((c) => c.country)).size > 1, off = (k: (typeof DIVIDEND_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...DIVIDEND_FILTERS]), narrowed = companies.length > 0 && DIVIDEND_FILTERS.some((k) => f[k] !== "");
  if (!v) return <>{upload}{error ? failedLoad("Your dividends couldn't be read", error, () => setTries((n) => n + 1)) : <><FilterBar label="Which dividends"><Pick label="Financial year" value="" options={[{ value: "", label: "…" }]} disabled onChange={() => undefined} /></FilterBar>{loading("Adding up your dividends", 420)}</>}</>;
  const companyCols: Column<Company>[] = [
    { key: "co", header: "Company", rowHeader: true, cell: (c) => <><b>{c.symbol}</b>{c.country === "US" && <span className="k-note"> US</span>}</> },
    { key: "n", header: "Payments", numeric: true, cell: (c) => c.count },
    { key: "amt", header: "Amount", numeric: true, cell: (c) => <>{inr(c.amount)}{c.amount_usd != null && <span className="k-sub-line">{usd(c.amount_usd)}</span>}</> },
    { key: "tds", header: "TDS expected", numeric: true, cell: (c) => (c.country === "IN" ? inr(c.tds_expected) : "–") },
    { key: "us", header: "US tax withheld", numeric: true, cell: (c) => (c.country === "US" ? usd(c.withheld_usd) : "–") },
  ];
  const aheadCols: Column<Ahead>[] = [
    { key: "s", header: "Stock", rowHeader: true, cell: (a) => <><b>{a.symbol}</b><span className="k-sub-line">{a.label ?? "Dividend"}</span></> },
    { key: "ex", header: "Ex-date", numeric: true, cell: (a) => dateOnly(a.ex_date) },
    { key: "q", header: "Shares", numeric: true, cell: (a) => qtyText(a.qty) },
    { key: "ps", header: "A share", numeric: true, cell: (a) => money(a.per_share, a.currency === "USD" ? "USD" : "INR", 2) },
    { key: "amt", header: "Amount", numeric: true, cell: (a) => money(a.amount, a.currency === "USD" ? "USD" : "INR", 0) },
  ];
  const ahead = v.ahead.length > 0, years = v.years.filter((x) => x.count > 0).map((x) => ({ fy: x.fy, label: x.label, total: x.total }));
  const cols = companyCols.filter((c) => c.key !== "us" || companies.some((x) => x.country === "US"));          // no "US tax withheld" column standing empty when every company is Indian (TABLE-SWEEP)
  const figures: StripFigure[] = y ? [
    { label: "Dividend income", value: inr(y.total), note: `${y.count} payment${y.count === 1 ? "" : "s"} from ${y.companies_count} compan${y.companies_count === 1 ? "y" : "ies"}` },
    ...(!y.locked && y.tds.threshold != null ? [{ label: "TDS expected", value: inr(y.tds.expected), note: `Cut above ${inr(y.tds.threshold)} a company` }] : []),
    ...(!y.locked && y.us ? [{ label: "US tax withheld", value: inr(y.us.withheld), note: `On ${inr(y.us.gross)} of US dividends` }] : []),
    { label: "Declared, still ahead", value: ahead ? inr(v.ahead_total) : "None", note: ahead ? `${v.ahead.length} ex-date${v.ahead.length === 1 ? "" : "s"}, at the shares you hold now` : "No ex-date is known yet" },
  ] : [];
  return (
    <>
      {upload}
      {v.locked && <PlanNote>Dividends by company, with the TDS expected and the US tax withheld, are on the Basic plan.</PlanNote>}
      {y && <FilterBar label="Which dividends" onReset={clear} count={narrowed ? `${left.length} of ${companies.length} companies` : undefined} moreSet={companies.length && f.amount ? 1 : 0}
        chips={companies.length ? filterChips([{ label: "Company", value: f.q, onRemove: off("q") }, { label: "Market", value: f.market, options: MARKETS, onRemove: off("market") }, { label: "Tax cut", value: f.cut, options: CUTS, onRemove: off("cut") }, { label: "Amount", value: f.amount, options: AMOUNTS, unit: "₹", onRemove: off("amount") }]) : []}
        more={companies.length > 1 ? [{ name: "The dividend", children: <Pick label="Amount" testId="tools-amount" value={f.amount} fallback="" options={AMOUNTS} onChange={(amount) => set({ amount })} custom={{ ...RUPEES, ...holdsOf(companies.map((c) => c.amount)) }} /> }] : undefined}>
        {companies.length > 1 && <FindBox label="Find a company" value={f.q} onChange={(q) => set({ q })} />}
        <Pick label="Financial year" testId="tools-year" value={String(y.fy)} onChange={(x) => { setFy(Number(x)); setMovedFrom(null); }} options={yearOptions(v.years, v.current_fy).map((o) => ({ ...o, value: String(o.value) }))} />
        {(both || f.market) && companies.length > 0 && <Pick label="Market" testId="tools-market" value={f.market} fallback="" options={MARKETS} onChange={(market) => set({ market })} />}
        {companies.length > 1 && <Pick label="Tax cut" testId="tools-cut" value={f.cut} fallback="" options={CUTS} onChange={(cut) => set({ cut })} />}
      </FilterBar>}
      {note && <p className="k-small" role="status" data-testid="dividends-read">{note}</p>}
      {(v.checking ?? 0) > 0 && <div data-testid="dividends-checking"><Working small label="Collecting the rest of your stocks' dividends…" /></div>}
      {y && movedFrom != null && movedFrom !== y.fy && <p className="k-small k-muted" data-testid="dividends-moved-year">{movedYearNote(movedFrom, y.fy, v.current_fy, "dividends")}</p>}
      {y && y.source !== "none" && <DividendPicture label={y.label} badge={y.source === "files" ? "From your files" : y.source === "estimated" ? "Estimated" : undefined} figures={figures} rows={left} all={companies.length} locked={y.locked} years={years} fy={y.fy} view={f} set={set} clear={clear} />}
      {(!y || y.source === "none") && <Card label="Dividends for the year"><EmptyState title={y ? `No dividends in ${y.label}` : "No dividends yet"}>No dividends in your files or holdings{y ? " for the year" : ""}. Upload a dividend statement above to add them.</EmptyState></Card>}
      <EstimateOnly />
      <Behind page="tax-dividends" rows={[
        companies.length > 0 && { id: "div-companies", name: `Dividends by company, ${y!.label}`, open: ahead ? "wide" : "main", count: left.length, csv: { name: "dividends by company", columns: cols, rows: left }, body: () => (
          <BehindPart label="Dividends by company">
            {left.length ? <DataTable label="Dividends by company" columns={cols} rows={left} rowKey={(c, i) => `${c.country}:${c.symbol}:${i}`} /> : <p className="k-small k-muted">No company matches the filters above.</p>}
          </BehindPart>) },
        y && y.source !== "none" && { id: "div-year", name: `Dividends, ${y.label}`, open: ahead ? "main" : companies.length > 0 ? "side" : "wide", body: () => (
          <BehindPart label="Dividends for the year">
            {y.source !== "none" && y.taxed && (
              <FieldGroup label="In the total tax estimate" info="Whether this year's dividends are counted as income in the total tax estimate on the tax report.">
                <Seg label="In the total tax estimate" options={[{ value: "in", label: "Include in the tax estimate" }, { value: "out", label: "Leave out" }]} value={y.include ? "in" : "out"} onChange={(x) => include(y.fy, x === "in")} />
              </FieldGroup>
            )}
            {/* TABLE-SWEEP: the year's totals as one table (the figure, its amount, what it counts), not tiles with lines under them */}
            <FigureTable label={`Dividends, ${y.label}`} header={y.label} valueHeader="Amount" rows={[
              { key: "income", label: "Dividend income", value: <span aria-label="Dividend income">{inr(y.total)}</span>,
                note: `${y.count} payment${y.count === 1 ? "" : "s"} from ${y.companies_count} compan${y.companies_count === 1 ? "y" : "ies"}${!y.us ? (y.tds.threshold != null ? ` · TDS above ${inr(y.tds.threshold)} a company` : " · exempt that year") : ""}` },
              // RC2B-046: with no US dividends the Indian total is the income above, the same figure twice; its note goes with the income
              ...(y.us ? [{ key: "india", label: "Indian companies", value: inr(y.india_total), note: y.tds.threshold != null ? `TDS above ${inr(y.tds.threshold)} a company` : "Exempt that year" }] : []),
              ...(!y.locked && y.tds.threshold != null ? [{ key: "tds", label: <>TDS expected <Info label="About TDS on dividends">A company cuts {+(y.tds.rate * 100).toFixed(2)}% TDS (20% without a PAN) from a resident once its dividends to you in the year are over the threshold, on the whole amount: {inr(y.tds.threshold)} for {y.label} under {y.tds.section}.{y.tds.note ? ` ${y.tds.note}` : ""} Form 26AS or the AIS shows what was actually cut.</Info></>,
                value: inr(y.tds.expected), note: `${y.tds.companies_over} compan${y.tds.companies_over === 1 ? "y" : "ies"} over the threshold${y.tds.in_file != null ? ` · ${inr(y.tds.in_file)} in your file` : ""}` }] : []),
              ...(!y.locked && y.us ? [{ key: "us", label: <>US dividends <Info label="About US dividends">The US withholds 25% under the India-US tax treaty (with a W-8BEN). In India the dividend is taxed at your slab rate, and the US tax can be claimed as a foreign tax credit, up to the Indian tax on that income, by filing {form("ftc", y.fy)} by the end of the assessment year (31 March {y.fy + 2}; Rule 128(9)).</Info></>,
                value: inr(y.us.gross), note: `${usd(y.us.gross_usd)} · US tax withheld ${usd(y.us.withheld_usd)} (${inr(y.us.withheld)}), the foreign tax credit figure` }] : []),
            ]} />
            {/* RC2B-046: the choice is the switch above; this line says only what it does, once */}
            <p className="k-small">{y.taxed ? (y.include
              ? <>Counted in the <Link className="link" to={fyLink("/tax-report", y.fy)}>total tax estimate</Link> as income from other sources, at your slab rate.</>
              : <>Not counted in the <Link className="link" to={fyLink("/tax-report", y.fy)}>total tax estimate</Link>{y.source === "estimated" ? " until you include it" : ""}.</>)
              : "Dividends were exempt in your hands before FY 2020-21 (the company paid dividend distribution tax)."}</p>
            <p className="k-note">Added up by financial year, each payment in the year of its record date. <Link className="link" to="/holdings">My Holdings</Link> shows the last 12 months instead, a different slice of the same dividends.</p>
            {y.source === "files" && y.estimate_total != null && <p className="k-note">From your holdings, the estimate for {y.label} is {inr(y.estimate_total)}.</p>}
            {y.ais_note && <p className="k-note">{y.ais_note}</p>}
            {y.unpriced > 0 && <p className="k-note">{y.unpriced} US payment{y.unpriced === 1 ? " isn't" : "s aren't"} counted: the dollar rate isn't available right now.</p>}
          </BehindPart>) },
        ahead && { id: "div-ahead", name: "Declared, ex-date still ahead", open: y && y.source !== "none" ? "side" : "wide", count: v.ahead.length, csv: { name: "dividends declared, ex-date ahead", columns: aheadCols, rows: v.ahead }, body: () => (
          <BehindPart label="Declared, ex-date still ahead">
            <p className="k-small k-muted">{inr(v.ahead_total)} at the shares you hold now. Not counted in the year until paid.</p>
            <DataTable label="Dividends declared, ex-date ahead" columns={aheadCols} rows={v.ahead} rowKey={(a, i) => `${a.symbol}:${a.ex_date}:${i}`} />
          </BehindPart>) },
        { id: "div-made", name: "How these are worked out", body: () => (
          <HowMade>
            <Notes label="How these are worked out" items={v.assumptions} />
            <Dated label="Dividends as of" iso={v.as_of} />
          </HowMade>) },
      ]} />
      {asking && <ConfirmDialog title="Delete the dividends you uploaded?" confirmLabel="Delete uploaded dividends" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>The estimate from your holdings stays, as it is worked out each time.</ConfirmDialog>}
    </>
  );
}

// ---------- advance tax ----------

/** The TDS and TCS lines and the payments, each under its own figure in the row over the picture. */
function PaidPicks({ v, onSaved }: { v: Advance & { inputs: PaidYear; schedule: Schedule }; onSaved: (n: Advance) => void }) {
  const { lines, paid, saving, save } = usePaid(v, (n) => onSaved(n as Advance)), s = v.schedule, sum = paid.reduce((n, p) => n + p.amount, 0);
  return (
    <>
      <PopButton label="TDS and TCS" text="TDS and TCS" value={inr(s.tds + (s.tcs ?? 0))} wide="form" testId="tools-tds">
        <LinesTable rows={lines} busy={saving} dividendTds={v.dividend_tds} onChange={(next, said) => save(next, paid, said)} /></PopButton>
      <PopButton label="Tax already paid" text="Tax already paid" value={inr(sum)} wide="form" testId="tools-paid">
        <PaymentsTable fy={v.fy} rows={paid} busy={saving} onChange={(next, said) => save(lines, next, said)} /></PopButton>
    </>);
}

function AdvanceTab({ at }: { at: HTMLElement | null }) {
  const acting = useActiveMember();
  const { fail, notify } = useApp();
  const [v, setV] = useState<Advance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [fy, setFy] = useState<number | null>(null);
  const asked = useAskedFy();
  const { view: f, set } = useViewState("tax-advance", ADVANCE_VIEW, ADVANCE_ALLOWED, ["regime"]);
  const [income, setIncome] = useState(false), [exempt, setExempt] = useState<Ltcg | null>();
  const [tall, setTall] = usePersisted<number>("stratlab.tools.high", 470);          // as tall as this account's picture was last time, so nothing under it moves
  // Advance tax is paid during the year, so it opens on the year running now; a year asked for by a link carries here when
  // this page has it (this year and the one before); a year picked on another page does not (RC2B-002)
  useEffect(() => {
    let live = true;
    setError(null);
    const q = new URLSearchParams({ ...(fy ? { fy: String(fy) } : {}), ...(f.regime ? { regime: f.regime } : {}) }).toString();
    api<Advance>(`/money/advance-tax${q ? `?${q}` : ""}`).then((a) => {
      if (!live) return;
      const want = fy == null ? asked : null;
      if (want != null && want !== a.fy && (want === a.current_fy || want === a.current_fy - 1)) setFy(want);
      else setV(a);
    }).catch((e) => { if (!live) return; setV(null); setError((e as Error).message); fail(e); });     // not the last year's schedule under this year's chip
    return () => { live = false; };
  }, [fy, fail, asked, tries, f.regime]);
  // this year's exemption, a bar of its own under the dates
  useEffect(() => { let live = true; api<Ltcg>("/money/ltcg").then((x) => live && setExempt(x)).catch(() => live && setExempt(null)); return () => { live = false; }; }, [tries]);
  useEffect(() => { if (v) setTall(v.empty || v.locked && !((v.plain?.tax ?? 0) > 0) ? 190 : v.fy === v.current_fy ? 600 : 470); }, [v, setTall]);
  const remind = async (on: boolean) => {
    try { await api("/money/advance-tax/reminders", { method: "PUT", body: { on } }); setV((x) => (x ? { ...x, remind: on } : x)); notify(on ? "Reminders on: 7 days and 1 day before each date." : "Reminders off."); }
    catch (e) { fail(e); }
  };
  // tax122: the reminder box ticked on the advance-tax landing (/tax/advance-tax) comes here as ?remind=1 after sign-in: turned on once, where the plan has
  // reminders (Basic); on Free the page says they are on Basic, as it always does. The mark is taken out of the address either way.
  const [search, setSearch] = useSearchParams();
  const asking = useRef(false);
  useEffect(() => {
    if (!v || asking.current || search.get("remind") !== "1") return;
    asking.current = true;
    const next = new URLSearchParams(search);
    next.delete("remind");
    setSearch(next, { replace: true });
    if (!v.remind_locked && !v.remind) void remind(true);
  }, [v, search, setSearch]);          // eslint-disable-line react-hooks/exhaustive-deps
  const remindBtn = (
    <Actions at={at}><PopButton label="Advance tax reminders" text={v?.remind ? "Reminders on" : "Remind me"} icon={<Bell size={16} />} on={v?.remind} disabled={!v} testId="tools-remind">
      <div className="hold-box" data-arrange="off">
        {/* how they come is behind the (i) (DP2-013: "Reminders by email and ph…") */}
        {v && acting === "me" && <FieldGroup label="Reminders" infoLabel="About advance tax reminders" info="By email and phone, 7 days and 1 day before each due date: to your confirmed email address and any phone notifications you set up in Account. Dates only: no amounts are sent.">
          {v.remind_locked
            ? <p className="k-small k-muted" data-testid="advance-remind-locked"><Lock />On the {v.remind_plan ?? "Basic"} plan</p>
            : <Seg label="Advance tax reminders" options={[{ value: "on", label: "On" }, { value: "off", label: "Off" }]} value={v.remind ? "on" : "off"} onChange={(x) => remind(x === "on")} />}
        </FieldGroup>}
        {v && acting === "me" && v.remind_locked && <PlanNote plan="basic">Advance tax reminders are on the {v.remind_plan ?? "Basic"} plan, with the money calendar's other reminders.</PlanNote>}
        {/* feat207cal: the coming due dates and the ITR date in your own calendar (every plan: dates of the law, nothing of yours in them) */}
        <TaxCalendar channel="tools" />
      </div>
    </PopButton></Actions>);
  if (!v) return <>{remindBtn}{error ? failedLoad("The instalments couldn't be worked out", error, () => setTries((n) => n + 1))
    : <><FilterBar label="What the year is worked out on"><Pick label="Tax year" value="" options={[{ value: "", label: "…" }]} disabled onChange={() => undefined} /></FilterBar>{loading("Working out the instalments", tall)}</>}</>;
  const s = v.schedule;
  const cols: Column<Instalment>[] = [
    { key: "by", header: "By", rowHeader: true, cell: (r) => <><b>{r.label}</b><span className="k-note"> {r.status === "passed" ? "passed" : r.status === "next" ? "next" : "ahead"}</span></> },
    { key: "share", header: "Share", numeric: true, cell: (r) => `${Math.round(r.pct * 100)}%` },
    { key: "req", header: "Due by then", numeric: true, cell: (r) => inr(r.required) },
    { key: "paid", header: "Paid by then", numeric: true, cell: (r) => inr(r.paid) },
    { key: "short", header: "Short", numeric: true, cell: (r) => <><span className={r.short > 0 ? "k-down" : undefined}>{r.short > 0 ? inr(r.short) : "–"}</span>{r.tolerated && <span className="k-sub-line">within {r.n === 0 ? "12%" : "36%"}</span>}</> },
    { key: "int", header: "234C interest", numeric: true, cell: (r) => (r.status === "passed" ? inr(r.interest_234c) : r.interest_if_missed > 0 ? <span className="k-note">{inr(r.interest_if_missed)} if not paid</span> : "–") },
  ];
  const today = v.as_of.slice(0, 10);
  const nextDue = v.dates.find((d) => d.date >= today)?.n;
  const dateCols: Column<DueDate>[] = [
    { key: "d", header: "Due by", rowHeader: true, cell: (d) => <b className={d.date < today ? "k-muted" : undefined}>{d.label}</b> },
    { key: "p", header: "Share of the year's tax, less TDS", numeric: true, cell: (d) => `${+(d.pct * 100).toFixed(0)}%` },
    ...(v.plain && v.plain.tax > 0 ? [{ key: "a", header: `Of the ${inr(v.plain.tax)} on your tax report`, numeric: true, cell: (d: (typeof v.dates)[number]) => inr(v.plain!.rows[d.n]?.amount) }] : []),
    { key: "s", header: "When", cell: (d) => (d.date < today ? <span className="k-muted">Passed</span> : d.n === nextDue ? <b>Next</b> : "Ahead") },
  ];
  const saved = v.income && !f.regime ? v.income.regime : v.income?.regime === "old" ? "new" : "old", regime = f.regime || saved, look = !!f.regime;
  const other = v.income?.saved ? v.income.other : 0, instalments = !!s && s.due && !v.tds_ask && !v.empty, shown = instalments ? shownColumns(cols, f.icols) : [];
  const saveIncome = async (year: number, x: Omit<TaxInputs, "saved">) => {
    try { await api("/tax/inputs", { method: "PUT", body: { fy: year, ...x } }); setIncome(false); setFy(year); if (f.regime) set({ regime: "" }); setTries((n) => n + 1); notify("Saved. The estimate is updated."); track("tax inputs saved", { regime: x.regime, age: x.age, resident: x.resident }); }
    catch (e) { fail(e); }
  };
  const next = s && s.next != null ? s.instalments[s.next] : undefined, st = v.standing;
  const lines: SideLine[] = s ? [
    { label: "Tax for the year", value: inr(s.tax) }, ...partLines(v.parts, other).map((x) => ({ label: x.label, value: inr(x.value) })),
    ...(s.tds + (s.tcs ?? 0) > 0 ? [{ label: "TDS and TCS taken off", value: inr(-(s.tds + (s.tcs ?? 0))) }] : []), { label: "Paid so far", value: inr(s.paid + (st?.self_assessment ?? 0)) },
    ...(s.due && !v.tds_ask ? [{ label: "Interest so far, section 234C", value: inr(s.interest_234c), tone: s.interest_234c > 0 ? "down" as const : undefined }] : []),
    ...(s.b234.applies ? [{ label: "Interest, section 234B", value: inr(s.b234.interest), tone: "down" as const }] : [])] : [];
  const p = v.payable;
  const big = !s ? null : v.tds_ask ? { title: "Advance tax for the year", value: inr(s.net), note: "Before the TDS on your salary: say below whether it was cut" }
    : p ? { title: `Payable now, ${p.label}`, value: inr(p.total), note: p.past_due ? "With the interest, as if paid and filed today" : `If paid and filed by ${dateOnly(p.due)}` }
    : !s.due ? { title: `Advance tax, ${v.label}`, value: "None due", note: `The tax less TDS is below ${inr(s.threshold)}` }
    : next ? { title: `To pay by ${next.label}`, value: inr(next.to_pay), note: next.to_pay > 0 ? `${Math.round(next.pct * 100)}% of the year's tax by then, less what is paid` : "Paid up to this date" }
    : { title: st?.status === "refund" ? "Refund due" : "Still to pay", value: inr(st?.amount ?? 0), note: "Every date has passed" };
  const plain = v.plain && v.plain.tax > 0 ? v.plain : null, ahead = plain?.rows.find((r) => r.date >= today);
  return (
    <>
      {remindBtn}
      {/* DH-021: the shares of the year's tax are shown on every plan (below); what Pro adds is said as itself */}
      {v.locked && <PlanNote>Taking off your TDS and payments, the amount still due by each date and the interest under sections 234A, 234B and 234C are on the Pro plan.</PlanNote>}
      <FilterBar label="What the year is worked out on" onReset={() => set({ regime: "" })} chips={filterChips([{ label: "Regime, for a look", value: f.regime, options: [{ value: "", label: "" }, { value: "new", label: "New" }, { value: "old", label: "Old" }], onRemove: () => set({ regime: "" }) }])}>
        <Pick label="Tax year" testId="tools-fy" value={String(v.fy)} onChange={(x) => setFy(Number(x))} options={[v.current_fy, v.current_fy - 1].map((x) => ({ value: String(x), label: `FY ${x}-${String(x + 1).slice(2)}${x === v.current_fy ? " (this year)" : ""}` }))} />
        {!v.empty && <Pick label="Regime" testId="tools-regime" value={regime} fallback={saved} options={[{ value: "new", label: "New" }, { value: "old", label: "Old" }]} onChange={(x) => set({ regime: x === saved ? "" : x })} />}
        {v.income && <PopButton label="Your income" text="Other income" value={v.income.saved ? inr(other) : "Not entered"} wide="form" at={[income, setIncome]} testId="tools-income">
          <div className="hold-box"><InputsPanel key={`${v.fy}-${v.income.other}-${v.income.regime}`} y={{ fy: v.fy, label: v.label, inputs: { ...v.income, regime: saved } }} onSave={saveIncome} /></div></PopButton>}
        {s && v.inputs && <PaidPicks key={v.fy} v={{ ...v, inputs: v.inputs, schedule: s }} onSaved={(n) => { setV(n); if (f.regime) setTries((x) => x + 1); }} />}
      </FilterBar>
      {/* DH-020: a year before still owes tax: said at the top, with a way to it */}
      {v.owed && v.owed.fy !== v.fy && (
        <Notice label="Tax still unpaid" action={{ label: `Show ${v.owed.label}`, onClick: () => setFy(v.owed!.fy) }}>
          <b>{v.owed.label}: {inr(v.owed.total)} still unpaid</b>, with the interest on it. Self-assessment tax is paid before the return is filed (section 140A); the return's due date is {dateOnly(v.owed.due)}.
        </Notice>
      )}
      {v.opened_on_owed && <p className="k-small k-muted" data-testid="advance-owed-year">Opened on {v.label}: its tax is still unpaid. Pick {`FY ${v.current_fy}-${String(v.current_fy + 1).slice(2)}`} under Tax year for this year's instalments.</p>}
      {look && <p className="k-small k-muted" data-testid="tools-look">Worked out on the {regime} regime, for a look: your saved choice is the {saved} one, and nothing is changed.</p>}

      {v.empty ? <Card label="Advance tax amounts"><NothingYet fy={v.fy} label={v.label} /></Card>
        : s && big ? <AdvancePicture label={v.label} rows={s.instalments} part view={f} set={set} now={v.fy === v.current_fy} exemption={exempt && exempt.fy !== v.fy ? null : exempt?.exemption ?? exempt as null | undefined} side={{ ...big, label: `What ${v.label}'s advance tax is made of`, lines }} />
        : plain && <AdvancePicture label={v.label} rows={v.dates.map((d) => ({ n: d.n, label: d.label, required: plain.rows[d.n]?.amount ?? 0, paid: 0, status: d.date < today ? "passed" : d.n === nextDue ? "next" : "later" }))} part={false} view={f} set={set} now={v.fy === v.current_fy}
          exemption={exempt && exempt.fy !== v.fy ? null : exempt?.exemption ?? exempt as null | undefined}
          side={{ title: ahead ? `Its share by ${ahead.label}` : `Tax for ${v.label}`, value: inr(ahead?.amount ?? plain.tax), note: "Before TDS and what you paid", label: `${v.label}'s tax`, lines: [{ label: "Tax for the year", value: inr(plain.tax) }, ...(ahead ? [{ label: "Share due by then", value: `${Math.round(ahead.pct * 100)}%` }] : [])] }} />}
      <EstimateOnly />

      <Behind page="tax-advance" rows={[
        // a date already gone is marked, and the next one (DP2-013: 15 Jun and 15 Sep showed as if still ahead)
        { id: "due-dates", name: instalments ? `Four instalments, ${v.label}` : `Due dates, ${v.label}`, open: "wide", csv: instalments ? { name: `advance tax instalments ${v.label}`, columns: shown, rows: s.instalments } : { name: `advance tax dates ${v.label}`, columns: dateCols, rows: v.dates }, body: () => (
          <BehindPart label="Advance tax due dates" tools={instalments ? <ColumnPick all={cols} value={f.icols} onChange={(icols) => set({ icols })} /> : undefined}>
            {instalments ? <DataTable label="Instalments" columns={shown} rows={s.instalments} rowKey={(r) => String(r.n)} />
              : <DataTable label="Due dates" rows={v.dates} rowKey={(d) => String(d.n)} rowAttrs={(d): Record<string, string> => (d.date < today ? { "data-passed": "" } : {})} columns={dateCols} />}
            <p className="k-note">Each date counts what was paid before it{plain ? "; the amounts are of the tax report's figure before TDS" : ""}. Advance tax is due when the year's tax less TDS is {inr(v.threshold)} or more (section 208; section 404 of the Income-tax Act, 2025 from FY 2026-27).</p>
          </BehindPart>) },
        s && v.payable && { id: "payable-now", name: `Payable now, ${v.payable.label}`, open: "main", body: () => <BehindPart label="Payable now"><PayableCard p={v.payable!} /></BehindPart> },
        s && !v.empty && { id: "what-due", name: "What is due", open: v.payable ? undefined : "main", body: () => (
          <BehindPart label="Advance tax amounts">
            <FigureTable label="What is due" header={v.label} valueHeader="Amount" rows={[
              { key: "tax", label: "Tax for the year (estimate)", value: <span aria-label="Tax for the year">{inr(s.tax)}</span>,
                note: <>From the <Link className="link" to={fyLink("/tax-report", v.fy)}>tax report</Link>{v.income_saved ? "" : ", no other income entered"}{v.dividends_in_estimate ? ` · ${inr(v.dividends_in_estimate)} of dividends in it` : ""}</> },
              { key: "tds", label: "Less TDS", value: inr(s.tds > 0 ? -s.tds : 0), note: v.tds_ask ? <a className="link" href="#tax-paid-tools">None entered: was tax cut on your salary?</a> : s.tds > 0 ? "As you entered it" : "None entered" },          // TABLE-SWEEP: taken off, so signed as in the payable table
              ...(s.tcs ? [{ key: "tcs", label: "Less TCS", value: inr(-s.tcs), note: "As you entered it" }] : []),
              { key: "net", label: "Advance tax for the year", value: <span aria-label="Advance tax for the year">{s.due ? inr(s.net) : "None due"}</span>, note: v.tds_ask ? "Before the TDS on your salary" : s.due ? `${inr(s.paid)} paid so far` : `Below ${inr(s.threshold)}` },
              ...(s.due ? [{ key: "234c", label: "Interest so far (234C)", value: v.tds_ask ? "–" : inr(s.interest_234c), tone: s.interest_234c > 0 ? "down" : undefined, note: v.tds_ask ? "Worked out once the TDS on your salary is entered" : "On instalments already due" }] : []),
              ...(s.b234.applies ? [{ key: "234b", label: "Interest (234B)", value: inr(s.b234.interest), tone: "down", note: b234Note(s.b234, inr) }] : []),
            ]} />
            <Notes label="How the advance tax is worked out" items={v.tds_ask ? s.steps.slice(0, 1) : s.steps} />
          </BehindPart>) },
        // tax106: the AIS or Form 26AS read, and still to pay; the TDS lines and the payments are in the row over the picture
        s && v.inputs && { id: "tax-paid-tools", name: `Taxes paid and still to pay, ${v.label}`, open: v.empty ? "wide" : "side", body: () => (
          <BehindPart label="Taxes paid" info="Add or change the lines under TDS and TCS, and the payments under Tax already paid, at the top of the page.">
            <Card>
              <CardHead title={`Taxes paid and still to pay, ${v.label}`} info="The year's estimated tax less the TDS, TCS, advance tax and self-assessment tax already paid, with interest under sections 234A, 234B and 234C worked out from the dates you enter. An estimate, not tax advice; check with a CA." />
              <TaxesPaid key={v.fy} v={v} apart onSaved={(n) => setV(n as Advance)} />
            </Card>
          </BehindPart>) },
        !v.locked && { id: "filed-return", name: "From a filed return", tab: "Filed return", what: "losses to carry forward and taxes paid, read from an ITR you filed", body: () => (
          <BehindPart label="From a filed return"><FiledReturnLoader years={[v.current_fy - 1, v.current_fy - 2]} onChanged={() => setTries((n) => n + 1)} /></BehindPart>) },
        { id: "advance-made", name: "The rules, in plain words", body: () => (
          <HowMade>
            <Notes label="The rules" items={[
              "15% of the year's tax less TDS by 15 June, 45% by 15 September, 75% by 15 December and all of it by 15 March.",
              "Capital gains and dividends that arise after a due date go into the instalments still to come (by 31 March when none is left), without interest when paid by then.",
              "Section 234C: 1% a month on each instalment's shortfall, for 3 months (1 month for March). None for June when 12% was paid by then, none for September when 36% was.",
              "Section 234B: when advance tax paid by 31 March is under 90% of the tax, 1% a month on the shortfall from 1 April until it is paid. A self-assessment payment (one dated after 31 March) stops it on the amount paid.",
              "From FY 2026-27 the Income-tax Act, 2025 numbers these sections 404 (who pays), 424 (234B) and 425 (234C).",
            ]} />
            {/* the assumptions under their own heading, in the same size as the rules above them (DP2-013: two sizes of bullet) */}
            <h3 className="k-sub">Assumptions</h3>
            <Notes label="Assumptions" items={v.assumptions} />
            <Dated label="Worked out" iso={v.as_of} />
          </HowMade>) },
      ]} />
    </>
  );
}

/** DH-003: what a past year still needs, as one figure, with each line that makes it up. */
function PayableCard({ p }: { p: Payable }) {
  return (
    <Card label="Payable now">
      <CardHead title={`Payable now, ${p.label}`} info="The tax as the return rounds it, less the TDS and the advance and self-assessment tax you entered, plus interest under sections 234A (a late return), 234B and 234C, and the section 234F fee once the due date has passed. The whole is rounded to ₹10 as the return rounds it (section 288B)." />
      <b className="k-big" aria-label="Payable now">{inr(p.total)}</b>
      {p.interest_held && <p className="k-small" data-testid="payable-held"><b>Before the TDS on your salary:</b> no TDS is entered, so all of the salary's tax is in this figure and no interest is worked out yet. Answer it under Taxes paid.</p>}
      {/* Release 225: which of the law's tests need a return, from backend return_duty; never "no return is needed" from the income alone */}
      {p.return?.text && <p className="k-note" data-testid="payable-return">Return for {p.label}: {p.return.text}.</p>}
      <p className="k-note">{p.past_due ? `The return's due date, ${dateOnly(p.due)}, has passed: worked out as if paid and filed today. Interest under sections 234A and 234B grows by 1% a month of the tax unpaid.`
        : `Worked out as if paid, and the return filed, by its due date, ${dateOnly(p.due)}. Each month after it adds interest under sections 234A and 234B.`}
        {p.refund > 0.5 ? ` TDS and tax paid are more than the tax by ${inr(p.refund)}.` : ""}</p>
      <FigureTable label="How the payable figure adds up" header="Line" valueHeader="Amount" noteHeader={null} rows={p.lines.map((l, i) => {
        // TABLE-SWEEP: the last line is the figure the lines add up to, so it reads as the total
        const total = i === p.lines.length - 1;
        return { key: l.label, label: total ? <b>{l.label}</b> : l.label, value: total ? <b>{inr(l.amount)}</b> : inr(l.amount) };
      })} />
    </Card>
  );
}

// ---------- the long-term exemption ----------
function LtcgTab() {
  const { fail } = useApp();
  const [v, setV] = useState<Ltcg | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const { view: f, set, reset } = useViewState("tax-lots", LOTS_VIEW, LOTS_ALLOWED, ["q"]);
  useEffect(() => {
    let live = true;
    setError(null);
    api<Ltcg>("/money/ltcg").then((x) => live && setV(x)).catch((e) => { if (!live) return; setError((e as Error).message); fail(e); });
    return () => { live = false; };
  }, [fail, tries]);
  if (!v) return error ? failedLoad("Your lots couldn't be read", error, () => setTries((n) => n + 1)) : <><FilterBar label="Which lots"><Pick label="Long-term within" value="" options={[{ value: "", label: "…" }]} disabled onChange={() => undefined} /></FilterBar>{loading("Checking your lots", 480)}</>;
  const lock = v.locked && <PlanNote>Each open lot's long-term gain and the lots turning long-term are on the Pro plan.</PlanNote>;
  if (!v.trades) {
    return <>{lock}<EmptyState title="No trades yet" action={{ label: "Open the tax report", to: "/tax-report" }}>Upload your tradebooks on the tax report to see the exemption used and your open lots.</EmptyState><EstimateOnly /></>;
  }
  const name = (k: string) => v.names[k]?.symbol ?? k;
  const ex = v.exemption;
  const has = (r: { key: string; gain: number }, term: "LT" | "ST") => passesLot({ name: name(r.key), term, gain: r.gain }, f);
  const most = daysAhead(f.within), soon = v.soon.filter((r) => has(r, "ST") && (most == null || r.days_left <= most)), long = v.long.filter((r) => has(r, "LT")), below = v.below_cost.rows.filter((r) => has({ key: r.key, gain: -Math.abs(r.loss) }, r.term));
  const open = [...v.long.map((r) => ({ ...r, term: "LT" as const })), ...v.soon.map((r) => ({ ...r, term: "ST" as const }))], lots = open.filter((r) => has(r, r.term)).sort((a, b) => b.gain - a.gain);
  const narrowed = LOTS_FILTERS.some((k) => k !== "within" && f[k] !== LOTS_VIEW[k]), clear = () => reset([...LOTS_FILTERS]), off = (k: (typeof LOTS_FILTERS)[number]) => () => set({ [k]: LOTS_VIEW[k] });
  const longCols: Column<LtLot>[] = [
    { key: "s", header: "Stock", rowHeader: true, cell: (r) => <><b>{name(r.key)}</b>{r.grandfathered && <span className="k-note"> grandfathered</span>}{r.bonus && <span className="k-note"> bonus</span>}</> },
    { key: "b", header: "Bought", numeric: true, cell: (r) => dateOnly(r.bought) },
    { key: "q", header: "Qty", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "c", header: "Cost for tax", numeric: true, cell: (r) => inr(r.cost) },
    { key: "v", header: "Value today", numeric: true, cell: (r) => inr(r.value) },
    { key: "g", header: "Gain if sold today", numeric: true, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
  ];
  const soonCols: Column<SoonLot>[] = [
    { key: "s", header: "Stock", rowHeader: true, cell: (r) => <b>{name(r.key)}</b> },
    { key: "b", header: "Bought", numeric: true, cell: (r) => dateOnly(r.bought) },
    { key: "q", header: "Qty", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "f", header: "Long-term from", numeric: true, cell: (r) => dateOnly(r.long_from) },
    { key: "d", header: "Days left", numeric: true, cell: (r) => r.days_left },
    { key: "g", header: "Gain today", numeric: true, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
  ];
  const belowCols: Column<BelowLot>[] = [
    { key: "s", header: "Stock", rowHeader: true, cell: (r) => <b>{name(r.key)}</b> },
    { key: "b", header: "Bought", numeric: true, cell: (r) => dateOnly(r.bought) },
    { key: "q", header: "Qty", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "l", header: "Below cost by", numeric: true, cell: (r) => <span className="k-down">{inr(r.loss)}</span> },
    { key: "t", header: "Term today", cell: (r) => (r.term === "LT" ? "Long-term" : `Short-term, long-term from ${dateOnly(r.long_from)}`) },
  ];
  // a locked figure is "–" with the lock, never a 0 that reads as a fact (DP2-003)
  const lockedFig = (key: string, label: string) => ({ key, label, value: <span aria-label={`${label}: on the Pro plan`}><Lock />–</span>, note: "On the Pro plan" });
  const none = <p className="k-small k-muted">No open lot matches the filters above.</p>;
  const figures: StripFigure[] = [
    { label: "Exemption left", value: inr(ex.left), note: `Of ${inr(ex.limit)}; it doesn't carry forward` },
    { label: "Long-term gains realised", value: inr(ex.realised_lt_net), tone: signTone(ex.realised_lt_net), note: `Short-term ${inr(ex.realised_st_net)}` },
    ...(v.open_lt ? [{ label: "Open long-term lots", value: String(v.open_lt.lots), note: `Unrealised gains ${inr(v.open_lt.gains)}` }] : []),
    ...(v.soon_counts ? [{ label: "Turning long-term", value: String(v.soon_counts["90"]), note: "In the next 90 days" }] : []),
  ];
  return (
    <>
      {lock}
      {!v.locked && open.length > 0 && <FilterBar label="Which lots" onReset={clear} count={narrowed ? `${lots.length} of ${open.length} open lots` : undefined}
        chips={filterChips([{ label: "Stock", value: f.q, onRemove: off("q") }, { label: "Long-term within", value: f.within, fallback: "90", options: WITHIN, unit: "days", onRemove: off("within") }, { label: "Term today", value: f.term, options: LOT_TERMS, onRemove: off("term") }, { label: "Gain or loss", value: f.gain, options: LOT_GAINS, unit: "₹", onRemove: off("gain") }])}>
        {open.length > 1 && <FindBox label="Find a stock" value={f.q} onChange={(q) => set({ q })} />}
        <Pick label="Long-term within" testId="tools-within" value={f.within} fallback="90" options={WITHIN} onChange={(within) => set({ within })} custom={{ kind: "days", min: 1, max: 366 }} />
        <Pick label="Term today" testId="tools-term" value={f.term} fallback="" options={LOT_TERMS} onChange={(term) => set({ term })} />
        <Pick label="Gain or loss" testId="tools-gain" value={f.gain} fallback="" options={LOT_GAINS} onChange={(gain) => set({ gain })} custom={{ ...RUPEES, ...holdsOf(open.map((r) => r.gain)) }} />
      </FilterBar>}
      <LotsPicture label={v.label} figures={figures} exemption={ex} today={v.as_of.slice(0, 10)} soon={soon} lots={lots} all={open.length} locked={v.locked} view={f} name={name} clear={clear} />
      <EstimateOnly />
      <Behind page="tax-lots" rows={[
        !v.locked && { id: "lots-soon", name: "Turning long-term", open: "wide", count: soon.length, csv: { name: "lots turning long-term", columns: soonCols, rows: soon }, body: () => (
          <BehindPart label="Turning long-term" info="A sale before the date shown is short-term (20% from 23 July 2024); from that date it is long-term (12.5% above the exemption).">
            {soon.length === 0 ? <EmptyState title={`Nothing turns long-term in ${inDays(f.within)}`}>No open lot turns long-term in {inDays(f.within)}.</EmptyState>
              : <DataTable label="Lots turning long-term" columns={soonCols} rows={soon} rowKey={(r, i) => `${r.key}${r.bought}${r.qty}-${i}`} rowAttrs={(r) => ({ title: r.text })} />}
          </BehindPart>) },
        !v.locked && { id: "lots-long", name: "Open long-term lots at today's price", open: "wide", count: long.length, csv: { name: "open long-term lots", columns: longCols, rows: long }, body: () => (
          <BehindPart label="Open long-term lots at today's price" info="Each figure is arithmetic: if a lot were sold today at the latest price, its long-term gain would be the value less the cost for tax (with charges, and the 31 Jan 2018 price for older lots).">
            {v.long.length === 0 ? <EmptyState title="No open long-term lots">No open lot has been held for more than 12 months{v.unpriced ? " with a price today" : ""}.</EmptyState>
            : !long.length ? none : <DataTable label="Open long-term lots" columns={longCols} rows={long} rowKey={(r, i) => `${r.key}${r.bought}${r.qty}-${i}`} rowAttrs={(r) => ({ title: r.text })} />}
          </BehindPart>) },
        { id: "lots-year", name: `Long-term exemption, ${v.label}`, tab: "The exemption", open: v.locked ? "wide" : undefined, body: () => (
          <BehindPart label="Long-term exemption">
        <FigureTable label={`Long-term exemption, ${v.label}`} header={v.label} valueHeader="Figure" rows={[
          { key: "used", label: "Used by gains realised", value: <span aria-label="Exemption used">{inr(ex.used)}</span>, note: `Of ${inr(ex.limit)} · ${inr(ex.left)} left` },
          { key: "lt", label: ex.realised_us_lt_net != null ? "Long-term gains realised, Indian shares and funds (net)" : "Long-term gains realised (net)", value: inr(ex.realised_lt_net), tone: signTone(ex.realised_lt_net), note: `Short-term ${inr(ex.realised_st_net)}` },
          v.open_lt ? { key: "open", label: "Open long-term lots", value: v.open_lt.lots, note: `Unrealised gains ${inr(v.open_lt.gains)}${v.open_lt.losses < 0 ? ` · losses ${inr(v.open_lt.losses)}` : ""}` } : lockedFig("open", "Open long-term lots"),
          v.soon_counts ? { key: "soon", label: "Turning long-term soon", value: v.soon_counts["90"], note: `${v.soon_counts["30"]} in 30 days · ${v.soon_counts["60"]} in 60 · ${v.soon_counts["90"]} in 90` } : lockedFig("soon", "Turning long-term soon"),
        ]} />
        {ex.limit > 0 && ex.used > 0 && <Meter pct={(ex.used / ex.limit) * 100} />}
        <p className="k-small">{inr(ex.left)} of this year's {inr(ex.limit)} exemption is unused. It doesn't carry forward to next year.</p>
        {ex.realised_us_lt_net != null && <p className="k-small k-muted" data-testid="ltcg-us-apart">{usSharesNote(ex.realised_us_st_net, ex.realised_us_lt_net, inr)} The exemption is for Indian shares and equity funds only.</p>}
          </BehindPart>) },
        !v.locked && { id: "lots-below", name: "Open lots below cost", tab: "Below cost", count: below.length, csv: { name: "open lots below cost", columns: belowCols, rows: below }, body: () => (
          <BehindPart label="Open lots below cost">
          {v.below_cost.rows.length === 0 ? <EmptyState title="No open lot below its cost">No open lot is below its cost at today's price.</EmptyState>
            : !below.length ? none : <DataTable label="Open lots below cost" columns={belowCols} rows={below} rowKey={(r, i) => `${r.key}${r.bought}${r.qty}-${i}`} />}
          </BehindPart>) },
        { id: "lots-made", name: "The facts behind it", body: () => (
          <HowMade>
        <Notes label="The rules" items={v.facts} />
        {v.unpriced > 0 && <p className="k-note">{v.unpriced} lot{v.unpriced === 1 ? " has" : "s have"} no price today{v.prices ? "" : " (live prices are offline right now)"}.</p>}
        <Dated label="Prices as of" iso={v.as_of} />
          </HowMade>) },
      ]} />
    </>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function TaxToolsPage() {
  return <MemberScope><TaxToolsPageInner /></MemberScope>;
}
