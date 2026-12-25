import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Download, Lock } from "../../components/Icons";
import { lockWords } from "../../lib/lockText";
import { track } from "../../lib/analytics";
import { download as saveFile } from "../../lib/share";
import { Card, CardHead, type Column, DataTable, Disclosure, EmptyState, ErrorState, Field, FigureTable, FormGrid, Notes, Notice, PageHeader, PlanNote, ScrollList, Select, Skeleton } from "../../components/kit";
import { movedYearNote } from "../../lib/fy";
import { useAskedFy } from "../../lib/useFy";
import { minus } from "../../lib/format";
import { featureName } from "../../lib/gates";
import { PLAN_NAME } from "../../lib/plans";
import { MemberScope } from "../../components/MemberScope";

/* /money/itr: the year's figures from the tax report, tax tools and US stocks, laid out as the ITR-2 and ITR-3 schedules,
 * to download as a workbook, CSV files or a PDF pack for a CA. Built from the kit (components/kit). */

type Cell = string | number | null;
type Sheet = { key: string; title: string; count: number; columns?: string[]; rows?: Cell[][]; notes?: string[] };
type View = {
  fy: number; label: string; ay: string; label_text: string; check: string; locked: boolean; plan: string; summary: { label: string; value: string }[];
  sources: string[]; assumptions: string[]; years: number[]; tables: Sheet[];
  /** what the return needs that these files don't have (DH-011) */
  not_covered?: string[];
};
type Format = "xlsx" | "zip" | "pdf";
/** A year with anything in its schedules. Release 225 (P2-16): Part B-TTI's lines are the tax arithmetic every ended year has (all ₹0 with nothing
 * in it), so they don't make a year one with figures: the page opened on an empty FY 2025-26 beside the trades of FY 2026-27. */
const hasLines = (v: View) => v.tables.some((t) => t.count > 0 && t.key !== "tti");

const FORMATS: [Format, string, string][] = [
  ["xlsx", "Excel workbook", "Every schedule on its own sheet"], ["zip", "CSV files (ZIP)", "One file per schedule, with the 112A upload layout"],
  ["pdf", "PDF pack for your CA", "Summary, schedules, workings, assumptions and sources"],
];
/** The summary lines that are the year's answers, shown as big figures; the rest of the figures are a list under them. */
const HEADLINE = /^(Total tax estimate|Payable now)/;
/** A summary line that is a figure (₹1,000, −₹1,000, 12): the others are words (the year, the return that fits, the audit). */
const isFigure = (value: string) => /^[−+-]?[₹$\d]/.test(value) && value.length < 18;
const fyLabel = (y: number) => `FY ${y}-${String(y + 1).slice(2)}`;
const cell = (v: Cell) => (v == null ? "" : typeof v === "number" ? minus(v.toLocaleString("en-IN", { maximumFractionDigits: 2 })) : v);

/** A schedule's table: the columns the server names, numbers on the right, the first column naming the row. */
function Schedule({ t }: { t: Sheet }) {
  const columns: Column<{ i: number; r: Cell[] }>[] = (t.columns ?? []).map((c, i) => ({
    key: String(i), header: c, numeric: i > 0 && (t.rows ?? []).some((r) => typeof r[i] === "number"), rowHeader: i === 0, cell: (x) => cell(x.r[i] ?? null),
  }));
  return <DataTable label={t.title} columns={columns} rows={(t.rows ?? []).map((r, i) => ({ i, r }))} rowKey={(x) => String(x.i)} />;
}

function ItrExportPageInner() {
  const { fail, me } = useApp();
  const yours = PLAN_NAME[(me?.plan ?? "free") as "free" | "basic" | "pro"] ?? "Free";
  const [v, setV] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [loadingFy, setLoadingFy] = useState<number | null>(null);      // the year being laid out, while the last one stays on the page (dimmed)
  const seq = useRef(0);                  // the year picked last is the one shown, whatever order the answers come in
  const picked = useRef<number | null>(null);
  const [getting, setGetting] = useState<Format | null>(null);
  const [open, setOpen] = useState<string | null>("112a");

  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const asked = useAskedFy();             // a link's year ("?fy=2025") is the year it opens on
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

  const words = (v?.summary ?? []).filter((s) => !isFigure(s.value) && s.label !== "Financial year");
  const figs = (v?.summary ?? []).filter((s) => isFigure(s.value));
  return (
    <div className="k-page">
      <PageHeader eyebrow="Money · Tax" title="Your year, laid out for the return"
        lede={<>The figures from your <Link className="link" to="/tax-report">tax report</Link>, <Link className="link" to="/money/tax-tools">tax tools</Link> and <Link className="link" to="/money/us-tax">US stocks</Link>, shaped like the ITR-2 and ITR-3 schedules they cover, to download as a spreadsheet or one PDF for your CA. What the return needs beyond them is listed under the schedules.</>}
        info="Schedule 112A scrip by scrip, Schedule CG, dividends, intraday and F&O turnover, tax paid, foreign income and Schedule FA. Only you can see these figures." infoLabel="What is in the schedules" />
      <Notice label="Not a filed return"><b>Not a filed return.</b> {v?.label_text ?? NOT_FILED} {v?.check ?? CHECK_IT}</Notice>

      <FormGrid label="Choose the year" pair>
        <Field label="Financial year">{(id) => (
          <Select id={id} value={loadingFy ?? v?.fy ?? ""} disabled={!v} onChange={(x) => { load(Number(x)); }}
            options={(v?.years ?? []).map((y) => ({ value: y, label: `${fyLabel(y)} (AY ${y + 1}-${String(y + 2).slice(2)})` }))} />
        )}</Field>
      </FormGrid>

      {v && movedFrom != null && movedFrom !== v.fy && <p className="k-small k-muted" data-testid="itr-moved-year">{movedYearNote(movedFrom, v.fy, v.years[0] ?? v.fy, "figures")}</p>}
      {error && <ErrorState title="Your schedules couldn't be laid out" action={{ label: "Try again", onClick: () => (picked.current != null ? load(picked.current) : setTries((n) => n + 1)) }}>{error}</ErrorState>}
      {!v && !error && <Card><Skeleton label="Laying out your schedules" /></Card>}
      {v && (
        <div className="k-page" aria-busy={loadingFy != null} style={loadingFy != null ? { opacity: 0.5, transition: "opacity .15s" } : undefined}>
          <Card>
            <CardHead title={`Download for ${v.label} (AY ${v.ay})`} />
            {/* the same words as the lock shown while the page loads, on every plan (R6O-013) */}
            {/* the page lock's words (PageLock.lockWords), so the two never read differently (R6O-013, DP2-012) */}
            {/* RC2B-017: the lock is said once (a second "The downloads are on the Pro plan" line stood under the buttons) */}
            {v.locked && <div id="itr-why-off"><PlanNote>Part of this page is on the {v.plan} plan. {lockWords(featureName("itr_export"), v.plan, yours, false)} Below is what each schedule would hold.</PlanNote></div>}
            {/* the three downloads look alike, and when they're off the reason is under them (DP2-011: a dark PDF button beside two
                faint ones, all three off with no word) */}
            <div className="k-downloads">
              {FORMATS.map(([f, label, hint]) => (
                <button key={f} type="button" className="btn outline" disabled={v.locked || !!getting || loadingFy != null} onClick={() => download(f)}
                  aria-describedby={v.locked ? "itr-why-off" : undefined} title={v.locked ? `On the ${v.plan} plan` : undefined}>
                  {v.locked ? <Lock size={16} /> : <Download size={16} />}<span>{getting === f ? "Making it…" : label}<small>{hint}</small></span>
                </button>
              ))}
            </div>
            {/* MO-3c: what is said in words (the year, the return that fits, the audit) is a short list of its own; only figures
                are in the grid of big numbers, so every value in a row sits on one line */}
            {/* RC2B-017: the year is the select above and the title of this card, so it isn't a third "Financial year" here */}
            {words.length > 0 && (
              <dl className="k-dl facts" aria-label="This year's return">
                {words.map((s) => <div key={s.label}><dt>{s.label}</dt><dd>{s.value}</dd></div>)}
              </dl>
            )}
            {/* TABLE-SWEEP: the year's figures are one table, its two answers (the tax and what is payable now) first; they were two tiles over two
                columns of label and amount rows (LIVE1B-028 had eighteen tiles before that) */}
            <FigureTable label="The year's figures" header={`Figure, ${v.label}`} valueHeader="Amount" noteHeader={null}
              rows={[...figs.filter((s) => HEADLINE.test(s.label)), ...figs.filter((s) => !HEADLINE.test(s.label))].map((s) => ({ key: s.label, label: HEADLINE.test(s.label) ? <b>{s.label}</b> : s.label, value: HEADLINE.test(s.label) ? <b>{s.value}</b> : s.value }))} />
          </Card>

          <section className="k-page" aria-label="Schedules">
            {/* LIVE1B-028: the schedules are one card of rows, not nine bars of their own; TABLE-SWEEP: the ones with nothing this year are
                rows of the same list (they were a dot-separated line in a card of their own, R1-058) */}
            {v.tables.length > 0 && (
              <Card label="Schedules">
                <CardHead title="Schedules" />
                <ul className="k-fold-rows" aria-label="Schedules with lines">
                  {v.tables.filter((t) => t.count).map((t) => (
                    <li key={t.key}>
                      <button type="button" className="k-fold" aria-expanded={open === t.key} onClick={() => setOpen(open === t.key ? null : t.key)}>
                        <span className="k-card-title">{t.title}</span>
                        <span className="k-note">{t.count ? `${t.count} line${t.count === 1 ? "" : "s"}` : "nothing this year"}</span>
                      </button>
                      {open === t.key && !v.locked && t.columns && (
                        <>
                          {t.rows && t.rows.length > 0 ? <Schedule t={t} />
                            : <EmptyState title={`Nothing to report in ${v.label}`}>Nothing in this schedule from your files for the year. Upload trades on the <Link className="link" to="/tax-report">tax report</Link> to fill it.</EmptyState>}
                          {!!t.notes?.length && <Notes label={`About ${t.title ?? "this schedule"}`} items={t.notes} />}
                        </>
                      )}
                      {open === t.key && v.locked && <p className="k-small k-muted">The full table is on the {v.plan} plan.</p>}
                    </li>
                  ))}
                </ul>
                {v.tables.some((t) => !t.count) && (
                  <ul className="k-fold-rows" aria-label="Schedules with nothing this year" data-testid="itr-empty">
                    {v.tables.filter((t) => !t.count).map((t) => (
                      <li key={t.key}><div className="k-fold k-fold-static"><span className="k-card-title">{t.title}</span><span className="k-note">nothing this year</span></div></li>
                    ))}
                  </ul>
                )}
                {v.tables.some((t) => !t.count) && <p className="k-note">Upload trades on the <Link className="link" to="/tax-report">tax report</Link> to fill the schedules with nothing this year.</p>}
              </Card>
            )}
          </section>

          {!!v.not_covered?.length && (
            <Card label="Not covered here">
              <CardHead title="Not covered here" info="Parts of the return these files can't fill: they need figures StratLab doesn't have, or the portal works them out." />
              <Notes label="Not covered here" testId="itr-not-covered" items={v.not_covered} />
            </Card>
          )}

          {/* LIVE1B-028: the sources and the assumptions are one fold, not twenty small lines under the figures */}
          <Card label="Where the figures come from" compact>
            <Disclosure summary="Where the figures come from, and the assumptions">
              <ScrollList label="Sources"><Notes label="Sources" items={v.sources} /></ScrollList>
              <h3 className="k-sub">Assumptions</h3>
              <ScrollList label="Assumptions"><Notes label="Assumptions" items={v.assumptions} /></ScrollList>
              <p className="k-note">StratLab doesn't file returns: filing on someone's behalf needs registration as an e-return intermediary with the Income Tax Department. Upload or type these figures into the return yourself, or hand the pack to your CA.</p>
            </Disclosure>
          </Card>
        </div>
      )}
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
