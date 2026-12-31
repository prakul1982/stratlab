import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Download, Lock } from "../../components/Icons";
import { gatePlan, PAGE_GATES } from "../../lib/gates";
import { lockWords } from "../../lib/lockText";
import { track } from "../../lib/analytics";
import { download as saveFile } from "../../lib/share";
import { Card, CardHead, type Column, DataTable, EmptyState, ErrorState, FigureTable, PlanNote, Skeleton, TitleNote } from "../../components/kit";
import { BoxRow, DateTile, EmptyBox, FactBoxes, FigureTiles, type IconName, IconSquare, OpenBoxes, Rows, SlimRow, type Tint } from "../../components/kit/blocks";
import { CalmHead, Pick } from "../../components/viz";
import { AGE_TEXT, type Cell, type Glance, isFigure, type Line, linesText, noteLook, plainSheet, type Sheet, whichReturn } from "../../lib/itr";
import { fyLink, movedYearNote } from "../../lib/fy";
import { useAskedFy, useTellFy } from "../../lib/useFy";
import { dateOnly, inr, minus } from "../../lib/format";
import { featureName } from "../../lib/gates";
import { PLAN_NAME } from "../../lib/plans";
import { MemberScope } from "../../components/MemberScope";

/* /money/itr: the year's figures from the tax report, tax tools and US stocks, laid out as the ITR-2 and ITR-3 schedules,
 * to download as a workbook, CSV files or a PDF pack for a CA. As approved on 29 Dec 2026: the downloads, the year at a glance, a box a schedule, and what to know before it is sent. */
import "./itr.css";

type View = {
  fy: number; label: string; ay: string; label_text: string; check: string; locked: boolean; plan: string; summary: Line[];
  sources: string[]; assumptions: string[]; years: number[]; tables: Sheet[];
  /** what the return needs that these files don't have (DH-011) */
  not_covered?: string[];
  /** the year's few answers as figures, and the return's last date */
  glance: Glance;
};
type Format = "xlsx" | "zip" | "pdf";
/** A year with anything in its schedules. Release 225 (P2-16): Part B-TTI's lines are the tax arithmetic every ended year has (all ₹0 with nothing
 * in it), so they don't make a year one with figures: the page opened on an empty FY 2025-26 beside the trades of FY 2026-27. */
const hasLines = (v: View) => v.tables.some((t) => t.count > 0 && t.key !== "tti");

const FORMATS: [Format, string, string, Tint][] = [
  ["pdf", "PDF pack for your CA", "Summary, schedules, workings, assumptions and sources", "red"], ["xlsx", "Excel workbook", "Every schedule on its own sheet", "green"],
  ["zip", "CSV files (ZIP)", "One file per schedule, with the 112A upload layout", "blue"],
];
/** The summary lines that are the year's answers, first in the table of every figure. */
const HEADLINE = /^(Total tax estimate|Payable now)/;
const fyLabel = (y: number) => `FY ${y}-${String(y + 1).slice(2)}`;
const cell = (v: Cell) => (v == null ? "" : typeof v === "number" ? minus(v.toLocaleString("en-IN", { maximumFractionDigits: 2 })) : v);

/** A schedule's table: the columns the server names, numbers on the right, the first column naming the row. */
function Schedule({ t }: { t: Sheet }) {
  const columns: Column<{ i: number; r: Cell[] }>[] = (t.columns ?? []).map((c, i) => ({
    key: String(i), header: c, numeric: i > 0 && (t.rows ?? []).some((r) => typeof r[i] === "number"), rowHeader: i === 0, cell: (x) => cell(x.r[i] ?? null),
  }));
  return <DataTable label={t.title} columns={columns} rows={(t.rows ?? []).map((r, i) => ({ i, r }))} rowKey={(x) => String(x.i)} />;
}
const NoteBoxes = ({ label, texts }: { label: string; texts: readonly string[] }) => <FactBoxes label={label} facts={texts.map((text) => ({ ...noteLook(text), text }))} />;

/** The year at a glance: four boxes from the server's own lines, what it says in words, and every figure in one table behind a button. */
function YearCard({ v }: { v: View }) {
  const [every, setEvery] = useState(false), g = v.glance;
  const words = (v?.summary ?? []).filter((s) => !isFigure(s.value) && s.label !== "Financial year");
  const figs = (v?.summary ?? []).filter((s) => isFigure(s.value));
  const line = (re: RegExp) => figs.find((s) => re.test(s.label)), tax = line(/^Tax, rounded/), estimate = line(/^Total tax estimate/), left = line(/^Payable now/) ?? line(/^(Still to pay|Refund due)/), fits = words.find((s) => s.label === "Return that fits");
  const p = g.paid, paid = p.advance + p.self + p.tds + p.tcs, by = [p.advance > 0 && "advance tax", p.self > 0 && "self-assessment tax", p.tds > 0 && "TDS", p.tcs > 0 && "TCS"].filter(Boolean).join(", ");
  const more = [g.interest > 0 && `${inr(g.interest)} interest`, g.fee > 0 && `${inr(g.fee)} late fee`].filter(Boolean).join(" and "), form = fits && whichReturn(fits.value), refund = !!left && /^Refund/.test(left.label);
  return (
    <Card id="itr-year" testId="itr-year">
      <CardHead title="Your year at a glance" />
      <FigureTiles label="Your year at a glance" tiles={[
        !!(tax ?? estimate) && { label: "Tax for the year", value: (tax ?? estimate)!.value, note: `${tax ? "as the return rounds it, " : ""}${g.who.regime} regime` },
        { label: "Paid so far", value: inr(paid), note: by || <Link className="link" to={fyLink("/money/tax-tools", v.fy)}>none entered yet</Link> },
        !!left && { label: left.label.replace(/[ ,(].*$/, "") === "Payable" ? "Payable now" : refund ? "Refund due" : "Still to pay", value: left.value, tone: refund ? "up" : undefined, note: more ? `with ${more}` : refund ? "an estimate" : "no interest so far", on: true },
        !!form && { label: "Which return", value: form.form, note: form.why },
      ]} />
      {words.filter((s) => s !== fits).map((s) => <SlimRow key={s.label} icon={/audit/i.test(s.label) ? "warn" : "doc"} tint={/audit/i.test(s.label) ? "orange" : "purple"} name={s.label}>{s.value}</SlimRow>)}
      <div className="itr-every"><span className="k-note">{figs.length} figures in all, worked out from your files</span><button type="button" className="btn quiet sm" aria-expanded={every} onClick={() => setEvery(!every)}>{every ? "Hide the figures" : "See every figure"}</button></div>
      {every && <FigureTable label="The year's figures" header={`Figure, ${v.label}`} valueHeader="Amount" noteHeader={null}
        rows={[...figs.filter((s) => HEADLINE.test(s.label)), ...figs.filter((s) => !HEADLINE.test(s.label))].map((s) => ({ key: s.label, label: HEADLINE.test(s.label) ? <b>{s.label}</b> : s.label, value: HEADLINE.test(s.label) ? <b>{s.value}</b> : s.value }))} />}
    </Card>);
}

/** The schedules: one with lines is a box that opens on its full table and notes, one with nothing this year a dashed box. Schedule 112A stands open on a computer, as it did; a
 * phone starts with all of them shut, since its fifteen columns fill many screens. */
const isPhone = () => window.matchMedia("(max-width: 640px)").matches;
function FileCard({ v }: { v: View }) {
  const [open, setOpen] = useState<string | null>(isPhone() ? null : "itr-112a"), full = v.tables.filter((t) => t.count), none = v.tables.filter((t) => !t.count);
  return (
    <Card id="schedules" label="Schedules">
      <CardHead title={<>What is in the file<TitleNote>{full.length} of {v.tables.length} schedules have lines this year</TitleNote></>} />
      <div className="itr-boxes">
        <OpenBoxes label="Schedules with lines" open={open} onOpen={setOpen} min={270} boxes={full.map((t) => { const p = plainSheet(t); return ({
          id: `itr-${t.key}`, icon: "check", tint: "green", name: p.name, what: [p.under, linesText(t.count)].filter(Boolean).join(", "), body: () => (
            <div className="itr-sheet"><h3 className="k-sub">{t.title}</h3>
              {v.locked || !t.columns ? <p className="k-small k-muted">The full table is on the {v.plan} plan.</p> : t.rows && t.rows.length > 0 ? <Schedule t={t} />
                : <EmptyState title={`Nothing to report in ${v.label}`}>Nothing in this schedule from your files for the year. Upload trades on the <Link className="link" to="/tax-report">tax report</Link> to fill it.</EmptyState>}
              {!!t.notes?.length && <NoteBoxes label={`About ${t.title}`} texts={t.notes} />}</div>) }); })} />
        {none.length > 0 && <ul className="itr-none" aria-label="Schedules with nothing this year" data-testid="itr-empty">
          {none.map((t) => { const p = plainSheet(t); return <li key={t.key} title={t.title}><EmptyBox icon="doc" tint="grey" name={p.name}>{p.under ? `${p.under}, ` : ""}nothing this year</EmptyBox></li>; })}</ul>}
      </div>
      {none.length > 0 && <p className="k-note">Upload trades on the <Link className="link" to="/tax-report">tax report</Link> to fill the schedules with nothing this year.</p>}
    </Card>);
}

const FROM: { icon: IconName; tint: Tint; name: string; page: string; to: (fy: number) => string }[] = [
  { icon: "swap", tint: "blue", name: "Share sales, intraday and F&O", page: "Tax report", to: (fy) => fyLink("/tax-report", fy) }, { icon: "coins", tint: "green", name: "Dividends", page: "Tax tools", to: (fy) => fyLink("/money/tax-tools?tab=dividends", fy) },
  { icon: "receipt", tint: "purple", name: "TDS and tax paid", page: "Tax tools", to: (fy) => fyLink("/money/tax-tools", fy) }, { icon: "globe", tint: "gold", name: "US shares", page: "US stocks tax", to: (fy) => fyLink("/money/us-tax", fy) },
  { icon: "pie", tint: "teal", name: "Funds", page: "Mutual funds", to: (fy) => fyLink("/money/mutual-funds", fy) },
];
/** What to know before it is sent: what the return needs beyond the file, where each figure comes from, what is assumed, and the last date. */
function BeforeCard({ v }: { v: View }) {
  const { who, due } = v.glance, day = dateOnly(due.date);
  return (
    <Card id="itr-before" testId="itr-before">
      <CardHead title={<>Before you send it<TitleNote>press one to open it here</TitleNote></>} />
      <OpenBoxes label="Before you send it" boxes={[
        !!v.not_covered?.length && { id: "itr-missing", testId: "itr-not-covered", icon: "warn" as const, tint: "orange" as const, name: "Not in the file", what: "what your CA adds", body: () => (
          <div className="itr-sheet"><p className="k-small">Parts of the return these files can't fill: they need figures StratLab doesn't have, or the portal works them out.</p><NoteBoxes label="Not covered here" texts={v.not_covered!} />
            <p className="k-note">StratLab doesn't file returns: filing on someone's behalf needs registration as an e-return intermediary with the Income Tax Department. Upload or type these figures into the return yourself, or hand the pack to your CA.</p></div>) },
        { id: "itr-sources", icon: "doc" as const, tint: "blue" as const, name: "Where the figures come from", short: "Where figures come from", what: "your files, page by page", body: () => (
          <div className="itr-sheet"><p className="k-small">The figures from your tax report, tax tools and US stocks, shaped like the ITR-2 and ITR-3 schedules they cover.</p>
            <div className="itr-from"><Rows label="Where each part is worked out">{FROM.map((x) => <BoxRow key={x.name} icon={x.icon} tint={x.tint} name={x.name} to={x.to(v.fy)} value={x.page} />)}</Rows></div>
            <NoteBoxes label="Sources" texts={v.sources} /></div>) },
        { id: "itr-assumed", icon: "book" as const, tint: "gold" as const, name: "What is assumed", what: "residency, age, regime", body: () => (
          <div className="itr-sheet"><FigureTiles label="Who the estimate is for" tiles={[{ label: "Resident in India", value: who.resident ? "Yes" : "No" }, { label: "Age", value: AGE_TEXT[who.age] ?? who.age }, { label: "Regime", value: who.regime === "new" ? "New" : "Old" }]} />
            <p><Link className="btn quiet sm" to={`${fyLink("/tax-report", v.fy)}#tax-inputs`}>Change these</Link></p>
            <NoteBoxes label="Assumptions" texts={v.assumptions} /></div>) },
        { id: "itr-due", icon: "calendar" as const, tint: "red" as const, name: "Last date to file", ...(due.past ? { due: `passed on ${day}` } : { what: day }), body: () => (
          <Rows label="Last date to file">
            <BoxRow lead={<DateTile date={due.date} tint="red" />} name={due.past ? `The return for ${v.label} ${due.said}` : day} testId="itr-due-day">{due.past ? "Interest on unpaid tax and a late fee can be added after it; Tax tools works them out." : `File ${due.said}. After it, interest and a late fee are added.`}</BoxRow>
            <BoxRow lead={<DateTile date={due.belated} />} name={`A late return can be filed until ${dateOnly(due.belated)}`} />
            {due.audit && <BoxRow icon="warn" tint="orange" name="Tax audit">{due.audit}</BoxRow>}
          </Rows>) },
      ].filter((b) => b !== false)} />
    </Card>);
}

function ItrExportPageInner() {
  const { fail, me } = useApp();
  const yours = PLAN_NAME[(me?.plan ?? "free") as "free" | "basic" | "pro"] ?? "Free";
  const [v, setV] = useState<View | null>(null);
  // the lock is known from the account before the schedules are laid out: the note over the downloads is there from the first frame, so they don't move down when the answer comes (30 Dec 2026, r236)
  const lock = v ? (v.locked ? v.plan : null) : me?.plan_info?.features?.itr_export === false ? PLAN_NAME[gatePlan(PAGE_GATES["/money/itr"])] : null;
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [loadingFy, setLoadingFy] = useState<number | null>(null);      // the year being laid out, while the last one stays on the page (dimmed)
  const seq = useRef(0);                  // the year picked last is the one shown, whatever order the answers come in
  const picked = useRef<number | null>(null);
  const [getting, setGetting] = useState<Format | null>(null);

  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const tellFy = useTellFy(), asked = useAskedFy();             // a link's year ("?fy=2025") is the year it opens on
  const one = useCallback((fy?: number) => api<View>(`/money/itr${fy ? `?fy=${fy}` : ""}`), []);
  /** A year picked by hand opens as it is. */
  const load = useCallback((fy: number) => {
    const n = ++seq.current;
    picked.current = fy;
    setLoadingFy(fy); setError(null);
    setMovedFrom(null);
    one(fy).then((x) => { if (n === seq.current) { setV(x); setLoadingFy(null); } })
      .catch((e) => { if (n !== seq.current) return; setLoadingFy(null); setError((e as Error).message); fail(e); });
  }, [one, fail]);
  /** The Money pages' one rule (lib/fy openFy): the year a link asked for, else the year being
   * filed; when that year has no schedule lines and another has, the latest year that has some, said in one line. */
  useEffect(() => {
    let live = true;
    setError(null);
    (async () => {
      const first = await one(asked ?? undefined);
      if (!live) return;
      if (asked != null || hasLines(first)) { setV(first); return; }
      for (const y of [...first.years].sort((a, b) => b - a)) {
        if (y === first.fy) continue;
        const v = await one(y);
        if (!live) return;
        if (hasLines(v)) { setMovedFrom(first.fy); setV(v); return; }
      }
      setV(first);
    })().catch((e) => { if (!live) return; setError((e as Error).message); fail(e); });
    return () => { live = false; };
  }, [one, asked, fail, tries]);

  const download = async (f: Format) => {
    if (!v) return;
    setGetting(f);
    try {
      const r = await api<Response>(`/money/itr/export?fy=${v.fy}&format=${f}`, { raw: true });
      const base = `stratlab-ITR-FY-${v.fy}-${String(v.fy + 1).slice(2)}`;
      // MONEY-3: one save helper (lib/share download): in the page while clicked, its address kept, an empty file an error
      saveFile(await r.blob(), f === "pdf" ? `${base}-CA-pack.pdf` : f === "zip" ? `${base}-schedules.zip` : `${base}-schedules.xlsx`);
      track("itr export", { format: f });
    } catch (e) { fail(e); } finally { setGetting(null); }
  };

  return (
    <div className="k-page itr-page" data-plan-notes="own">
      <CalmHead eyebrow="Money · Tax" title="Your return, ready for your CA" label="ITR export"
        info="Schedule 112A scrip by scrip, Schedule CG, dividends, intraday and F&O turnover, tax paid, foreign income and Schedule FA, to download as a spreadsheet or one PDF for your CA. What the return needs beyond them is under Not in the file. Only you can see these figures." infoLabel="What is in the schedules">
        <Pick label="Tax year" testId="itr-fy" value={String(loadingFy ?? v?.fy ?? "")} disabled={!v} onChange={(x) => { load(Number(x)); tellFy(Number(x)); }}
          options={v ? v.years.map((y) => ({ value: String(y), label: `${fyLabel(y)} (AY ${y + 1}-${String(y + 2).slice(2)})` })) : [{ value: "", label: "…" }]} />
      </CalmHead>

      {v && movedFrom != null && movedFrom !== v.fy && <p className="k-small k-muted" data-testid="itr-moved-year">{movedYearNote(movedFrom, v.fy, v.years[0] ?? v.fy, "figures")}</p>}
      {error && <ErrorState title="Your schedules couldn't be laid out" action={{ label: "Try again", onClick: () => (picked.current != null ? load(picked.current) : setTries((n) => n + 1)) }}>{error}</ErrorState>}
      {(v || !error) && <div className="k-page itr-year" aria-busy={loadingFy != null}>
        <Card id="itr-download">
          <CardHead title={v ? <><span className="nowrap">Download for {v.label}</span>{" "}<TitleNote>assessment year {v.ay}</TitleNote></> : <><span className="nowrap">Download<span className="itr-soon" aria-hidden="true"> for FY 2026-27</span></span>{" "}<TitleNote><span className="itr-wait" aria-hidden="true">assessment year 2027-28</span></TitleNote></>} />
          {/* the page lock's words (PageLock.lockWords), so the two never read differently (R6O-013, DP2-012); said once (RC2B-017) */}
          {lock && <div id="itr-why-off"><PlanNote>Part of this page is on the {lock} plan. {lockWords(featureName("itr_export"), lock, yours, false)} Below is what each schedule would hold.</PlanNote></div>}
          {/* the three stand alike, and when they're off the reason is over them (DP2-011) */}
          <div className="k-downloads itr-dl">
            {FORMATS.map(([f, label, hint, tint]) => (
              <button key={f} type="button" className="btn outline" disabled={!v || v.locked || !!getting || loadingFy != null} onClick={() => download(f)}
                aria-describedby={lock ? "itr-why-off" : undefined} title={lock ? `On the ${lock} plan` : undefined}>
                <IconSquare icon="doc" tint={tint} /><span>{getting === f ? "Making it…" : label}<small>{hint}</small></span>{lock ? <Lock size={16} /> : <Download size={18} />}
              </button>
            ))}
          </div>
          <p className="k-small itr-not" role="note" aria-label="Not a filed return"><b>Not a filed return.</b> {v?.label_text ?? NOT_FILED} {v?.check ?? CHECK_IT}</p>
        </Card>
        {!v ? <Card><Skeleton label="Laying out your schedules" /></Card> : <><YearCard v={v} />{v.tables.length > 0 && <FileCard v={v} />}<BeforeCard v={v} /></>}
      </div>}
      {v && <p className="k-small k-muted" role="note" aria-label="Estimate only"><b>Estimate only.</b> From your own figures, not tax advice. Check it with a chartered accountant (CA) before you file.</p>}
    </div>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
// money_itr.LABEL and CHECK, drawn whole from the first frame so the form under them doesn't move down when the figures come (Release 236)
const NOT_FILED = "Prepared by StratLab from your files to help you or your CA fill the return. This is not a filed return, and StratLab files nothing for you.";
const CHECK_IT = "Check every figure against your broker's statements, Form 26AS and the AIS before you use it, and use the portal's own computation when you file.";

export function ItrExportPage() {
  return <MemberScope><ItrExportPageInner /></MemberScope>;
}
