import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { TaxPassCard } from "../../components/TaxPass";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { asOf as asOfText, dateOnly, inr, money, qty as qtyText, signTone } from "../../lib/format";
import { Bell, Lock, Trash, Upload } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { Card, CardHead, type Column, ConfirmDialog, DataTable, EmptyState, ErrorState, FieldGroup, Notice, PlanNote, Seg, UploadButton, UploadProblem, useUploadProblem, Notes, Working } from "../../components/kit";
import { FactBoxes, FigureLine, SlimRow, Tag } from "../../components/kit/blocks";
import { SwitchBox } from "../../components/Switch";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns, useOpenRow } from "../../components/viz";
import { fyRole, movedYearNote, openFy } from "../../lib/fy";
import { useAskedFy, useTellFy } from "../../lib/useFy";
import { usePersisted } from "../../lib/persist";
import { useEvenPairs } from "../../lib/evenPairs";
import { useViewState } from "../../lib/viewState";
import { ADVANCE_ALLOWED, ADVANCE_SHOW, ADVANCE_VIEW, AMOUNTS, CUTS, dayInWords, daysAhead, DIVIDEND_ALLOWED, DIVIDEND_FILTERS, DIVIDEND_SORTS, DIVIDEND_VIEW, LOT_GAINS, LOT_TERMS, LOTS_ALLOWED, LOTS_FILTERS, LOTS_VIEW, MARKETS, passesLot, payers, RUPEES, WITHIN,
  type Advance, type Ahead, type BelowLot, type Company, type Dividends, type DueDate, type Instalment, type Ltcg, type LtLot, type SoonLot } from "../../lib/taxTools";
import type { TaxInputs } from "../../components/TaxIncome";
import { FiledReturnLoader } from "../../components/FiledReturn";
import { MemberScope, useActiveMember } from "../../components/MemberScope";
import { TaxCalendar } from "../../components/TaxCalendar";
import { CompanyRows, DividendFigures, DividendNotes, DueBoxes, EveryLot, ExemptionCard, ExemptionLine, LeftForYear, LongRows, PayableCard, SoonRows, StatementDoor, StillComing, Working as WorkingOut, type DateRow } from "./TaxToolsParts";
import "../../components/holdpic.css";

/* /money/tax-tools: advance tax by date, dividends and the TDS on them, and the tax-free long-term gains, built on the tax report and My Holdings. Estimates and arithmetic on the user's
 * own figures. Rebuilt to the approved design on 30 Dec 2026: the due dates as four boxes with the year's sum under them, the dividends by company beside what is still coming, the lots
 * by the day each turns long-term beside the ones that have; what each is made of is in TaxToolsParts.tsx, its choices and what the server sends in lib/taxTools.ts. */

const usd = (v: number | null | undefined) => money(v, "USD", 2);
// DH-022: on a phone the third tab's short name keeps the three on one line. (Its name was "Long-term exemption" until 30 Dec 2026; the address is the same.)
const TABS = [["advance", "Advance tax", undefined], ["dividends", "Dividends", undefined], ["ltcg", "Tax-free gains", "Tax-free"]] as const;
type Tab = (typeof TABS)[number][0];
const DISCLAIMER = "Estimates and arithmetic on your own figures, not tax advice. Check them with a chartered accountant (CA) before you file or pay tax.";
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };
const Dated = ({ label, iso }: { label: string; iso: string | null | undefined }) => (asOfText(iso) ? <p className="k-note">{label} {asOfText(iso)}.</p> : null);

/** The tab's own choices and buttons in the page's title row: before the switch between the tabs, and after it. */
function Actions({ at, children }: { at: HTMLElement | null; children: ReactNode }) { return at && createPortal(children, at); }
const EstimateOnly = () => <p className="k-small k-muted" data-testid="tools-notes"><b>Estimate only.</b> {DISCLAIMER}</p>;

function TaxToolsPageInner() {
  const [params, setParams] = useSearchParams();
  // a link that names a year and no tab comes from a year's dividends (My Holdings, the tax report); else the page opens on what is due (Release 246)
  const tab: Tab = (TABS.find(([t]) => t === params.get("tab"))?.[0]) ?? (params.get("fy") ? "dividends" : "advance");
  // a tab's own filters stay with it: the address keeps the year asked for and nothing else
  const go = (t: Tab) => setParams((p) => { const n = new URLSearchParams(); if (p.get("fy")) n.set("fy", p.get("fy")!); n.set("tab", t); return n; }, { replace: true });
  const [picks, setPicks] = useState<HTMLElement | null>(null), [slot, setSlot] = useState<HTMLElement | null>(null);
  return (
    // each tab says its own lock in the same place, at its top (DP2-012: the page's note showed on two tabs and an inline one on
    // the third); the dividend detail is Basic, the amounts and lots Pro, so one page note can't say both
    <div className="k-page" data-plan-notes="own">
      <CalmHead eyebrow="Money · Tax" title="Tax tools" label="Tax tools"
        lede="Worked out from your own trades."
        info={<>The dividends you received and the TDS on them, the advance tax due by each date, and how much of this year's long-term gains exemption is used. Built on your <Link className="link" to="/tax-report">tax report</Link> and <Link className="link" to="/holdings">holdings</Link>. Only you can see these figures.</>} infoLabel="What these tools cover">
        <span className="calm-slot" ref={setPicks} />
        <Seg label="Tax tools" options={TABS.map(([value, label, short]) => ({ value, label, short }))} value={tab} onChange={(t) => go(t as Tab)} />
        <span className="calm-slot" ref={setSlot} />
      </CalmHead>
      <TaxPassCard source="tax_tools" />
      {tab === "advance" && <AdvanceTab at={slot} picks={picks} onTab={go} />}
      {tab === "dividends" && <DividendsTab at={slot} picks={picks} />}
      {tab === "ltcg" && <LtcgTab />}
    </div>
  );
}

const yearOptions = (years: { fy: number; label: string }[], current: number) => years.map((x) => ({ value: x.fy, label: `${x.label}${fyRole(x.fy, current) ? ` (${fyRole(x.fy, current)})` : ""}` }));
/** The place of the year in the title row while the page reads. */
const waitPick = (at: HTMLElement | null) => <Actions at={at}><Pick label="Tax year" value="" options={[{ value: "", label: "…" }]} disabled onChange={() => undefined} /></Actions>;
const loading = (label: string, high: number) => <Card className="viz-card"><div className="viz-part"><PictureWait high={high} label={label} /></div></Card>;
/** A first load that failed: what happened and a way to try again, not a skeleton for ever. */
const failedLoad = (title: string, message: string, retry: () => void) => <ErrorState title={title} action={{ label: "Try again", onClick: retry }}>{message}</ErrorState>;

type Slots = { at: HTMLElement | null; /** before the switch between the tabs */ picks: HTMLElement | null };

// ---------- dividends ----------
const DIVIDEND_INFO = "Upload your broker's dividend statement as CSV or Excel, with columns for the date, the company (symbol, name or ISIN) and the amount (or quantity and dividend a share); TDS and currency are optional (USD for US dividends). A tax P&L ZIP uploaded to the tax report brings its dividend sheet too. Without a file, the year is estimated from your holdings and the dividends the companies declared.";

function DividendsTab({ at, picks }: Slots) {
  useEvenPairs();          // in the tab itself: it is the one drawn again when its figures come
  const { fail, notify } = useApp();
  const [v, setV] = useState<Dividends | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [fy, setFy] = useState<number | null>(null);
  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const tellFy = useTellFy(), asked = useAskedFy();             // a link's year ("?fy=2026", from My Holdings) is the year it opens on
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
  if (!v) return <>{upload}{error ? failedLoad("Your dividends couldn't be read", error, () => setTries((n) => n + 1)) : <>{waitPick(picks)}{loading("Adding up your dividends", 640)}</>}</>;
  const companyCols: Column<Company>[] = [
    { key: "co", header: "Company", rowHeader: true, cell: (c) => <><b>{c.symbol}</b>{c.country === "US" && <span className="k-note"> US</span>}</> },
    { key: "n", header: "Payments", numeric: true, cell: (c) => c.count },
    { key: "amt", header: "Amount", numeric: true, cell: (c) => <>{inr(c.amount)}{c.amount_usd != null && <span className="k-sub-line">{usd(c.amount_usd)}</span>}</> },
    { key: "tds", header: "TDS expected", numeric: true, cell: (c) => (c.country === "IN" ? inr(c.tds_expected) : "–") },
    { key: "us", header: "US tax withheld", numeric: true, cell: (c) => (c.country === "US" ? usd(c.withheld_usd) : "–") },
    { key: "last", header: "Last paid", numeric: true, cell: (c) => dateOnly(c.last) },
  ];
  const aheadCols: Column<Ahead>[] = [
    { key: "s", header: "Stock", rowHeader: true, cell: (a) => <><b>{a.symbol}</b><span className="k-sub-line">{a.label ?? "Dividend"}</span></> },
    { key: "ex", header: "Ex-date", numeric: true, cell: (a) => dateOnly(a.ex_date) },
    { key: "q", header: "Shares", numeric: true, cell: (a) => qtyText(a.qty) },
    { key: "ps", header: "A share", numeric: true, cell: (a) => money(a.per_share, a.currency === "USD" ? "USD" : "INR", 2) },
    { key: "amt", header: "Amount", numeric: true, cell: (a) => money(a.amount, a.currency === "USD" ? "USD" : "INR", 0) },
  ];
  const ahead = v.ahead.length > 0, years = v.years.filter((x) => x.count > 0).length > 1, some = !!y && y.source !== "none", side = ahead || years;
  const cols = companyCols.filter((c) => c.key !== "us" || companies.some((x) => x.country === "US")), shown = shownColumns(cols, f.cols);          // no "US tax withheld" column standing empty when every company is Indian (TABLE-SWEEP)
  return (
    <>
      {upload}
      {y && <Actions at={picks}><Pick label="Tax year" testId="tools-year" value={String(y.fy)} onChange={(x) => { setFy(Number(x)); tellFy(Number(x), { tab: "dividends" }); setMovedFrom(null); }} options={yearOptions(v.years, v.current_fy).map((o) => ({ ...o, value: String(o.value) }))} /></Actions>}
      {v.locked && <PlanNote>Dividends by company, with the TDS expected and the US tax withheld, are on the Basic plan.</PlanNote>}
      {note && <p className="k-small" role="status" data-testid="dividends-read">{note}</p>}
      {(v.checking ?? 0) > 0 && <div data-testid="dividends-checking"><Working small label="Collecting the rest of your stocks' dividends…" /></div>}
      {y && movedFrom != null && movedFrom !== y.fy && <p className="k-small k-muted" data-testid="dividends-moved-year">{movedYearNote(movedFrom, y.fy, v.current_fy, "dividends")}</p>}
      {(!y || y.source === "none") && <Card label="Dividends for the year"><EmptyState title={y ? `No dividends in ${y.label}` : "No dividends yet"}>No dividends in your files or holdings{y ? " for the year" : ""}. Upload a dividend statement above to add them.</EmptyState></Card>}
      <Behind page="tax-dividends" rows={[
        some && { id: "div-year", name: `Dividends, ${y!.label}`, open: "wide", what: "what came in the year, the tax cut from it, and whether it is in your tax estimate", body: () => (
          <BehindPart label="Dividends for the year" tools={<Tag tint={y!.source === "files" ? "green" : "grey"}>{y!.source === "files" ? "From your files" : "Estimated"}</Tag>}>
            <div className="tt-left">
              <DividendFigures y={y!} ahead={v.ahead} aheadTotal={v.ahead_total} />
              {y!.taxed && <SwitchBox testId="tools-include" name="Count these dividends in your tax estimate" line={y!.include ? "Counted in the total tax estimate on the tax report" : "Left out of the total tax estimate on the tax report"} icon="receipt" tint={y!.include ? "green" : "grey"} on={y!.include} onChange={(on) => void include(y!.fy, on)} />}
              <DividendNotes y={y!} />
            </div>
          </BehindPart>) },
        some && companies.length > 0 && { id: "div-companies", name: "By company", open: side ? "main" : "wide", count: left.length, what: "each company's dividends with the tax cut from them", csv: { name: "dividends by company", label: `Dividends by company, ${y!.label}`, columns: shown, rows: left }, body: () => (
          <BehindPart label="Dividends by company">
            {companies.length > 1 && <FilterBar label="Which dividends" onReset={clear} count={narrowed ? `${left.length} of ${companies.length} companies` : undefined} moreSet={f.amount ? 1 : 0}
              chips={filterChips([{ label: "Company", value: f.q, onRemove: off("q") }, { label: "Market", value: f.market, options: MARKETS, onRemove: off("market") }, { label: "Tax cut", value: f.cut, options: CUTS, onRemove: off("cut") }, { label: "Amount", value: f.amount, options: AMOUNTS, unit: "₹", onRemove: off("amount") }])}
              more={[{ name: "The dividend", children: <Pick label="Amount" testId="tools-amount" value={f.amount} fallback="" options={AMOUNTS} onChange={(amount) => set({ amount })} custom={{ ...RUPEES, ...holdsOf(companies.map((c) => c.amount)) }} /> }]}>
              <FindBox label="Find a company" value={f.q} onChange={(q) => set({ q })} />
              {(both || f.market) && <Pick label="Market" testId="tools-market" value={f.market} fallback="" options={MARKETS} onChange={(market) => set({ market })} />}
              <Pick label="Tax cut" testId="tools-cut" value={f.cut} fallback="" options={CUTS} onChange={(cut) => set({ cut })} />
              <Pick label="Sort" value={f.sort} fallback="amount" options={DIVIDEND_SORTS} onChange={(sort) => set({ sort })} />
              <ColumnPick all={cols} value={f.cols} onChange={(cols) => set({ cols })} />
            </FilterBar>}
            {left.length ? <CompanyRows rows={left} shown={new Set(shown.map((c) => c.key))} label={y!.label} /> : <EmptyState title="No company matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another amount, or another word.</EmptyState>}
          </BehindPart>) },
        side && { id: "div-ahead", name: ahead ? "Still coming" : "By financial year", open: some && companies.length > 0 ? "side" : "wide", count: ahead ? v.ahead.length : undefined, what: "dividends declared whose ex-date hasn't come, and each year's total", csv: ahead ? { name: "dividends declared, ex-date ahead", label: "Dividends declared, ex-date ahead", columns: aheadCols, rows: v.ahead } : null, body: () => (
          <BehindPart label="Declared, ex-date still ahead"><StillComing v={v} fy={y?.fy ?? v.current_fy} /></BehindPart>) },
        { id: "div-made", name: "How these are worked out", body: () => (
          <HowMade>
            <Notes label="How these are worked out" items={v.assumptions} />
            <Dated label="Dividends as of" iso={v.as_of} />
          </HowMade>) },
      ]} />
      <EstimateOnly />
      {asking && <ConfirmDialog title="Delete the dividends you uploaded?" confirmLabel="Delete uploaded dividends" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>The estimate from your holdings stays, as it is worked out each time.</ConfirmDialog>}
    </>
  );
}

// ---------- advance tax ----------

function AdvanceTab({ at, picks, onTab }: Slots & { onTab: (t: Tab) => void }) {
  useEvenPairs();
  const acting = useActiveMember();
  const { fail, notify } = useApp();
  const [v, setV] = useState<Advance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [fy, setFy] = useState<number | null>(null);
  const tellFy = useTellFy(), asked = useAskedFy();
  const { view: f, set } = useViewState("tax-advance", ADVANCE_VIEW, ADVANCE_ALLOWED, ["regime"]);
  const [exempt, setExempt] = useState<Ltcg | null>(), openRow = useOpenRow("tax-advance");
  const [tall, setTall] = usePersisted<number>("stratlab.tools.high.v2", 760);          // as tall as this account's picture was last time, so nothing under it moves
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
  useEffect(() => { if (v) setTall(v.empty || v.locked && !((v.plain?.tax ?? 0) > 0) ? 420 : 760); }, [v, setTall]);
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
        {v && acting === "me" && <FieldGroup label="Reminders" infoLabel="About advance tax reminders" info="By email and phone, 7 days and 1 day before each due date: to your confirmed email address and any phone you allowed notifications on (Settings → Notifications). Dates only: no amounts are sent.">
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
    : <>{waitPick(picks)}{loading("Working out the instalments", tall)}</>}</>;
  const s = v.schedule;
  const cols: Column<Instalment>[] = [
    { key: "by", header: "By", rowHeader: true, cell: (r) => <><b>{r.label}</b><span className="k-note"> {r.status === "passed" ? "passed" : r.status === "next" ? "next" : "ahead"}</span></> },
    { key: "share", header: "Share", numeric: true, tight: false, cell: (r) => `${Math.round(r.pct * 100)}%` },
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
  const other = v.income?.saved ? v.income.other : 0, due = !!s && s.due && !v.tds_ask && !v.empty, shown = shownColumns(cols, f.icols);
  const saveIncome = async (year: number, x: Omit<TaxInputs, "saved">) => {
    try { await api("/tax/inputs", { method: "PUT", body: { fy: year, ...x } }); setFy(year); if (f.regime) set({ regime: "" }); setTries((n) => n + 1); notify("Saved. The estimate is updated."); track("tax inputs saved", { regime: x.regime, age: x.age, resident: x.resident }); }
    catch (e) { fail(e); }
  };
  const next = s && s.next != null ? s.instalments[s.next] : undefined, plain = v.plain && v.plain.tax > 0 ? v.plain : null, ahead = plain?.rows.find((r) => r.date >= today);
  const rows: DateRow[] = s && !v.empty ? s.instalments : v.dates.map((d) => ({ ...d, required: plain?.rows[d.n]?.amount ?? 0, paid: 0, status: d.date < today ? "passed" : d.n === nextDue ? "next" : "later" }));
  const nextIn = next ? dayInWords(next.date) : "", four = due ? `Four instalments, ${v.label}` : `Due dates, ${v.label}`;
  const heading = due && next ? (next.to_pay > 0 ? `Pay ${inr(next.to_pay)} by ${nextIn}` : `Paid up to ${nextIn}`) : v.tds_ask && next ? `${inr(next.to_pay)} by ${nextIn}, before the TDS on your salary` : s && !v.empty && !s.due ? `No advance tax due for ${v.label}` : four;
  const open = (id: string) => { openRow(id); requestAnimationFrame(() => document.getElementById(`${id}-tab`)?.scrollIntoView({ block: "start", behavior: "smooth" })); };
  const now = v.fy === v.current_fy && exempt !== null && (exempt === undefined || exempt.fy === v.fy);
  return (
    <>
      {remindBtn}
      <Actions at={picks}>
        <Pick label="Tax year" testId="tools-fy" value={String(v.fy)} onChange={(x) => { setFy(Number(x)); tellFy(Number(x), { tab: "advance" }); }} options={[v.current_fy, v.current_fy - 1].map((x) => ({ value: String(x), label: `FY ${x}-${String(x + 1).slice(2)}${x === v.current_fy ? " (this year)" : ""}` }))} />
        {!v.empty && <Pick label="Regime" testId="tools-regime" value={regime} fallback={saved} options={[{ value: "new", label: "New" }, { value: "old", label: "Old" }]} onChange={(x) => set({ regime: x === saved ? "" : x })} />}
      </Actions>
      {/* DH-021: the shares of the year's tax are shown on every plan (below); what Pro adds is said as itself */}
      {v.locked && <PlanNote>Taking off your TDS and payments, the amount still due by each date and the interest under sections 234A, 234B and 234C are on the Pro plan.</PlanNote>}
      {/* DH-020: a year before still owes tax: said at the top, with a way to it */}
      {v.owed && v.owed.fy !== v.fy && (
        <Notice label="Tax still unpaid" action={{ label: `Show ${v.owed.label}`, onClick: () => { setFy(v.owed!.fy); tellFy(v.owed!.fy, { tab: "advance" }); } }}>
          <b>{v.owed.label}: {inr(v.owed.total)} still unpaid</b>, with the interest on it. Self-assessment tax is paid before the return is filed (section 140A); the return's due date is {dateOnly(v.owed.due)}.
        </Notice>
      )}
      {v.opened_on_owed && <p className="k-small k-muted" data-testid="advance-owed-year">Opened on {v.label}: its tax is still unpaid. Pick {`FY ${v.current_fy}-${String(v.current_fy + 1).slice(2)}`} under Tax year for this year's instalments.</p>}
      {look && <SlimRow icon="scale" tint="purple" testId="tools-look" name={`The ${regime} regime, for a look`} actions={<button type="button" className="btn quiet sm" onClick={() => set({ regime: "" })}>Back to the {saved} regime</button>}>Every figure below is worked out on it: your saved choice is the {saved} one, and nothing is changed.</SlimRow>}

      <Behind page="tax-advance" rows={[
        { id: "due-dates", name: heading, tab: four, open: "wide", what: "advance tax, in four parts: what is due by each date, and what was paid", csv: due ? { name: `advance tax instalments ${v.label}`, label: four, columns: shown, rows: s!.instalments } : { name: `advance tax dates ${v.label}`, label: four, columns: dateCols, rows: v.dates }, body: () => (
          <BehindPart label="Advance tax due dates" testId="tools-picture" tools={s && !v.empty || plain ? <><Pick label="Show" testId="tools-show" value={f.show} fallback="total" options={ADVANCE_SHOW} onChange={(show) => set({ show })} />{due && <ColumnPick all={cols} value={f.icols} onChange={(icols) => set({ icols })} />}</> : undefined}>
            <div className="tt-left">
              {plain && !s && <FigureLine label={`${v.label}'s tax`} figures={[{ label: "Tax for the year", value: inr(plain.tax), note: "on your tax report" }, ...(ahead ? [{ label: `Its share by ${ahead.label}`, value: inr(ahead.amount), note: `${Math.round(ahead.pct * 100)}% of it, before TDS and what you paid` }] : [])]} />}
              <DueBoxes rows={rows} shown={new Set(due ? shown.map((c) => c.key) : cols.map((c) => c.key))} show={f.show} known={!!s && !v.empty} due={due} label={v.label} />
              <p className="k-note">Advance tax is paid in four parts, and each date counts what was paid before it{plain ? "; the amounts are of the tax report's figure before TDS" : ""}. It is due when the year's tax less TDS is {inr(v.threshold)} or more (section 208; section 404 of the Income-tax Act, 2025 from FY 2026-27).</p>
            </div>
          </BehindPart>) },
        s && v.payable && { id: "payable-now", name: `Payable now, ${v.payable.label}`, open: "wide", what: "the year is over: its tax with the interest, as one figure", body: () => <BehindPart label="Payable now" info="The tax as the return rounds it, less the TDS and the advance and self-assessment tax you entered, plus interest under sections 234A (a late return), 234B and 234C, and the section 234F fee once the due date has passed. The whole is rounded to ₹10 as the return rounds it (section 288B)."><PayableCard p={v.payable!} /></BehindPart> },
        (v.income || v.inputs || v.empty) && { id: "what-due", name: "What is left for the year", open: "wide", what: "the tax, less what was cut and paid, plus the interest", body: () => (
          <BehindPart label="Advance tax amounts" info={<>The year's estimated tax less the TDS, TCS, advance tax and self-assessment tax already paid, with interest under sections 234A, 234B and 234C worked out from the dates you enter. An estimate, not tax advice; check with a CA.</>}>
            <LeftForYear key={v.fy} v={v} other={other} saved={saved} onSaved={(n) => { setV(n); if (f.regime) setTries((x) => x + 1); }} onIncome={saveIncome} onOpen={open}
              exemption={now && !v.empty && <ExemptionLine e={exempt?.exemption} label={v.label} onOpen={() => onTab("ltcg")} />} />
          </BehindPart>) },
        // tax106: the AIS or Form 26AS read; the TDS lines and the payments open in the sum above
        s && v.inputs && { id: "tax-paid-tools", name: "Fill from your AIS or Form 26AS", tab: "AIS or Form 26AS", icon: "upload", tint: "blue", what: "fills in your TDS and tax paid", body: () => <BehindPart label="AIS or Form 26AS"><StatementDoor key={v.fy} v={v} onSaved={setV} /></BehindPart> },
        !v.locked && { id: "filed-return", name: "From a filed return", tab: "A return you filed", icon: "doc", tint: "purple", what: "brings in past losses and taxes paid", body: () => (
          <BehindPart label="From a filed return"><FiledReturnLoader years={[v.current_fy - 1, v.current_fy - 2]} onChanged={() => setTries((n) => n + 1)} /></BehindPart>) },
        s && !v.empty && { id: "advance-working", name: "The working, step by step", tab: "The working", icon: "list", tint: "green", what: "each step in words", body: () => <BehindPart label="The working"><WorkingOut s={s} v={v} /></BehindPart> },
        { id: "advance-rules", name: "The rules, in plain words", tab: "The rules", icon: "book", tint: "gold", what: "dates, interest, who pays", body: () => (
          <BehindPart label="The rules">
            <div className="tt-left">
              <FactBoxes label="The rules" facts={[
                { icon: "calendar", tint: "blue", text: "15% of the year's tax less TDS by 15 June, 45% by 15 September, 75% by 15 December and all of it by 15 March." },
                { icon: "line", tint: "green", text: "Capital gains and dividends that arise after a due date go into the instalments still to come (by 31 March when none is left), without interest when paid by then." },
                { icon: "percent", tint: "orange", text: "Section 234C: 1% a month on each instalment's shortfall, for 3 months (1 month for March). None for June when 12% was paid by then, none for September when 36% was." },
                { icon: "percent", tint: "red", text: "Section 234B: when advance tax paid by 31 March is under 90% of the tax, 1% a month on the shortfall from 1 April until it is paid. A self-assessment payment (one dated after 31 March) stops it on the amount paid." },
                { icon: "book", tint: "purple", text: "From FY 2026-27 the Income-tax Act, 2025 numbers these sections 404 (who pays), 424 (234B) and 425 (234C)." },
              ]} />
              {/* the assumptions under their own heading, in the same size as the rules above them (DP2-013: two sizes of bullet) */}
              <h3 className="k-sub">Assumptions</h3>
              <FactBoxes label="Assumptions" facts={v.assumptions.map((text) => ({ icon: "question", tint: "grey", text }))} />
              <Dated label="Worked out" iso={v.as_of} />
            </div>
          </BehindPart>) },
      ]} />
      <EstimateOnly />
    </>
  );
}

// ---------- tax-free gains: the long-term exemption ----------
function LtcgTab() {
  useEvenPairs();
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
  if (!v) return error ? failedLoad("Your lots couldn't be read", error, () => setTries((n) => n + 1)) : loading("Checking your lots", 760);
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
  const lotCols = longCols as Column<SoonLot>[], soonCols: Column<SoonLot>[] = [
    lotCols[0], { key: "f", header: "Long-term from", numeric: true, csvOnly: true, cell: (r) => dateOnly(r.long_from) }, lotCols[1], lotCols[2], lotCols[3], lotCols[4],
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
  const none = <EmptyState title="No open lot matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another term, or another word.</EmptyState>;
  const soonShown = shownColumns(soonCols, f.cols), longShown = shownColumns(longCols, f.long), any = !v.locked && open.length > 0;
  return (
    <>
      {lock}
      <Behind page="tax-lots" rows={[
        { id: "lots-year", name: `Your tax-free long-term gains, ${v.label}`, tab: "The exemption", open: "wide", what: "how much of the year's exemption is used, and what is left of it", body: () => (
          <BehindPart label="Long-term exemption" testId="tools-picture" info={`Long-term gains on Indian shares and equity funds are tax-free up to ${inr(ex.limit)} in a financial year.`}><ExemptionCard v={v} /></BehindPart>) },
        !v.locked && { id: "lots-soon", name: "Turning long-term soon", open: any ? "main" : "wide", count: soon.length, what: "the lots still short-term, by the day each turns long-term", csv: { name: "lots turning long-term", label: "Turning long-term", columns: soonShown, rows: soon }, body: () => (
          <BehindPart label="Turning long-term" info="A sale before the date shown is short-term (20% from 23 July 2024); from that date it is long-term (12.5% above the exemption).">
            <div className="tt-left">
              {any && <FilterBar label="Which lots" onReset={clear} count={narrowed ? `${lots.length} of ${open.length} open lots` : undefined}
                chips={filterChips([{ label: "Stock", value: f.q, onRemove: off("q") }, { label: "Long-term within", value: f.within, fallback: "90", options: WITHIN, unit: "days", onRemove: off("within") }, { label: "Term today", value: f.term, options: LOT_TERMS, onRemove: off("term") }, { label: "Gain or loss", value: f.gain, options: LOT_GAINS, unit: "₹", onRemove: off("gain") }])}>
                {open.length > 1 && <FindBox label="Find a stock" value={f.q} onChange={(q) => set({ q })} />}
                <Pick label="Long-term within" testId="tools-within" value={f.within} fallback="90" options={WITHIN} onChange={(within) => set({ within })} custom={{ kind: "days", min: 1, max: 366 }} />
                <Pick label="Term today" testId="tools-term" value={f.term} fallback="" options={LOT_TERMS} onChange={(term) => set({ term })} />
                <Pick label="Gain or loss" testId="tools-gain" value={f.gain} fallback="" options={LOT_GAINS} onChange={(gain) => set({ gain })} custom={{ ...RUPEES, ...holdsOf(open.map((r) => r.gain)) }} />
                <ColumnPick all={soonCols} value={f.cols} onChange={(cols) => set({ cols })} />
              </FilterBar>}
              <p className="k-note">Sold before the date, the gain is taxed at 20%. From the date, 12.5% above the exemption.</p>
              {any && !lots.length ? none : <SoonRows v={v} rows={soon} shown={new Set(soonShown.map((c) => c.key))} name={name} within={f.within} />}
            </div>
          </BehindPart>) },
        any && { id: "lots-long", name: "Already long-term", open: "side", count: long.length, what: "what each lot's gain would be if it were sold today", csv: { name: "open long-term lots", label: "Open long-term lots at today's price", columns: longShown, rows: long }, body: () => (
          <BehindPart label="Open long-term lots at today's price" tools={v.long.length > 0 ? <ColumnPick all={longCols} value={f.long} onChange={(long) => set({ long })} /> : undefined} info="Each figure is arithmetic: if a lot were sold today at the latest price, its long-term gain would be the value less the cost for tax (with charges, and the 31 Jan 2018 price for older lots).">
            <div className="tt-left">
              <p className="k-note">The gain or loss on each lot if it were sold at the latest price.{long.length < v.long.length ? ` ${long.length} of ${v.long.length} lots, by the filters beside.` : ""}</p>
              {v.long.length === 0 ? <EmptyState title="No open long-term lots">No open lot has been held for more than 12 months{v.unpriced ? " with a price today" : ""}.</EmptyState>
                : !long.length ? <p className="k-small k-muted">No long-term lot matches the filters.</p> : <LongRows v={v} rows={long} shown={new Set(longShown.map((c) => c.key))} name={name} />}
            </div>
          </BehindPart>) },
        any && { id: "lots-all", name: "Each open lot, gain or loss if sold today", tab: "Every open lot", icon: "bars", tint: "blue", count: lots.length, what: "gain or loss if sold today", body: () => <BehindPart label="Every open lot">{lots.length ? <EveryLot v={v} lots={lots} name={name} /> : none}</BehindPart> },
        !v.locked && { id: "lots-below", name: "Open lots below cost", tab: "Below cost", icon: "download", tint: "red", count: below.length, what: "worth less than they cost, with the term today", csv: { name: "open lots below cost", columns: belowCols, rows: below }, body: () => (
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
      <EstimateOnly />
    </>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function TaxToolsPage() {
  return <MemberScope><TaxToolsPageInner /></MemberScope>;
}
