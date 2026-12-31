import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Behind, BehindPart, CalmHead, ColumnPick, FilterBar, filterChips, FindBox, holdsOf, HowMade, Pick, PictureWait, PopButton, shownColumns, useOpenRow } from "../../components/viz";
import { besideOf, FUND_FILTERS, FUND_GAINS, FUND_GAPS, FUND_PLANS, FUND_SHOW, FUND_SORTS, FUND_VIEW, FUND_VS, FUND_WORTH, FUND_YEARS, fundsLede, kindName, kindTints, passes, sorted, sums, type Benches } from "../../lib/myFunds";
import { useEvenPairs } from "../../lib/evenPairs";
import { TYPED, useViewState } from "../../lib/viewState";
import { FundsBeside, FundsHold, FundsStand } from "./FundsPicture";
import { FundRows, KIND_SHORT, rate, type Figure as Fig, type Kind, type Sale, type SaleIn, type Scheme } from "./FundRows";
import "../../components/holdpic.css";
import "./funds.css";
import { api, dataUrl } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, dateOnly, inr, pct, pctPlain, signTone, dateOnceIn } from "../../lib/format";
import { fileLine } from "../../lib/fileLine";
import { Trash, Upload } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { LIMITS } from "../../lib/plans";
import { Card, CardHead, ConfirmDialog, DataTable, Disclosure, EmptyState, ErrorState, Field, PlanNote, Seg, UploadButton, type Column, UploadProblem, usePhone, useUploadProblem, Notes } from "../../components/kit";
import { BoxRow, EmptyBox, FigureLine, FigureTiles, Rows, SlimRow } from "../../components/kit/blocks";
import { lockLines } from "../../lib/lockLines";
import { CostHow, CostNotes, costLock, costOf, costsShown, CostsPart, ter, useFundCosts } from "./FundCosts";
import { allFalls, BehaviourHow, BehaviourNotes, behaviourLock, behaviourShown, behaviourOf, fallCols, FallsTable, HabitsPart, hasGap, timingCols, timingRows, TimingTable, useFundBehaviour } from "./FundBehaviour";
import { movedYearNote, openFy } from "../../lib/fy";
import { importLine, mfLockLine } from "../../lib/mfImport";
import { useAskedFy, useTellFy } from "../../lib/useFy";
import { PlanInline } from "../../components/PlanInterest";
import { InboxButton, InboxPanel, useInbox } from "../../components/InboxPanel";
import { MemberScope, useOnePerson } from "../../components/MemberScope";

/* /money/mutual-funds: the Consolidated Account Statement read into every scheme's value at the latest NAV, what went in,
 * the gain and XIRR, the mix by category, and capital gains for each financial year. Built from the kit (components/kit).
 * Every part stands open (the owner, 29 Dec): where you stand, each fund beside its index, what you hold, the schemes (FundRows.tsx, where everything about one scheme is said
 * once: MF-1, RC2B-047), what they cost, how you invested, and each year's gains. */

type Bucket = { key: string; label: string; rate: number; gains: number; after_setoff: number; exempt: number; taxable: number; tax: number; slab?: boolean };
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
/** What each figure on the page counts, said once at its foot (each was an "i" beside a column). */
const FIGURES = [
  "Put in: what the units you still hold cost, matched first in, first out, including stamp duty. Units sold or switched out are not in it. Gain is the current value less that cost.",
  "Your return (XIRR): the yearly rate that accounts for when each rupee went in and came out: every purchase, redemption and dividend paid out, with today's value as the last amount. It isn't shown for less than a year of holding, or when the cost of some units isn't known.",
  "Against its index, or its kind: the published yearly return of the scheme's own plan over the period picked, less that of the index its fund house reports against, or of the average fund of its kind. Both are the fund's record, whatever day you bought.",
  "Cost a year: the fund's total expense ratio (TER) as published, times your current value. It is taken out of the fund a little each day, so the NAV and your value are already after it.",
  "Against the fund, and your timing: your return less the fund's own NAV return over the same dates; in rupees, your value today and what you took out, less what the same purchases and redemptions would come to at that return. Positive: timing added to the fund's return. Negative: it took away. It is what happened, not what to do next.",
];
type Mix = View["allocation"][number];
/** The classes of the official categories: how many schemes, which categories, the value and its share. */
const mixCols: Column<Mix>[] = [{ key: "c", header: "Category", rowHeader: true, cell: (a) => a.broad }, { key: "n", header: "Schemes", numeric: true, cell: (a) => a.schemes }, { key: "s", header: "Official categories", cell: (a) => a.subs.map((s) => s.sub).join(", ") || "–" },
  { key: "v", header: "Value (₹)", numeric: true, cell: (a) => a.value }, { key: "p", header: "Share (%)", numeric: true, cell: (a) => a.pct }];
type Problem = { line?: number; text: string; reason: string };
/** Each line of an imported file that was left out: its line number, what it said and why (TABLE-SWEEP: all of them, as a table). */
const problemCols: Column<Problem & { i: number }>[] = [
  { key: "l", header: "Where", rowHeader: true, cell: (p) => fileLine(p.line) },
  { key: "t", header: "What it said", wrap: true, cell: (p) => p.text || "–" },
  { key: "r", header: "Why it was left out", wrap: true, cell: (p) => p.reason },
];
type ImportReply = { kind: "cas" | "csv"; added: number; duplicates: number; over_limit: string[]; schemes: number; kept?: number; charges?: number; problems: Problem[]; limit: number | null; upgrade: string | null; view: View };

const vals = (o: { value: string }[], typed?: boolean) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
const FUND_ALLOWED = { show: vals(FUND_SHOW), plan: vals(FUND_PLANS), gain: vals(FUND_GAINS, true), worth: vals(FUND_WORTH, true), gap: vals(FUND_GAPS, true), years: vals(FUND_YEARS), sort: vals(FUND_SORTS), vs: vals(FUND_VS) };
const EXTRA = ["gap"];      // a column there to be added, off until picked
const MAX_MB = 5;
const xirrText = (x: number | null) => (x == null ? "–" : pct(x * 100));
/** An amount that is the whole of one just said says so, not the same figure again. */
const ofIt = (v: number, whole: number) => (v !== 0 && Math.abs(v - whole) < 0.5 ? "all of it" : inr(v));
const nOf = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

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
  const tellFy = useTellFy(), asked = useAskedFy();             // a link's year ("?fy=2025") is the year it opens on
  const [asking, setAsking] = useState(false);
  const resetFile = useRef<() => void>(() => undefined);
  const phone = usePhone();
  const [uploading, setUploading] = useState(false);      // the title row's box with the upload in it
  const [bench, setBench] = useState<Benches | null>(null), [noBench, setNoBench] = useState(false);
  const one = useOnePerson();
  const [box, setBox] = useInbox(one), [mail, setMail] = useState(false);      // the statement inbox: its button in the title row, its panel under it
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
  const costs = useFundCosts(version, one && !!view && held.length > 0);
  const habits = useFundBehaviour(version, one && !!view);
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
  // the figures on a scheme's strip, by their column: each figure and the line under it. The columns below are the same ones for the file and the "Columns" pick
  const vsKind = f.vs === "kind", worth = held.reduce((a, s) => a + (s.value ?? 0), 0);
  const figure: Record<string, Fig["of"]> = {
    val: (s) => ({ value: inr(s.value), note: s.units > 0 && s.value != null && worth > 0 ? `${((s.value / worth) * 100).toFixed(1)}% of all` : "no units now" }),
    put: (s) => ({ value: s.units > 0 ? inr(s.invested) : "–", note: "units you hold" }),
    gain: (s) => ({ value: s.gain == null ? "–" : inr(s.gain), tone: signTone(s.gain), note: s.gain == null ? (s.cost_unknown ? "cost not known" : "no NAV yet") : pct(s.gain_pct) }),
    // DG-026: a yearly rate of a few months' holding (137 days to −25.8%) isn't shown as one
    xirr: (s) => (s.held_days != null && s.held_days < 365 && s.units > 0 ? { value: "–", note: "under a year" } : { value: xirrText(s.xirr), tone: signTone(s.xirr), note: behaviourOf(habits, s.key)?.fund != null ? `a year, fund ${xirrText(behaviourOf(habits, s.key)!.fund)}` : "a year" }),
    index: (s) => { const g = beside(s); return !bench && !noBench ? { value: "…" } : g ? { value: pct(g.gap, 1), tone: signTone(Number(g.gap.toFixed(1))), note: `${pctPlain(g.back, 1).replace("-", "−")}, ${vsKind ? "kind" : "index"} ${pctPlain(g.mark, 1).replace("-", "−")}` } : { value: "–", note: "no figure" }; },
    ter: (s) => { const c = costOf(costs, s.key); return !c ? { value: "–", note: "no TER yet" } : costs.c?.full && c.cost_year != null ? { value: inr(c.cost_year), note: ter(c.ter) } : { value: ter(c.ter), note: "its TER" }; },
    gap: (s) => { const b = behaviourOf(habits, s.key); return b?.gap_pp == null ? { value: "–" } : { value: `${b.gap_pp > 0 ? "+" : b.gap_pp < 0 ? "−" : ""}${Math.abs(b.gap_pp).toFixed(1)} pts`, tone: signTone(b.gap_pp), note: `fund ${xirrText(b.fund)}` }; },
  };
  const back = (key: string) => (s: Scheme) => figure[key](s).value;
  const allSchemeCols: Column<Scheme>[] = [
    { key: "scheme", header: "Scheme", rowHeader: true, cell: (s) => s.name },
    { key: "val", header: "Value", numeric: true, cell: back("val"), csv: (s) => s.value ?? "" },
    { key: "put", header: "Put in", numeric: true, cell: back("put"), csv: (s) => (s.units > 0 ? s.invested ?? "" : "") },
    { key: "gain", header: "Gain", numeric: true, cell: back("gain"), csv: (s) => s.gain ?? "" },
    { key: "c-gain", header: "Gain (%)", csvOnly: true, cell: (s) => s.gain_pct, csv: (s) => s.gain_pct ?? "" },
    { key: "xirr", header: "Your return", numeric: true, cell: back("xirr"), csv: (s) => (s.xirr == null || (s.held_days != null && s.held_days < 365 && s.units > 0) ? "" : (s.xirr * 100).toFixed(2)) },
    { key: "index", header: vsKind ? "Against its kind" : "Against its index", numeric: true, cell: back("index"), csv: (s) => beside(s)?.gap ?? "" },
    { key: "c-kind", header: "Kind", csvOnly: true, cell: (s) => kindName(s), csv: (s) => kindName(s) },
    { key: "c-folio", header: "Folio", csvOnly: true, cell: (s) => s.folio, csv: (s) => s.folio },
    { key: "c-index", header: "Its index", csvOnly: true, cell: (s) => bench?.schemes[s.key]?.index, csv: (s) => bench?.schemes[s.key]?.index ?? "" },
    { key: "c-back", header: `Scheme's return, ${period} (%)`, csvOnly: true, cell: (s) => beside(s)?.back, csv: (s) => beside(s)?.back ?? "" },
    { key: "c-mark", header: `${vsKind ? "Average of its kind" : "Its index's return"}, ${period} (%)`, csvOnly: true, cell: (s) => beside(s)?.mark, csv: (s) => beside(s)?.mark ?? "" },
    { key: "ter", header: "Cost a year", numeric: true, cell: back("ter"), csv: (s) => costOf(costs, s.key)?.cost_year ?? "" },
    { key: "c-ter", header: "TER (%)", csvOnly: true, cell: (s) => costOf(costs, s.key)?.ter, csv: (s) => costOf(costs, s.key)?.ter ?? "" },
    { key: "gap", header: "Against the fund", numeric: true, cell: back("gap"), csv: (s) => behaviourOf(habits, s.key)?.gap_pp ?? "" },
  ];
  // a column of dashes says nothing: "Against the fund" is offered once any scheme has a gap to show
  const offered = allSchemeCols.filter((c) => c.key !== "gap" || schemes.some((s) => hasGap(habits, s.key))), schemeCols = shownColumns(offered, f.cols, EXTRA);
  const strip: Fig[] = schemeCols.filter((c) => !c.csvOnly && figure[c.key]).map((c) => ({ key: c.key, label: c.key === "index" ? (vsKind ? "Vs its kind" : "Vs its index") : String(c.header), of: figure[c.key] }));
  const bucketCols: Column<Bucket>[] = [
    { key: "kind", header: "Kind", rowHeader: true, cell: (b) => b.label },
    { key: "rate", header: "Rate", numeric: true, cell: (b) => rate(b.rate, b.slab) },
    { key: "gains", header: "Gains", numeric: true, cell: (b) => inr(b.gains) },
    { key: "after", header: "After set-off", numeric: true, cell: (b) => inr(b.after_setoff) },
    { key: "ex", header: "Exempt", numeric: true, cell: (b) => inr(b.exempt) },
    { key: "taxable", header: "Taxable", numeric: true, cell: (b) => inr(b.taxable) },
    { key: "tax", header: "Tax", numeric: true, cell: (b) => (b.slab ? <span className="k-small k-muted">At your slab rate</span> : inr(b.tax)) },
  ];
  const past = schemes.length - held.length;
  // nobody opens on an empty list: with nothing held now, what was held is shown
  const filters = useMemo(() => ({ ...f, show: f.show === "held" && view && !held.length ? "past" : f.show }), [f, view, held.length]);
  const left = useMemo(() => sorted(schemes.filter((s) => passes(s, filters, bench?.schemes[s.key])), filters, (k) => bench?.schemes[k]), [schemes, filters, bench]);
  const off = (k: (typeof FUND_FILTERS)[number]) => () => set({ [k]: FUND_VIEW[k] }), clear = () => reset([...FUND_FILTERS]);
  const narrowed = FUND_FILTERS.some((k) => f[k] !== FUND_VIEW[k]), whole = !narrowed && t && held.length > 0;
  const each = (of: (s: Scheme) => string) => [{ value: "", label: "All" }, ...[...new Set(schemes.map(of))].filter(Boolean).sort().map((x) => ({ value: x, label: x }))];
  const taxedAs = [{ value: "", label: "All" }, ...(Object.keys(KIND_SHORT) as Kind[]).filter((k) => schemes.some((s) => s.kind === k)).map((k) => ({ value: k, label: KIND_SHORT[k] }))];
  useEvenPairs();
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
            <span className="k-note" data-testid="mf-files">{txnWords(view)}</span>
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
    </>
  );
  // (the file box itself is hidden behind its button and can't take the focus: it is opened, as a press on its button would)
  const pickFile = () => { const el = document.querySelector<HTMLInputElement>('main input[aria-label="CAS PDF or CSV file"]'); el?.closest("label")?.scrollIntoView({ block: "center" }); el?.click(); };
  const totalCols: Column<NonNullable<typeof t>>[] = [["Current value (₹)", "value"], ["Invested (₹)", "invested"], ["Unrealised gain (₹)", "gain"], ["Schemes held", "held"]].map(([header, k]) => ({ key: k, header, cell: (x) => x[k as "value"], csv: (x) => x[k as "value"] }));
  // what stands: the server's own totals while every scheme held is shown, the sums of the ones left by the filters otherwise
  const pickedSums = sums(left), stands = t && (whole ? { value: t.value, invested: t.invested, gain: t.gain, base, held: t.held, unknown: t.unknown_cost, noNav: t.no_nav ?? 0 }
    : { ...pickedSums, unknown: left.filter((s) => s.units > 0 && s.cost_unknown).length, noNav: left.filter((s) => s.units > 0 && s.nav == null).length });
  const tint = useMemo(() => kindTints(schemes), [schemes]), tintOfKey = (key: string) => tint(kindName(schemes.find((s) => s.key === key) ?? { sub: "", broad: "" }));
  const showCosts = held.length > 0 && costsShown(costs), showHabits = behaviourShown(habits), b = habits.b, falls = allFalls(b), timing = timingRows(b), files = view?.files.length ?? 0;
  const besideCols: Column<Scheme>[] = allSchemeCols.filter((c) => ["scheme", "c-index", "c-back", "c-mark", "index"].includes(c.key));

  return (
    <div className="k-page">
      <CalmHead eyebrow="Money · Portfolio" title="Your mutual funds" label="Mutual funds"
        lede={fundsLede(held.length, past)}
        asOf={dateOnceIn(view ?? error, t?.held ? (t.nav_dates?.[1] ?? view?.nav_date) : null)} asOfLabel="NAVs up to"
        info="Your value, what you put in, the gain, XIRR, each scheme beside its index, your mix by category, and capital gains for each financial year. Only you can see your funds, and you can delete them at any time." infoLabel="What this page shows">
        <InboxButton box={box} open={mail} onOpen={setMail} />
        {ready && !some ? <button type="button" className="viz-pick pop-btn" data-filled="" onClick={pickFile}><Upload size={16} />Upload a statement</button>
          : <PopButton label="Upload your statement" text="Upload a statement" icon={<Upload size={16} />} wide filled disabled={!ready || !one} at={[uploading, setUploading]} testId="mf-upload">
              <div className="hold-box" data-arrange="off"><CardHead title="Upload your statement" info={uploadInfo} />{uploadForm}</div></PopButton>}
      </CalmHead>
      {mail && box && <InboxPanel box={box} set={setBox} what="funds" />}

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
        <EmptyState title="No funds yet">Upload your Consolidated Account Statement (CAS), or have it read from an email. Each scheme's value and gain, its return beside its index, and your capital gains for each tax year are then drawn here.</EmptyState>
        <p className="k-note">{view.disclaimer}</p>
        {/* last, since what the inbox says comes a moment later and would push down what is under it */}
        <Card id="mf-first"><CardHead title="Upload your statement" info={uploadInfo} />{uploadForm}</Card>
      </>)}

      {view && held.length === 0 && some && (
        // LIVE1B-015: nothing held: the answer is said first, in place of four zero tiles and a table with only its headers
        <EmptyState title="Every scheme in your files has been fully redeemed">You hold no units now. Your past redemptions and their gains are below.</EmptyState>
      )}
      {view && t && some && (
        <Behind page="my-funds" rows={[
          held.length > 0 && left.length > 0 && filters.show !== "past" && { id: "mf-totals", open: "wide", name: "Where you stand", what: "only you can see this page", csv: { name: "mutual fund totals", columns: totalCols, rows: [t] }, body: () => (
            <BehindPart label="Where you stand" info={navWhen ? `Valued at the NAV of ${navWhen}. Your yearly return (XIRR) counts when each rupee went in and came out.` : "No NAV is available yet."}>
              <FundsStand t={stands!} rows={left} narrowed={!whole} xirr={xirrText(t.xirr)} bench={bench} failed={noBench} view={filters} /></BehindPart>) },
          left.length > 0 && { id: "mf-beside", open: "main", name: "Each fund and its index", what: "each one's published yearly return beside the index its fund house reports against", csv: { name: "mutual funds and their indices", label: "Each fund and its index", columns: besideCols, rows: left }, body: () => (
            <BehindPart label="Each fund and its index" >
              <FundsBeside rows={left} all={schemes} bench={bench} failed={noBench} view={filters} set={set} /></BehindPart>) },
          held.length > 0 && left.some((s) => (s.value ?? 0) > 0) && { id: "mf-hold", open: "side", name: "What you hold", what: "by kind of fund, and by direct or regular plan", csv: { name: "mutual funds by category", label: "What you hold", columns: mixCols, rows: view.allocation }, body: () => (
            <BehindPart label="What you hold" info="Share of the current value, by each scheme's official category."><FundsHold rows={left} all={schemes} bench={bench} /></BehindPart>) },
          { id: "mf-list", testId: "mf-schemes", open: "wide", name: "Your schemes", count: left.length, what: "each scheme's figures, with its units, costs and sales folded under it", csv: { name: "mutual fund schemes", label: "Schemes", columns: schemeCols, rows: left }, body: () => (
            <BehindPart label="Your schemes" tools={<ColumnPick all={offered} value={f.cols} extra={EXTRA} onChange={(cols) => set({ cols })} />}
              info={'Press a scheme for its units, NAV, folio, cost, taxes, SIP record and sales. What each figure counts is under How these figures are made.'}>
              {/* each scheme is one row, said once; fully redeemed schemes apart ("Show"), so the list is what you hold (DG-026) */}
              {left.length > 0 ? <FundRows label={filters.show === "past" ? "Schemes you no longer hold" : "Schemes"} rows={left} figures={strip} costs={costs} habits={habits} bench={bench} tint={tint} asOf={view.as_of} sales={salesOf} missing={missing} gfFor={gfFor} setKind={(k, v) => void setKind(k, v)} setFmv={(k, v) => void setFmv(k, v)} />
                : <EmptyState title="No scheme matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try another kind of fund, or another word.</EmptyState>}
              {held.length > 0 && past > 0 && filters.show === "held" && <EmptyBox icon="clock" tint="grey" name={`You no longer hold ${past} other scheme${past === 1 ? "" : "s"} in your files`} action={<button type="button" className="btn quiet sm" data-testid="mf-past" onClick={() => set({ show: "past" })}>Show {past === 1 ? "it" : "them"}</button>} />}
              {/* what the plan includes, said where the list is (LIVE14B-011: the count only) */}
              {view.limit != null && <p className="k-note">{schemes.length} of {view.limit} free schemes used.</p>}
            </BehindPart>) },
          showCosts && { id: "mf-costs", open: "side", name: "What your funds cost", what: "each fund's expense ratio, in rupees a year", body: () => (
            <BehindPart label="What your funds cost">
              <CostsPart q={costs} tint={tintOfKey} />
              <CostNotes q={costs} lock={false} />
              <CardLock locks={[costLock(costs)]} />
              {costs.c?.total && <Disclosure summary="How the costs are worked out"><CostHow q={costs} /></Disclosure>}
            </BehindPart>) },
          showHabits && { id: "mf-habits", open: "main", name: "How you invested", what: "your timing, your SIPs and your redemptions", body: () => (
            <BehindPart label="How you invested">
              <HabitsPart q={habits} />
              <BehaviourNotes q={habits} lock={false} />
              <CardLock locks={[behaviourLock(habits)]} />
              {b?.total && <Disclosure summary="How this is worked out"><BehaviourHow q={habits} /></Disclosure>}
            </BehindPart>) },
          b && timing.length > 0 && { id: "mf-timing", open: falls.length ? undefined : "wide", name: "Your timing, fund by fund", what: "your return against the fund's own", count: timing.length, icon: "clock", tint: "orange", csv: { name: "mutual fund timing", label: "Your timing, fund by fund", columns: timingCols(b), rows: timing }, body: () => <BehindPart label="Your timing, fund by fund"><TimingTable b={b} /></BehindPart> },
          b && falls.length > 0 && { id: "mf-falls", name: "Sold after a fall", what: `redemptions ${b.fall_pct}% or more under the fund's high`, count: falls.length, icon: "line", tint: "red", csv: { name: "mutual funds sold after a fall", label: "Sold after a fall", columns: fallCols(true), rows: falls }, body: () => <BehindPart label="Sold after a fall"><FallsTable b={b} /></BehindPart> },
          { id: "mf-gains", open: "wide", name: "Capital gains by year", count: view.gains?.years.length || undefined, what: "each tax year's gains, how they are taxed, and dividends paid out", csv: { name: "mutual fund gains by rate", label: "Gains by rate", columns: bucketCols, rows: y?.buckets ?? [] }, body: () => (
            <BehindPart label="Capital gains by year" tools={(view.gains?.years.length ?? 0) > 0 ? (
              <Pick label="Financial year" value={String(fy ?? "")} onChange={(x) => { setFy(Number(x)); tellFy(Number(x)); setMovedFrom(null); }}
                options={view.gains!.years.map((x) => ({ value: String(x.fy), label: `${x.label}${x.fy === view.gains!.current_fy ? " (this year)" : ""}` }))} />) : undefined}>
              {/* the limit it lifts is named, as on Plans (DP2-012: the lock didn't say Free keeps 5 funds; LIVE11B-008: only once the schemes held reach it) */}
              {!view.gains_allowed && <PlanNote>{mfLockLine(held.length, LIMITS.free.mf_schemes, view.gains_plan)}</PlanNote>}
              {view.gains && <>
                {movedFrom != null && y && movedFrom !== y.fy && <p className="k-note" data-testid="mf-moved-year">{movedYearNote(movedFrom, y.fy, view.gains.current_fy, "redemptions")}</p>}
                {view.gains.years.length === 0 && <EmptyState title="No gains realised yet">No redemptions or switches out yet, so no gains have been realised.</EmptyState>}
                {y && (
                  <>
                    <FigureTiles label={`Capital gains, ${y.label}`} cols={4} testId="mf-year" tiles={[
                      { label: "Short-term", value: inr(y.stcg.net), tone: signTone(y.stcg.net), note: y.stcg.sales > 0 ? `net, on ${inr(y.stcg.sales)} of sales` : "nothing sold" },
                      { label: "Long-term", value: inr(y.ltcg.net), tone: signTone(y.ltcg.net), note: y.ltcg.sales > 0 ? `net, on ${inr(y.ltcg.sales)} of sales` : "nothing sold" },
                      { label: "Tax at special rates", value: inr(y.tax), note: "before cess; slab-rate gains are taxed with your income" },
                      { label: "Dividends paid out", value: inr(y.dividends), note: "income at your slab rate" }]} />
                    {y.buckets.length > 0 && <div className="mf-rows"><Rows label="Gains by rate">{y.buckets.map((k) => (
                      <BoxRow key={k.key} name={k.label} testId="mf-rate" actions={<FigureLine label={`${k.label}, ${y.label}`} figures={[
                        { label: "Gains", value: inr(k.gains), tone: signTone(k.gains) }, { label: "After set-off", value: ofIt(k.after_setoff, k.gains) }, { label: "Exempt", value: inr(k.exempt) }, { label: "Taxable", value: ofIt(k.taxable, k.gains) },
                        { label: "Tax", value: k.slab ? "At your slab" : inr(k.tax) }]} />}>{k.slab ? "taxed with your income" : `taxed at ${rate(k.rate)}`}</BoxRow>))}</Rows></div>}
                    <p className="k-note">The long-term exemption here counts your funds alone. The <Link className="link" to="/tax-report">tax report</Link> adds these gains to your shares', shares the exemption and set-off between them, and includes them in the year's total tax estimate.</p>
                    {/* the split by scheme is under each scheme in the list, with all its years (it was a table of every scheme again) */}
                    {y.count > 0 && <p className="k-note" data-testid="mf-sales-pointer">{y.count} redemption{y.count === 1 ? "" : "s"} matched to purchases in {y.label}. Each is listed under its scheme in Your schemes.</p>}
                  </>
                )}
                {view.gains.gf_missing.length > 0 && (
                  <SlimRow icon="warn" tint="orange" name={`${nOf(view.gains.gf_missing.length, "scheme")} ${view.gains.gf_missing.length === 1 ? "needs" : "need"} the NAV of 31 Jan 2018`}>{gfFor ? `For sales in ${gfFor}. ` : ""}Enter it under {view.gains.gf_missing.length === 1 ? "the scheme" : "each scheme"} in Your schemes.</SlimRow>
                )}
                <Disclosure summary="How these gains are worked out" testId="mf-gains-how">
                  {!!y?.steps.length && <Notes label={`How the gains of ${y.label} are worked out`} items={y.steps} />}
                  <Notes label="About these gains" items={view.gains.notes} />
                </Disclosure>
              </>}
            </BehindPart>) },
          { id: "mf-yours", open: "wide", name: "Your statement", what: "what is read, and all of it gone", body: () => <BehindPart label="Your statement">
            <SlimRow name={b?.last_txn ? `Covers up to ${dateOnly(b.last_txn)}` : `${files} file${files === 1 ? "" : "s"} read`} testId="mf-yours"
              actions={<button type="button" className="btn danger sm" onClick={() => setAsking(true)}><Trash size={16} />Delete my fund data</button>}>{txnWords(view)}. A newer statement brings in what you bought or sold since.</SlimRow></BehindPart> },
          { id: "mf-made", name: "How these figures are made", what: "the NAVs, the indices, the assumptions, and who sees them", body: () => (
            <HowMade>
              <p>{view.disclaimer}</p>
              {bench && <p>{bench.method}</p>}
              <p><b>What each figure counts</b></p>
              <Notes label="What each figure counts" items={FIGURES} />
              <p><b>What is assumed</b></p>
              <Notes label="Assumptions" items={view.assumptions} />
              <p><b>What each tax kind means</b></p>
              <Notes label="What each tax kind means" items={(Object.keys(view.kinds) as Kind[]).map((k) => view.kinds[k])} />
              <p>Your transactions are stored with your account only, used for this page, the tax report and your net worth, and never shared. Worked out on {dateOnly(view.as_of)}.</p>
            </HowMade>) },
        ]} />
      )}
      {asking && <ConfirmDialog title="Delete my mutual fund data?" confirmLabel="Delete my fund data" busy={busy} onConfirm={() => void remove()} onClose={() => setAsking(false)}>Every scheme and transaction is removed from StratLab. Your folios aren't touched.</ConfirmDialog>}
    </div>
  );
}

/** The financial years whose sales need a 31 Jan 2018 NAV that is missing. */
function gfYears(years: { label: string; rows: { gf?: string | null }[] }[]): string {
  return years.filter((y) => y.rows.some((r) => r.gf === "missing")).map((y) => y.label).join(", ");
}

/** "12 transactions and 2 stamp duty or tax lines from 1 file · 3 d ago": what has been read so far. */
const txnWords = (v: View) => `${(v.txns - (v.charge_lines ?? 0)).toLocaleString("en-IN")} transactions${v.charge_lines ? ` and ${v.charge_lines.toLocaleString("en-IN")} stamp duty or tax lines` : ""} from ${v.files.length} file${v.files.length === 1 ? "" : "s"}${v.updated_at ? ` · ${ago(v.updated_at)}` : ""}`;

function CardLock({ locks }: { locks: ({ what: string; plan: string } | null)[] }) {
  return <>{lockLines(locks).map((line) => <PlanNote key={line}>{line}</PlanNote>)}</>;
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function MutualFundsPage() {
  return <MemberScope family><MutualFundsPageInner /></MemberScope>;
}
