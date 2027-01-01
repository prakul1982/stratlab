import { useLayoutEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { useViewState } from "../lib/viewState";
import { download as saveFile } from "../lib/share";
import { cellText, downloadPath, periodWindow, wholeOnly, yearLabel, type Region, type StatementRow, type Statements } from "../lib/companyTables";
import { perWord, perWords } from "../lib/halfYears";
import { CsvIcon, DataTable, PlanNote, Skeleton, usePhone, type Column } from "./kit";
import { BehindPart, ColumnPick, PartTabs, partProps, shownColumns } from "./viz";
import "./companyTables.css";

/* Financial statements (lane c-f2): profit and loss, balance sheet, cash flow and ratios by year (as many as are stored, up to 12) and the
 * last 12 quarters, standalone and consolidated where both are kept (the picture above it picks which). A figure a period doesn't have is "–",
 * never filled in. Free: the latest 3 years of profit and loss; Basic: everything; Pro: Excel and CSV. */

const BASIS: Record<string, string> = { consolidated: "Consolidated", standalone: "Standalone" };
const VIEW = { stmt: "pl", scols: "" };
/** The tabs on a phone, so all five stay in view. */
const SHORT: Record<string, string> = { pl: "Profit", balance: "Balance", cashflow: "Cash" };

/** A table of periods: one line a figure, one column a year or a quarter, the newest last. */
export const periodColumns = (cols: string[], region: Region, quarters: boolean, months?: number): Column<StatementRow>[] => [
  { key: "label", header: quarters ? (months === 6 ? "Half-year" : "Quarter") : "Year", rowHeader: true, wrap: true,
    // LIVE12B-017 (owner pattern 9): a star with its note under the table, never a "·" left at the label's end with its meaning out of sight
    cell: (r) => <>{r.label}{r.worked && <span className="ct-worked">, worked out</span>}</> },
  ...cols.map((c, i): Column<StatementRow> => ({ key: `c${i}`, header: quarters ? c : yearLabel(c, region), numeric: true,
    cell: (r) => cellText(r.values[i], r.kind, region, r.kind === "pct" && wholeOnly(r.values)), csvHeader: c, csv: (r) => r.values[i] ?? "" })),
];
/** It on the page: every period on a computer, the few that fit on a phone with Earlier and Later. `at`: what is shown, so another statement starts at its newest period again. */
export function PeriodTable({ label, rows, columns: kept, at, view }: { label: string; rows: StatementRow[]; columns: Column<StatementRow>[]; at: string; view?: string }) {
  // LIVE11B: on a phone, three periods at a time (the newest first), stepped with Earlier / Later, so the table fits the card instead of
  // scrolling 1,164px sideways in a 322px card
  const phone = usePhone();
  // LIVE12B-017: three periods were 402 px in a 322 px card at 390, so the first of them (FY24, named in "FY24 to FY26") was out of view
  // sideways: a window that doesn't fit drops a period (to two at the least) until it does, and the label names the periods in view
  const PHONE_PERIODS = 3;
  // (30 Dec: kept with the statement it was measured on. It was put back to three after the drop, in one go, so a statement opened from the tabs kept a year under its row names)
  const [fit, setFit] = useState({ at, back: 0, per: PHONE_PERIODS }), { back, per } = fit.at === at ? fit : { back: 0, per: PHONE_PERIODS };
  const setBack = (to: number) => setFit({ at, back: to, per });
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const wrap = box.current?.querySelector<HTMLElement>(".k-tbl-wrap");
    if (phone && wrap && per > 2 && wrap.scrollWidth > wrap.clientWidth + 1) setFit({ at, back, per: per - 1 });
  });

  const periods = kept.slice(1), win = periodWindow(periods.length, phone ? per : periods.length, back), inView = [kept[0], ...periods.slice(win.from, win.to)];
  const nameAt = (i: number) => (typeof periods[i]?.header === "string" ? (periods[i].header as string) : "");
  return (
    <>
      {phone && periods.length > win.to - win.from && (
        <div className="k-row ct-window" data-testid="ct-window">
          <button type="button" className="btn quiet sm" disabled={!win.earlier} onClick={() => setBack(back + 1)}>Earlier</button>
          <span className="k-small">{nameAt(win.from)} to {nameAt(win.to - 1)}</span>
          <button type="button" className="btn quiet sm" disabled={!win.later} onClick={() => setBack(Math.max(0, back - 1))}>Later</button>
        </div>
      )}
      <div className="ct-statement" data-view={view} ref={box}>
        <DataTable label={label} rows={rows} rowKey={(r) => r.label} columns={inView} stack={false} scrollEnd />
      </div>
    </>);
}

export function StatementsCard({ region, symbol, v }: { region: Region; symbol: string; /** as the picture above it read them */ v: Statements | null }) {
  const { fail } = useApp();
  const { view: picked, set, reset, changed } = useViewState("company-statements", VIEW);
  const view = picked.stmt;
  const [getting, setGetting] = useState<string | null>(null);
  const file = async (what: "statements.xlsx" | "statements.csv") => {
    setGetting(what);
    try {
      const r = await api<Response>(downloadPath(region, symbol, what, v?.basis), { raw: true });
      saveFile(await r.blob(), `stratlab-${symbol}-statements-${v?.basis ?? "consolidated"}.${what.split(".")[1]}`);
    } catch (e) { fail(e); } finally { setGetting(null); }
  };

  if (!v) return <Skeleton label="Reading the statements" lines={6} />;
  if (!v.sections.length) return <p className="k-small k-muted">No statements are stored for this company yet.</p>;

  const options = [...v.sections.map((s) => ({ value: s.key, label: s.key === "pl" ? "Profit and loss" : s.title })),
    ...(v.quarters ? [{ value: "quarters", label: perWords(v.quarters) }] : [])];
  const shown = options.some((o) => o.value === view) ? view : "pl";
  const quarters = shown === "quarters" && v.quarters;
  const cols = quarters ? v.quarters!.cols : v.cols;
  const rows: StatementRow[] = quarters ? v.quarters!.rows : (v.sections.find((s) => s.key === shown)?.rows ?? []);
  const columns = periodColumns(cols, region, !!quarters, v.quarters?.months), what = quarters ? perWord(v.quarters) : region === "IN" ? "financial year" : "fiscal year";
  return (
    <BehindPart label="Financial statements" tools={<>
        <ColumnPick all={columns} value={picked.scols} onChange={(x) => set({ scols: x })} />
        {v.can_export && <>
          <button type="button" className="btn quiet sm" disabled={!!getting} onClick={() => void file("statements.xlsx")}>{getting === "statements.xlsx" ? "Preparing…" : "Excel"}</button>
          <CsvIcon says={getting === "statements.csv" ? "Preparing the CSV" : "Download CSV: every statement"} title="Every statement as a CSV file, to open in a spreadsheet" busy={!!getting} onClick={() => void file("statements.csv")} />
        </>}
        {changed > 0 && <button type="button" className="viz-reset" onClick={() => reset()}>Reset</button>}
      </>}>
      <p className="k-small k-muted">{BASIS[v.basis] ?? v.basis} figures in {v.unit}, by {what}{v.full ? `; ${v.years_stored} year${v.years_stored === 1 ? "" : "s"} stored` : ""}.{v.basis_note ? ` ${v.basis_note}` : ""}</p>
      {options.length > 1 && <PartTabs id="co-stmt" label="Statement" value={shown} onChange={(x) => set({ stmt: x, scols: "" })} items={options.map((o) => ({ ...o, short: SHORT[o.value] ?? o.label }))} />}
      <div {...partProps("co-stmt", shown)}><PeriodTable label={`${v.name}: ${options.find((o) => o.value === shown)?.label ?? ""}`} rows={rows} columns={shownColumns(columns, picked.scols)} view={shown} at={`${view}|${v.basis}|${symbol}`} /></div>
      {rows.some((r) => r.worked) && <p className="k-note" data-testid="ct-worked-note">Worked out: from two figures of the same period, not a figure the company reports.</p>}
      {(quarters || shown === "pl") && v.profit_note && <p className="k-note" data-testid="ct-profit-note">{v.profit_note}</p>}
      {/* how the earnings per share and the revenue are counted, and where the quarters are not their year (Release 264) */}
      {(quarters || shown === "pl") && v.said?.map((n) => <p key={n} className="k-note" data-testid="ct-said">{n}</p>)}
      {/* the "–" note only under a table that has one */}
      {rows.some((r) => r.values.some((x) => x == null)) && v.notes.map((n) => <p key={n} className="k-note">{n}</p>)}
      {/* how the rows are counted, said here since the row that holds the table has no (i) */}
      <p className="k-note">The company's reported figures by financial year and by {perWord(v.quarters)}, as filed.</p>
      {v.locked && <PlanNote plan={v.locked.plan}>{v.locked.message}</PlanNote>}
      {v.export_locked && <p className="k-note">{v.export_locked.message}</p>}
    </BehindPart>
  );
}
