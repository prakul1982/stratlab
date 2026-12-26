import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns, useOpenRow } from "../../components/viz";
import { besideOf, FUND_FILTERS, FUND_GAINS, FUND_GAPS, FUND_PLANS, FUND_SHOW, FUND_SIZES, FUND_SORTS, FUND_VIEW, FUND_VS, FUND_WORTH, FUND_YEARS, fundsLede, kindName, passes, sorted, type Benches } from "../../lib/myFunds";
import { TYPED, useViewState } from "../../lib/viewState";
import { FundsPicture } from "./FundsPicture";
import "../../components/holdpic.css";
import { api, dataUrl } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, dateOnly, inr, pct, pctPlain, price, qty as qtyText, signCls, signTone, dateOnceIn } from "../../lib/format";
import { Info } from "../../components/ui";
import { Trash, Upload } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { LIMITS } from "../../lib/plans";
import { Card, CardHead, ConfirmDialog, DataTable, Delta, Disclosure, EmptyState, ErrorState, Field, FigureTable, FoldTable, FormActions, FormGrid, PlanNote, Seg, Select, ShareTable, Signed, UploadButton, type Column, UploadProblem, usePhone, useUploadProblem, Notes } from "../../components/kit";
import { lockLines } from "../../lib/lockLines";
import { CostCell, CostDetail, CostHow, CostNotes, costFigures, costLock, costStatsShown, costsShown, useFundCosts } from "./FundCosts";
import { BehaviourDetail, BehaviourHow, BehaviourNotes, behaviourFigures, behaviourLock, GapCell, behaviourShown, behaviourOf, behaviourStatsShown, hasGap, useFundBehaviour } from "./FundBehaviour";
import { movedYearNote, openFy } from "../../lib/fy";
import { importLine, mfLockLine } from "../../lib/mfImport";
import { useAskedFy } from "../../lib/useFy";
import { PlanInline } from "../../components/PlanInterest";
import { InboxNote } from "../../components/InboxNote";
import { MemberScope } from "../../components/MemberScope";

/* /money/mutual-funds: the Consolidated Account Statement read into every scheme's value at the latest NAV, what went in,
 * the gain and XIRR, the mix by category, and capital gains for each financial year. Built from the kit (components/kit).
 * Each scheme is said once (MF-1, RC2B-047): one list with its main figures in a row, its units, costs, return, SIPs and sales folded under it. */

type Kind = "equity" | "debt" | "hybrid" | "other";
type Scheme = {
  key: string; name: string; amc: string; folio: string; isin: string; amfi: string; category: string; broad: string; sub: string;
  kind: Kind; kind_auto: Kind; kind_basis?: "category" | "hint" | "name"; kind_set: boolean; units: number; nav: number | null; nav_date: string | null; nav_source: "daily" | "statement" | null;
  invested: number | null; value: number | null; gain: number | null; gain_pct: number | null; xirr: number | null; realised: number | null;
  cost_unknown: boolean; short_units: number | null; short_sale?: number | null; elss_early_units?: number | null; held_days?: number | null; elss: { locked_units: number; next_free: string; all_free: string } | null; txns: number;
  fmv_2018: number | null; fmv_yours: boolean;
};
type Bucket = { key: string; label: string; rate: number; gains: number; after_setoff: number; exempt: number; taxable: number; tax: number; slab?: boolean };
type Sale = { key: string; bought: string; sold: string; qty: number; cost: number; sale: number; gain: number; term: "ST" | "LT"; gf: "applied" | "missing" | null; rate: number | null; kind?: Kind };
type Side = { gains: number; losses: number; net: number; sales: number };
type Year = {
  fy: number; label: string; stcg: Side; ltcg: Side; exemption: { limit: number; used: number; left: number }; buckets: Bucket[]; steps: string[];
  tax: number; tax_with_cess: number; carry_forward: { st: number; lt: number }; count: number; rows: Sale[]; dividends: number; stt: number;
  exempt_old: number | null;
};
type Gains = { years: Year[]; current_fy: number; notes: string[]; gf_missing: string[]; unknown_units: Record<string, number>; flags: string[] };
type View = {
  schemes: Scheme[]; allocation: { broad: string; value: number; pct: number | null; schemes: number; subs: { sub: string; value: number; pct: number | null }[] }[];
  total: { value: number; invested: number; invested_priced?: number; gain: number; xirr: number | null; held: number; schemes: number; unknown_cost: number; no_nav?: number; nav_dates: [string, string] | null };
  gains: Gains | null; gains_allowed: boolean; gains_plan: string; limit: number | null; files: { name: string; kind: string; txns: number; at: string }[];
  updated_at: string | null; txns: number; charge_lines?: number; kinds: Record<Kind, string>; nav_date: string | null; assumptions: string[]; disclaimer: string; as_of: string;
};
type Problem = { line?: number; text: string; reason: string };
/** Each line of an imported file that was left out: its line number, what it said and why (TABLE-SWEEP: all of them, as a table). */
const problemCols: Column<Problem & { i: number }>[] = [
  { key: "l", header: "Line", rowHeader: true, numeric: true, cell: (p) => p.line ?? "–" },
  { key: "t", header: "What it said", wrap: true, cell: (p) => p.text || "–" },
  { key: "r", header: "Why it was left out", wrap: true, cell: (p) => p.reason },
];
type ImportReply = { kind: "cas" | "csv"; added: number; duplicates: number; over_limit: string[]; schemes: number; kept?: number; charges?: number; problems: Problem[]; limit: number | null; upgrade: string | null; view: View };

const vals = (o: { value: string }[], typed?: boolean) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
const FUND_ALLOWED = { show: vals(FUND_SHOW), plan: vals(FUND_PLANS), gain: vals(FUND_GAINS, true), worth: vals(FUND_WORTH, true), gap: vals(FUND_GAPS, true), years: vals(FUND_YEARS), sort: vals(FUND_SORTS), size: vals(FUND_SIZES), vs: vals(FUND_VS) };
const EXTRA = ["gap"];      // a column there to be added, off until picked
const MAX_MB = 5;
const rate = (r: number | null, slab?: boolean) => (r == null || slab ? "Slab" : `${+(r * 100).toFixed(2)}%`);
const xirrText = (x: number | null) => (x == null ? "–" : pct(x * 100));
// short enough for the table's narrow box (DG-026: "Equity-oriente"); the full meanings are listed under the table
const KIND_SHORT: Record<Kind, string> = { equity: "Equity", debt: "Debt", hybrid: "35–65% equity", other: "Under 35% equity" };
const tone = (v: number | null | undefined) => { const t = signTone(v); return t ? `k-${t}` : undefined; };

function MutualFundsPageInner() {
  const { fail, notify } = useApp();
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"add" | "replace">("add");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportReply | null>(null);
  const [fy, setFy] = useState<number | null>(null);
  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const asked = useAskedFy();             // a link's year ("?fy=2025") is the year it opens on
  const [asking, setAsking] = useState(false);
  const resetFile = useRef<() => void>(() => undefined);
  const phone = usePhone();
  const [uploading, setUploading] = useState(false);      // the title row's box with the upload in it
  const [bench, setBench] = useState<Benches | null>(null), [noBench, setNoBench] = useState(false);
  const { view: f, set, reset } = useViewState("my-funds", FUND_VIEW, FUND_ALLOWED, ["q"]);

  const show = useCallback((v: View) => {
    setView(v);
    // the Money pages' one rule (lib/fy openFy): the year being filed, or the latest year with sales when that has none
    setFy((cur) => {
      const ys = v.gains?.years ?? [];
      if (cur != null && ys.some((y) => y.fy === cur)) return cur;
      if (!ys.length) return null;
      const o = openFy(ys.map((y) => y.fy), v.gains!.current_fy, (fy) => ys.some((y) => y.fy === fy && y.count > 0), undefined, asked);
      setMovedFrom(o.from);
      return o.fy;
    });
  }, [asked]);
  const load = useCallback(() => {
    setError(null);
    api<View>("/money/mutual-funds").then(show).catch((e) => { setError(e instanceof Error ? e.message : "Your funds couldn't be read."); fail(e); });
  }, [show, fail]);
  useEffect(() => { load(); }, [load]);

  const { problem, clear: clearProblem, refused } = useUploadProblem();     // a wrong password or a file that isn't a statement stays beside the upload (RC6-010)
  const isPdf = !!picked && (/\.pdf$/i.test(picked.name) || picked.type === "application/pdf");
  // LIVE1B-049: a password that did not open the PDF is said under the password box, which is marked wrong; any other refusal stays under the form
  const passwordProblem = isPdf && problem && /password/i.test(problem) ? problem : null;
  const send = async () => {
    if (!picked) { notify("Pick your CAS PDF or a CSV first."); return; }
    if (picked.size > MAX_MB * 1024 * 1024) { notify(`That file is larger than ${MAX_MB} MB. A CAS is usually much smaller.`); return; }
    setBusy(true); clearProblem();
    try {
      const data = await dataUrl(picked);
      const r = await api<ImportReply>("/money/mutual-funds/import", { method: "POST", body: { filename: picked.name, data, password: isPdf ? password : "", mode } });
      track("mutual funds imported", { kind: r.kind, added: r.added });
      setResult(r);
      show(r.view);
      setPicked(null);
      setUploading(false);
      setMode("add");           // "Start again with this file" was remembered for the next file (LIVE1B-018)
      resetFile.current();
    } catch (e) { if (!refused(e)) fail(e); } finally {
      setPassword("");          // used once to open the file, then forgotten
      setBusy(false);
    }
  };

  const setKind = async (key: string, kind: Kind | null) => {
    try { show(await api<View>("/money/mutual-funds/kind", { method: "PUT", body: { key, kind } })); notify("Saved. The gains are worked out again."); }
    catch (e) { fail(e); }
  };
  const setFmv = async (key: string, nav: number | null) => {
    try { show(await api<View>("/money/mutual-funds/fmv", { method: "PUT", body: { key, nav } })); notify(nav ? "Saved. Units held on 31 Jan 2018 now use it." : "Cleared."); }
    catch (e) { fail(e); }
  };
  const remove = async () => {
    setBusy(true);
    try {
      await api("/money/mutual-funds", { method: "DELETE" });
      setResult(null);
      show(await api<View>("/money/mutual-funds"));
      notify("Your mutual fund data is deleted.");
    } catch (e) { fail(e); } finally { setBusy(false); setAsking(false); }
  };

  const schemes = view?.schemes ?? [];
  const held = schemes.filter((s) => s.units > 0);
  const y = useMemo(() => view?.gains?.years.find((x) => x.fy === fy) ?? null, [view, fy]);
  const t = view?.total;
  const base = t ? t.invested_priced ?? t.invested : 0;     // the cost the gain is measured on: the priced schemes (MONEY-5)
  const navWhen = t?.nav_dates ? (t.nav_dates[0] === t.nav_dates[1] ? dateOnly(t.nav_dates[0]) : `${dateOnly(t.nav_dates[0])} to ${dateOnly(t.nav_dates[1])}`) : null;
  // the costs and the habits are read once for the whole page; each scheme's row and the totals both take from them (MF-1)
  const version = view ? `${view.updated_at}|${view.txns}` : "";
  const costs = useFundCosts(version, !!view && held.length > 0);
  const habits = useFundBehaviour(version, !!view);
  // each scheme beside its own index: the published record of its plan (lib/myFunds), read again when the schemes change
  useEffect(() => {
    if (!schemes.length) return;
    let live = true;
    setNoBench(false);
    api<Benches>("/money/mutual-funds/benchmarks").then((b) => { if (live) setBench(b); }).catch(() => { if (live) setNoBench(true); });
    return () => { live = false; };
  }, [version, schemes.length]);
  // each scheme's sales across the years, for its own fold (the year card keeps only the year's totals)
  const salesOf = useMemo(() => {
    const m = new Map<string, SaleIn[]>();
    for (const yr of view?.gains?.years ?? []) for (const r of yr.rows) (m.get(r.key) ?? m.set(r.key, []).get(r.key)!).push({ ...r, fy: yr.label });
    return m;
  }, [view]);
  const missing = useMemo(() => new Set(view?.gains?.gf_missing ?? []), [view]);
  const gfFor = view?.gains ? gfYears(view.gains.years) : "";

  const period = FUND_YEARS.find((y) => y.value === f.years)!.label, beside = (s: Scheme) => besideOf(bench?.schemes[s.key], f.years, f.vs);
  // one row for a scheme: what it is worth and returns, its cost and how it did against the fund; the rest is folded under it
  const allSchemeCols: Column<Scheme>[] = [
    { key: "scheme", header: "Scheme", rowHeader: true, cell: (s) => {
      // R15 #7 (owner, 7 Nov: "this whole thing has a weird ui"): the name on one line (the whole of it on hover), and its category and
      // anything to look at as one small muted line under it; the scheme opens on its own when there is something to do
      const note = [s.category || "No category in the statement", ...flagsOf(s, missing.has(s.key))].join(" · ");
      return (
        <>
          <b className="mf-name" title={s.name}>{s.name}</b>
          <span className="k-sub-line mf-name-note" title={note}>{note}</span>
        </>);
    } },
    { key: "put", header: "Put in", numeric: true, tight: false, info: "What the units you still hold cost, matched first in, first out, including stamp duty.", cell: (s) => (s.units > 0 ? inr(s.invested) : "–") },
    { key: "val", header: "Value", numeric: true, cell: (s) => inr(s.value) },
    { key: "gain", header: "Gain", numeric: true, cell: (s) => (s.gain == null ? "–" : <><span className={tone(s.gain)}>{inr(s.gain)}</span><span className="k-sub-line"><Signed value={s.gain}>{pct(s.gain_pct)}</Signed></span></>) },
    // DG-026: a yearly rate of a few months' holding (137 days to −25.8%) isn't shown as one
    { key: "xirr", header: "XIRR", numeric: true, info: "The yearly rate of return that counts every purchase, redemption and dividend paid out in the scheme, with today's value as the last amount. It isn't shown for less than a year of holding, or when the cost of some units isn't known.",
      cell: (s) => (s.held_days != null && s.held_days < 365 && s.units > 0
        ? <>–<span className="k-sub-line">under a year</span></> : <><span className={tone(s.xirr)}>{xirrText(s.xirr)}</span>{behaviourOf(habits, s.key)?.fund != null && <span className="k-sub-line">the fund {xirrText(behaviourOf(habits, s.key)!.fund)}</span>}</>) },
    { key: "index", header: f.vs === "kind" ? "Against its kind" : "Against its index", numeric: true, wrap: true, info: `The published yearly return of the scheme's own plan over ${period}, less ${f.vs === "kind" ? "the average fund of its kind" : "that of the index its fund house reports against"}. Both are the fund's record, whatever day you bought.`,
      cell: (s) => { const g = beside(s); return !bench && !noBench ? "…" : g ? <><span className={signCls(g.gap, pct(g.gap, 1)) || undefined}>{pct(g.gap, 1)}</span><span className="k-sub-line">{pctPlain(g.back, 1).replace("-", "−")}, {f.vs === "kind" ? "kind" : "index"} {pctPlain(g.mark, 1).replace("-", "−")}</span></> : <span className="k-none">–</span>; }, csv: (s) => beside(s)?.gap ?? "" },
    { key: "c-kind", header: "Kind", csvOnly: true, cell: (s) => kindName(s), csv: (s) => kindName(s) },
    { key: "c-index", header: "Its index", csvOnly: true, cell: (s) => bench?.schemes[s.key]?.index, csv: (s) => bench?.schemes[s.key]?.index ?? "" },
    { key: "c-back", header: `Scheme's return, ${period} (%)`, csvOnly: true, cell: (s) => beside(s)?.back, csv: (s) => beside(s)?.back ?? "" },
    { key: "c-mark", header: `${f.vs === "kind" ? "Average of its kind" : "Its index's return"}, ${period} (%)`, csvOnly: true, cell: (s) => beside(s)?.mark, csv: (s) => beside(s)?.mark ?? "" },
    { key: "ter", header: "TER", numeric: true, narrow: false, info: "The fund's total expense ratio as published, and what it comes to in rupees a year on your current value.", cell: (s) => <CostCell q={costs} id={s.key} /> },
    { key: "gap", header: "Against the fund", numeric: true, wrap: true, narrow: false, info: "Your XIRR less the fund's own NAV return over the same dates: what timing did, not what to do next.", cell: (s) => <GapCell q={habits} id={s.key} /> },
  ];
  // a column of dashes says nothing: "Against the fund" is offered once any scheme has a gap to show
  const offered = allSchemeCols.filter((c) => c.key !== "gap" || schemes.some((s) => hasGap(habits, s.key))), schemeCols = shownColumns(offered, f.cols, EXTRA);
  const bucketCols: Column<Bucket>[] = [
    { key: "kind", header: "Kind", rowHeader: true, cell: (b) => b.label },
    { key: "rate", header: "Rate", numeric: true, cell: (b) => rate(b.rate, b.slab) },
    { key: "gains", header: "Gains", numeric: true, cell: (b) => inr(b.gains) },
    { key: "after", header: "After set-off", numeric: true, cell: (b) => inr(b.after_setoff) },
    { key: "ex", header: "Exempt", numeric: true, cell: (b) => inr(b.exempt) },
    { key: "taxable", header: "Taxable", numeric: true, cell: (b) => inr(b.taxable) },
    { key: "tax", header: "Tax", numeric: true, cell: (b) => (b.slab ? <span className="k-small k-muted">At your slab rate</span> : inr(b.tax)) },
  ];
  // each block is a region named after its scheme: several folds can be open at once, and two regions with one name can't be told apart (A11Y-006)
  const detail = (s: Scheme) => (
    <>
      <SchemeHolding s={s} setKind={setKind} />
      <CostDetail q={costs} id={s.key} name={s.name} />
      <BehaviourDetail q={habits} id={s.key} name={s.name} />
      <SchemeSales sales={salesOf.get(s.key) ?? []} name={s.name} />
      {missing.has(s.key) && (
        <section aria-label={`31 Jan 2018 NAV, ${s.name}`}>
          {/* DG-020: the year the sales are in is named, so the ask isn't under another year's tab */}
          <p className="k-small">Units held on 31 Jan 2018 cost at least that day's NAV{gfFor ? `, for sales in ${gfFor}` : ""}. It couldn't be found for this scheme; enter it to use it:</p>
          <FmvRow onSave={(v) => setFmv(s.key, v)} />
        </section>
      )}
      {s.fmv_yours && <p className="k-note">Your 31 Jan 2018 NAV of {price(s.fmv_2018, "INR")} is used. <button type="button" className="btn quiet sm" onClick={() => setFmv(s.key, null)}>Clear it</button></p>}
    </>
  );
  const open = (s: Scheme) => flagsOf(s, missing.has(s.key)).length > 0;      // a scheme that needs something looked at opens on its own

  const past = schemes.length - held.length;
  // nobody opens on an empty list: with nothing held now, what was held is shown
  const filters = useMemo(() => ({ ...f, show: f.show === "held" && view && !held.length ? "past" : f.show }), [f, view, held.length]);
  const left = useMemo(() => sorted(schemes.filter((s) => passes(s, filters, bench?.schemes[s.key])), filters, (k) => bench?.schemes[k]), [schemes, filters, bench]);
  const off = (k: (typeof FUND_FILTERS)[number]) => () => set({ [k]: FUND_VIEW[k] }), clear = () => reset([...FUND_FILTERS]);
  const narrowed = FUND_FILTERS.some((k) => f[k] !== FUND_VIEW[k]), whole = !narrowed && t && held.length > 0;
  const each = (of: (s: Scheme) => string) => [{ value: "", label: "All" }, ...[...new Set(schemes.map(of))].filter(Boolean).sort().map((x) => ({ value: x, label: x }))];
  const taxedAs = [{ value: "", label: "All" }, ...(Object.keys(KIND_SHORT) as Kind[]).filter((k) => schemes.some((s) => s.kind === k)).map((k) => ({ value: k, label: KIND_SHORT[k] }))];
  const openRow = useOpenRow("my-funds"), ready = !!view, some = schemes.length > 0;
  // a link that asks for a year ("?fy=2025") asks for its gains
  useEffect(() => { if (asked != null && some) openRow("mf-gains"); }, [asked, some]); // eslint-disable-line react-hooks/exhaustive-deps
  const uploadInfo = <>Ask CAMS or KFintech for the <b>detailed</b> Consolidated Account Statement (with transactions), from the date of your first investment, and upload the PDF as it was emailed to you, with its password. The PDF is opened in memory to read your transactions; neither the file nor the password is kept. Or upload a CSV with the columns Date, Scheme, ISIN or AMFI code, Units, Amount and Type (purchase, SIP, redemption, switch in or out, dividend, stamp duty or STT).</>;
  const uploadForm = (
    <>
      {/* R15 #6 (owner, 7 Nov: the same compact style as Holdings): one row, the pick and the read with the files read so far beside them;
          the file's name, its password (a PDF) and Add or Start again come once a file is picked */}
      <form className="mf-upload" aria-label="Upload your statement" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <div className="k-source-row">
          <UploadButton quiet label={picked ? "Pick another file" : "Pick CAS PDF or CSV"} busy={busy} accept=".pdf,.csv,application/pdf,text/csv" ariaLabel="CAS PDF or CSV file"
            onFiles={(files, reset) => { resetFile.current = reset; setPicked(files?.[0] ?? null); if (files?.[0]) setMode("add"); }} />
          {/* a greyed-out button says what it is waiting for (R1-057), in its title now that it sits in the row */}
          <button type="submit" className="btn" disabled={busy || !picked} title={picked ? undefined : "Pick your statement first. A PDF asks for its password once picked."}>{busy ? "Reading…" : "Read my funds"}</button>
          {view && view.files.length > 0 && (
            <span className="k-note" data-testid="mf-files">{(view.txns - (view.charge_lines ?? 0)).toLocaleString("en-IN")} transactions{view.charge_lines ? ` and ${view.charge_lines.toLocaleString("en-IN")} stamp duty or tax lines` : ""} from {view.files.length} file{view.files.length === 1 ? "" : "s"}{view.updated_at ? ` · ${ago(view.updated_at)}` : ""}</span>
          )}
        </div>
        {picked && (
          <div className="k-source-row mf-picked" data-testid="mf-picked">
            <span className="k-small k-any"><b>{picked.name}</b></span>
            {isPdf && <Field label="PDF password" type="password" value={password} autoComplete="off" spellCheck={false} placeholder="As set when you asked for it, often your PAN" error={passwordProblem}
              onChange={(e) => { setPassword(e.target.value); if (passwordProblem) clearProblem(); }} aria-label="PDF password" />}
            {schemes.length > 0 && <Seg label="What the file does" options={[{ value: "add", label: "Add to my funds" }, { value: "replace", label: "Start again with this file" }]} value={mode} onChange={(m) => setMode(m as typeof mode)} />}
          </div>
        )}
      </form>
      <UploadProblem problem={passwordProblem ? null : problem} />
      {/* the statement can come by itself: the inbox of Settings → Connected accounts, offered where the upload is (owner, 5 Nov) */}
      <InboxNote />
    </>
  );
  // (the file box itself is hidden behind its button and can't take the focus: it is opened, as a press on its button would)
  const pickFile = () => { const el = document.querySelector<HTMLInputElement>('main input[aria-label="CAS PDF or CSV file"]'); el?.closest("label")?.scrollIntoView({ block: "center" }); el?.click(); };
  const totalsRows = t ? [t] : [];
  const totalCols: Column<NonNullable<typeof t>>[] = [["Current value (₹)", "value"], ["Invested (₹)", "invested"], ["Unrealised gain (₹)", "gain"], ["Schemes held", "held"]].map(([header, k]) => ({ key: k, header, cell: (x) => x[k as "value"], csv: (x) => x[k as "value"] }));

  return (
    <div className="k-page">
      <CalmHead eyebrow="Money · Portfolio" title="Your mutual funds" label="Mutual funds"
        lede={fundsLede(held.length, past)}
        asOf={dateOnceIn(view ?? error, t?.held ? (t.nav_dates?.[1] ?? view?.nav_date) : null)} asOfLabel="NAVs up to"
        info="Your value, what you put in, the gain, XIRR, each scheme beside its index, your mix by category, and capital gains for each financial year. Only you can see your funds, and you can delete them at any time." infoLabel="What this page shows">
        <Link className="viz-pick pop-btn" to="/settings#inbox">Statement inbox</Link>
        {ready && !some ? <button type="button" className="viz-pick pop-btn" data-filled="" onClick={pickFile}><Upload size={16} />Upload a statement</button>
          : <PopButton label="Upload your statement" text="Upload a statement" icon={<Upload size={16} />} wide filled disabled={!ready} at={[uploading, setUploading]} testId="mf-upload">
              <div className="hold-box" data-arrange="off"><CardHead title="Upload your statement" info={uploadInfo} />{uploadForm}</div></PopButton>}
      </CalmHead>

      {some && (
        <FilterBar label="Which schemes" count={narrowed ? `${left.length} of ${schemes.length} schemes` : undefined} onReset={clear} moreSet={[f.house, f.worth, f.gap, f.taxed].filter(Boolean).length}
          chips={filterChips([{ label: "Show", value: f.show, fallback: FUND_VIEW.show, options: FUND_SHOW, onRemove: off("show") }, { label: "Folio", value: f.folio, onRemove: off("folio") }, { label: "Kind", value: f.kind, onRemove: off("kind") }, { label: "Plan", value: f.plan, options: FUND_PLANS, onRemove: off("plan") },
            { label: "Gain or loss", value: f.gain, options: FUND_GAINS, unit: "%", onRemove: off("gain") }, { label: "Scheme", value: f.q, onRemove: off("q") }, { label: "Fund house", value: f.house, onRemove: off("house") }, { label: "Worth", value: f.worth, options: FUND_WORTH, unit: "₹", onRemove: off("worth") },
            { label: "Against its index", value: f.gap, options: FUND_GAPS, unit: "%", onRemove: off("gap") }, { label: "Taxed as", value: f.taxed, options: taxedAs, onRemove: off("taxed") }])}
          more={[{ name: "The scheme", children: <><Pick label="Fund house" value={f.house} fallback="" options={each((s) => s.amc)} onChange={(house) => set({ house })} /><Pick label="Taxed as" value={f.taxed} fallback="" options={taxedAs} onChange={(taxed) => set({ taxed })} /></> },
            { name: "Its figures", children: <><Pick label="Worth" value={f.worth} fallback="" options={FUND_WORTH} onChange={(worth) => set({ worth })} custom={{ kind: "range", unit: "₹", ...holdsOf(held.map((s) => s.value)) }} />
              <Pick label={f.vs === "kind" ? "Against its kind" : "Against its index"} value={f.gap} fallback="" options={FUND_GAPS} onChange={(gap) => set({ gap })} custom={{ kind: "range", unit: "%", ...holdsOf(schemes.map((s) => beside(s)?.gap)) }} /></> }]}>
          <FindBox label="Find a scheme" value={f.q} onChange={(q) => set({ q })} />
          <Pick label="Show" value={filters.show} fallback="held" options={FUND_SHOW} onChange={(show) => set({ show })} />
          <Pick label="Folio" value={f.folio} fallback="" options={each((s) => s.folio)} onChange={(folio) => set({ folio })} />
          <Pick label="Kind" value={f.kind} fallback="" options={each(kindName)} onChange={(kind) => set({ kind })} />
          <Pick label="Plan" value={f.plan} fallback="" options={FUND_PLANS} onChange={(plan) => set({ plan })} />
          <Pick label="Gain or loss" testId="mf-gain" value={f.gain} fallback="" options={FUND_GAINS} onChange={(gain) => set({ gain })} custom={{ kind: "range", unit: "%", ...holdsOf(held.map((s) => s.gain_pct)) }} />
        </FilterBar>)}

      {result && (
        <Card label="What was read" testId="mf-read">
          <div className="k-stack" role="status">
            <p className="k-small">
              <b>{result.kind === "cas" ? "Read your statement" : "Read as a CSV file"}:</b> {importLine(result)}
            </p>
            {result.over_limit.length > 0 && (
              <p className="k-small">Your plan keeps {result.limit} schemes, so {result.over_limit.length} {result.over_limit.length === 1 ? "was" : "were"} left out: {result.over_limit.join(", ")}. {result.upgrade} <PlanInline /></p>
            )}
            {result.problems.length > 0 && (
              // TABLE-SWEEP: every line left out, as a table (it was the first 20 as a list)
              <DataTable label="Lines left out" columns={problemCols} rows={result.problems.map((p, i) => ({ ...p, i }))} rowKey={(p) => String(p.i)} />
            )}
          </div>
        </Card>)}

      {!view && (error
        ? <ErrorState title="Your funds couldn't be read" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>
        : <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 1100 : 760} label="Opening your mutual funds" /></div></Card>)}
      {view && !some && (<>
        <EmptyState title="No funds yet">Upload your Consolidated Account Statement (CAS). Each scheme's value and gain, its return beside its index, and your capital gains for each tax year are then drawn here.</EmptyState>
        <p className="k-note">{view.disclaimer}</p>
        {/* last, since what the inbox says comes a moment later and would push down what is under it */}
        <Card id="mf-first"><CardHead title="Upload your statement" info={uploadInfo} />{uploadForm}</Card>
      </>)}

      {view && held.length === 0 && some && (
        // LIVE1B-015: nothing held: the answer is said first, in place of four zero tiles and a table with only its headers
        <EmptyState title="Every scheme in your files has been fully redeemed">You hold no units now. Your past redemptions and their gains are below.</EmptyState>
      )}
      {view && t && some && (
        <>
          {held.length > 0 && <FundsPicture rows={left} whole={whole ? { value: t.value, invested: t.invested, gain: t.gain, base, held: t.held } : null} xirr={xirrText(t.xirr)} navWhen={navWhen} bench={bench} failed={noBench} view={filters} set={set} clear={clear} notes={<>
            {t.unknown_cost > 0 && <p className="k-note">{t.unknown_cost} scheme{t.unknown_cost === 1 ? " has" : "s have"} units with no known cost, so {t.unknown_cost === 1 ? "it isn't" : "they aren't"} in what you put in or the gain.</p>}
            {(t.no_nav ?? 0) > 0 && <p className="k-note">{t.no_nav} scheme{t.no_nav === 1 ? " waits" : "s wait"} for a NAV: counted at cost, and left out of the gain.</p>}</>} />}

          <Behind page="my-funds" rows={[
            { id: "mf-list", testId: "mf-schemes", open: "wide", name: "Your schemes", count: left.length, what: "each scheme's figures, with its units, costs and sales folded under it", csv: { name: "mutual fund schemes", label: "Schemes", columns: schemeCols, rows: left }, body: () => (
              <BehindPart label="Your schemes" tools={<ColumnPick all={offered} value={f.cols} extra={EXTRA} onChange={(cols) => set({ cols })} />}
                info={'Press a scheme for its units, NAV, folio, cost, taxes, SIP record and sales. Gain is the current value less the cost of the units held. "Taxed as" is read from the category; change it, under the scheme, where your fund\'s documents say otherwise.'}>
                {/* each scheme is one row, said once; fully redeemed schemes apart ("Show"), so the list is what you hold (DG-026) */}
                {left.length > 0 ? <FoldTable label={filters.show === "past" ? "Schemes you no longer hold" : "Schemes"} columns={schemeCols} rows={left} rowKey={(s) => s.key} detail={detail} openWhen={open} />
                  : <EmptyState title="No scheme matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another kind of fund, or another word.</EmptyState>}
                {held.length > 0 && past > 0 && filters.show === "held" && <p className="k-note" data-testid="mf-past">You no longer hold {past} other scheme{past === 1 ? "" : "s"} in your files. <button type="button" className="btn quiet sm" onClick={() => set({ show: "past" })}>Show {past === 1 ? "it" : "them"}</button></p>}
                {/* what the plan includes, said where the list is (LIVE14B-011: the count only) */}
                {view.limit != null && <p className="k-note">{schemes.length} of {view.limit} free schemes used.</p>}
              </BehindPart>) },
            { id: "mf-gains", name: "Capital gains by financial year", tab: "Capital gains", count: view.gains?.years.length || undefined, what: "each tax year's gains, how they are taxed, and dividends paid out", csv: { name: "mutual fund gains by rate", label: "Gains by rate", columns: bucketCols, rows: y?.buckets ?? [] }, body: () => (
              <BehindPart label="Capital gains by financial year" tools={(view.gains?.years.length ?? 0) > 0 ? (
                <Select small label="Financial year" value={fy ?? ""} onChange={(x) => { setFy(Number(x)); setMovedFrom(null); }}
                  options={view.gains!.years.map((x) => ({ value: x.fy, label: `${x.label}${x.fy === view.gains!.current_fy ? " (this year)" : ""}` }))} />) : undefined}>
                {/* the limit it lifts is named, as on Plans (DP2-012: the lock didn't say Free keeps 5 funds; LIVE11B-008: only once the schemes held reach it) */}
                {!view.gains_allowed && <PlanNote>{mfLockLine(held.length, LIMITS.free.mf_schemes, view.gains_plan)}</PlanNote>}
                {view.gains && <>
                  {movedFrom != null && y && movedFrom !== y.fy && <p className="k-small k-muted" data-testid="mf-moved-year">{movedYearNote(movedFrom, y.fy, view.gains.current_fy, "redemptions")}</p>}
                  {view.gains.years.length === 0 && <EmptyState title="No gains realised yet">No redemptions or switches out yet, so no gains have been realised.</EmptyState>}
                  {y && (
                    <>
                      <FigureTable label={`Capital gains, ${y.label}`} header={y.label} valueHeader="Amount" noteHeader="How it is taxed" rows={[
                        { key: "st", label: "Short-term (net)", value: inr(y.stcg.net), tone: signTone(y.stcg.net) },
                        { key: "lt", label: "Long-term (net)", value: inr(y.ltcg.net), tone: signTone(y.ltcg.net) },
                        { key: "tax", label: "Tax at special rates", value: inr(y.tax), note: "Before cess; slab-rate gains are taxed with your income" },
                        { key: "div", label: "Dividends paid out", value: inr(y.dividends), note: "Income at your slab rate" },
                      ]} />
                      {y.buckets.length > 0 && <DataTable label="Gains by rate" columns={bucketCols} rows={y.buckets} rowKey={(b) => b.key} />}
                      {y.steps.length > 0 && <Notes label={`How the gains of ${y.label} are worked out`} items={y.steps} />}
                      <p className="k-note">The long-term exemption here counts your funds alone. The <Link className="link" to="/tax-report">tax report</Link> adds these gains to your shares', shares the exemption and set-off between them, and includes them in the year's total tax estimate.</p>
                      {/* the split by scheme is under each scheme in the list, with all its years (it was a table of every scheme again) */}
                      {y.count > 0 && <p className="k-note" data-testid="mf-sales-pointer">{y.count} redemption{y.count === 1 ? "" : "s"} matched to purchases in {y.label}. Each is listed under its scheme in Your schemes.</p>}
                    </>
                  )}
                  {view.gains.gf_missing.length > 0 && (
                    <p className="k-small k-down">{view.gains.gf_missing.length} scheme{view.gains.gf_missing.length === 1 ? " needs" : "s need"} the NAV of 31 Jan 2018{gfFor ? ` for sales in ${gfFor}` : ""}; enter it under {view.gains.gf_missing.length === 1 ? "the scheme" : "each scheme"} in Your schemes.</p>
                  )}
                  <Disclosure summary="How gains are worked out">
                    <Notes label="About these gains" items={view.gains.notes} />
                  </Disclosure>
                </>}
              </BehindPart>) },
            held.length > 0 && { id: "mf-totals", name: "Where your funds stand", tab: "Totals and mix", count: view.allocation.length, what: "the totals, what is left out of them, and your mix by category", csv: { name: "mutual fund totals", columns: totalCols, rows: totalsRows }, body: () => (
              <BehindPart label="Where your funds stand" info={navWhen ? `Valued at the NAV of ${navWhen}.` : "No NAV is available yet."}>
                {/* TABLE-SWEEP: the totals as one table (the figure, its amount, what it counts), not four tiles with lines under them */}
                <FigureTable label="Where your funds stand" header="Total" valueHeader="Amount" rows={[
                  { key: "value", label: "Current value", value: inr(t.value), note: `${t.held} scheme${t.held === 1 ? "" : "s"} held` },
                  { key: "invested", label: <>Invested <Info label="What invested means">The cost of the units you still hold, matched first in, first out, including stamp duty. Units sold or switched out are not in it.</Info></>,
                    value: inr(t.invested), note: [t.unknown_cost > 0 ? `${t.unknown_cost} scheme${t.unknown_cost === 1 ? "" : "s"} without a known cost left out` : "",
                      // MONEY-5: a scheme with no NAV yet is at its cost from the statement, and says its value waits for a NAV
                      t.no_nav ? `with ${t.no_nav === 1 ? "a scheme" : `${t.no_nav} schemes`} at cost from your statement: ${t.no_nav === 1 ? "its value waits" : "their values wait"} for a NAV` : ""].filter(Boolean).join(" · ") || undefined },
                  { key: "gain", label: "Unrealised gain", value: inr(t.gain), tone: signTone(t.gain),
                    note: <>{base > 0 && <Delta value={t.gain}>{pct((t.gain / base) * 100)}</Delta>}{t.no_nav ? `${base > 0 ? " · " : ""}${t.no_nav} scheme${t.no_nav === 1 ? "" : "s"} without a NAV left out` : ""}</> },
                  { key: "xirr", label: <>XIRR, all schemes <Info label="What XIRR is">The yearly rate of return that accounts for when each rupee went in and came out: every purchase, redemption and dividend paid out, with today's value as the last amount.</Info></>,
                    value: xirrText(t.xirr), tone: signTone(t.xirr) },
                ]} />
                {/* the mix said once, in the card of the totals (it was a card of its own) */}
                <ShareTable label="Funds by category" head="Category" countHead="Schemes" detailHead="Official categories" footnote="Share of the current value, by each scheme's official category."
                  // (LIVE13B-007: a class with no sub-category in its funds' records says so with a dash, not a blank cell)
                  rows={view.allocation.map((a) => ({ key: a.broad, name: a.broad, count: a.schemes, detail: a.subs.map((s) => s.sub).join(", ") || "–", value: inr(a.value), pct: a.pct }))} />
              </BehindPart>) },
            held.length > 0 && (costsShown(costs) || behaviourShown(habits)) && { id: "mf-costs", name: "What your funds cost, and how you invested", tab: "Costs and habits", what: "each fund's expense ratio in rupees a year, your return against its own, your SIPs and redemptions", body: () => (
              <BehindPart label="Costs and how you invested" info="Each fund's total expense ratio (TER) as published and what it comes to in rupees a year, then your return against each fund's own, your SIPs and your redemptions. Each scheme's own figures are under it in Your schemes.">
                {/* TABLE-SWEEP: the totals over every fund as one table; they were seven tiles in two uneven rows */}
                {(costStatsShown(costs) || behaviourStatsShown(habits)) && <FigureTable label="What your funds cost, and how you invested" header="Total" valueHeader="Figure" rows={[...costFigures(costs), ...behaviourFigures(habits)]} />}
                {/* LIVE13B-007: what the plan keeps back of both, in one note with one button (it was two notes, two "See plans", one under the other) */}
                <CostNotes q={costs} lock={false} />
                <BehaviourNotes q={habits} lock={false} />
                <CardLock locks={[costLock(costs), behaviourLock(habits)]} />
                <Disclosure summary="How this is worked out"><CostHow q={costs} /><BehaviourHow q={habits} /></Disclosure>
              </BehindPart>) },
            { id: "mf-made", name: "How these figures are made, and kept", what: "the NAVs, the indices, the assumptions, and who sees them", body: () => (
              <HowMade>
                <p>{view.disclaimer}</p>
                {bench && <p>{bench.method}</p>}
                <p><b>What is assumed</b></p>
                <Notes label="Assumptions" items={view.assumptions} />
                <p><b>What each tax kind means</b></p>
                <Notes label="What each tax kind means" items={(Object.keys(view.kinds) as Kind[]).map((k) => view.kinds[k])} />
                <p>Your transactions are stored with your account only, used for this page, the tax report and your net worth, and never shared. Worked out on {dateOnly(view.as_of)}.</p>
                <p><button type="button" className="btn danger sm" onClick={() => setAsking(true)}><Trash size={16} />Delete my mutual fund data</button></p>
              </HowMade>) },
          ]} />
        </>
      )}
      {asking && <ConfirmDialog title="Delete my mutual fund data?" confirmLabel="Delete my mutual fund data" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>Every scheme and transaction is removed from StratLab. Your folios aren't touched.</ConfirmDialog>}
    </div>
  );
}

/** The financial years whose sales need a 31 Jan 2018 NAV that is missing. */
function gfYears(years: { label: string; rows: { gf?: string | null }[] }[]): string {
  return years.filter((y) => y.rows.some((r) => r.gf === "missing")).map((y) => y.label).join(", ");
}

function FmvRow({ onSave }: { onSave: (v: number | null) => void }) {
  const [v, setV] = useState("");
  return (
    <FormGrid onSubmit={(e) => { e.preventDefault(); if (Number(v) > 0) onSave(Number(v)); }}>
      <Field label="NAV on 31 Jan 2018" unit="₹" inputMode="decimal" placeholder="e.g. 42.15" value={v} onChange={(e) => setV(e.target.value)} />
      <FormActions><button type="submit" className="btn" disabled={!(Number(v) > 0)}>Save</button></FormActions>
    </FormGrid>
  );
}

/** What a scheme row says in red without being opened: the facts that make its figures not what they seem. */
function flagsOf(s: Scheme, needsFmv: boolean): string[] {
  return [
    s.cost_unknown && "Some units have no known cost",
    (s.short_units ?? 0) > 0 && "Redeemed more than the statement shows bought",
    (s.elss_early_units ?? 0) > 0 && "ELSS units redeemed inside the lock-in",
    needsFmv && "Needs its 31 Jan 2018 NAV",
  ].filter((f): f is string => !!f);
}

type SaleIn = Sale & { fy: string };

/** Where the tax kind came from: yours, the category, the statement's own mark, or (RC3M-010) only words in the name, which is a guess. */
function kindBasis(s: Pick<Scheme, "kind_set" | "kind_basis">): string {
  if (s.kind_set) return "Set by you";
  if (s.kind_basis === "name") return "Guessed from the fund's name; change it if it is wrong";
  return s.kind_basis === "hint" ? "From your statement" : "From the category";
}

/** A scheme's own facts, in its fold: folio, units, NAV, what went in and how it is taxed, and what is wrong with them if something is. */
function SchemeHolding({ s, setKind }: { s: Scheme; setKind: (key: string, kind: Kind | null) => void }) {
  return (
    <section aria-label={`Holding, ${s.name}`}>
      <h3>What you hold</h3>
      {/* TABLE-SWEEP (owner, 29 Oct): the holding's figures as a table, the tax kind as its own field under it (they were five tiles) */}
      <FigureTable label={`What you hold in ${s.name}`} header="Holding" valueHeader="Figure" noteHeader="As of" rows={[
        { key: "folio", label: "Folio", value: s.folio },
        { key: "units", label: "Units", value: qtyText(s.units) },
        { key: "nav", label: "NAV", value: price(s.nav, "INR"), note: <>{s.nav_date ? dateOnly(s.nav_date) : "–"}{s.nav_source === "statement" ? " · statement" : ""}</> },
        { key: "invested", label: "Invested", value: inr(s.invested) },
      ]} />
      <div className="mf-kind">
        <b className="k-small">Taxed as</b>
        <Select label={`How ${s.name} is taxed`} value={s.kind} onChange={(k) => setKind(s.key, k === s.kind_auto ? null : k as Kind)} options={(Object.keys(KIND_SHORT) as Kind[]).map((k) => ({ value: k, label: KIND_SHORT[k] }))} />
        <span className="k-note" data-testid="mf-kind-basis">{kindBasis(s)}</span>
      </div>
      {s.elss && <p className="k-note">ELSS lock-in: {qtyText(s.elss.locked_units)} units locked; the next free on {dateOnly(s.elss.next_free)}, all by {dateOnly(s.elss.all_free)}.</p>}
      {s.cost_unknown && <p className="k-note k-down">Some units have no purchase in the statement, so their cost isn't known. A statement from your first investment fixes this.</p>}
      {/* DG-021: units redeemed with no purchase before them, and the sale value that isn't in the capital gains */}
      {(s.short_units ?? 0) > 0 && <p className="k-note k-down" data-testid="mf-short">{qtyText(s.short_units!)} units were redeemed with no purchase before them in your files{s.short_sale ? `, so ${inr(s.short_sale)} of sale value is left out of the capital gains` : ""}. A statement from your first investment fixes this.</p>}
      {/* DG-024: ELSS units redeemed inside their three-year lock-in */}
      {(s.elss_early_units ?? 0) > 0 && <p className="k-note k-down" data-testid="mf-elss-early">{qtyText(s.elss_early_units!)} ELSS units were redeemed within 3 years of buying them, inside the lock-in. Check the dates in your statement.</p>}
    </section>
  );
}

/** The redemptions of one scheme matched to its purchases, every year in one table. */
function SchemeSales({ sales, name }: { sales: SaleIn[]; name: string }) {
  if (!sales.length) return null;
  const cols: Column<SaleIn & { i: number }>[] = [
    { key: "fy", header: "Year", rowHeader: true, cell: (r) => <>{r.fy}{r.gf === "applied" && <span className="k-note"> grandfathered</span>}{r.gf === "missing" && <span className="k-note k-down"> 31 Jan 2018 NAV missing</span>}</> },
    // site83 (owner, 20 Nov): nine columns ran past the opened scheme's row at 1000px ("Ga…" cut off): the two dates share a column (bought,
    // then sold under it) and the term its rate, so the table is the row's width with nothing cut
    { key: "held", header: "Bought, sold", numeric: true, cell: (r) => <>{dateOnly(r.bought)}<span className="k-sub-line">{dateOnly(r.sold)}</span></> },
    { key: "units", header: "Units", numeric: true, cell: (r) => qtyText(r.qty) },
    { key: "cost", header: "Cost", numeric: true, cell: (r) => inr(r.cost) },
    { key: "sale", header: "Sale", numeric: true, cell: (r) => inr(r.sale) },
    { key: "gain", header: "Gain or loss", numeric: true, cell: (r) => <span className={tone(r.gain)}>{inr(r.gain)}</span> },
    { key: "term", header: "Term", cell: (r) => <>{r.term === "LT" ? "Long" : "Short"}<span className="k-sub-line">{rate(r.rate)}</span></> },
  ];
  return (
    <section aria-label={`Sales, ${name}`}>
      <h3>Redemptions matched to purchases</h3>
      {/* TABLE-SWEEP: every redemption, none held back behind a "Show all" (a phone shows them ten cards at a time) */}
      <DataTable label={`Redemptions matched to purchases, ${name}`} stack columns={cols} rows={sales.map((r, i) => ({ ...r, i }))} rowKey={(r) => String(r.i)} />
    </section>
  );
}

function CardLock({ locks }: { locks: ({ what: string; plan: string } | null)[] }) {
  return <>{lockLines(locks).map((line) => <PlanNote key={line}>{line}</PlanNote>)}</>;
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function MutualFundsPage() {
  return <MemberScope family><MutualFundsPageInner /></MemberScope>;
}
