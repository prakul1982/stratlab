import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ago, dateOnly, monthLong, safeHref } from "../../lib/format";
import { Card, CardHead, DataTable, Disclosure, ErrorState, Light, Skeleton, type Column } from "../../components/kit";
import { houseRows, unusedSheets, type FundsStatus, type HouseRow, type UnusedSheet } from "./funds";

const COLS: Column<HouseRow>[] = [
  { key: "h", header: "Fund house", rowHeader: true, wrap: true, cell: (r) => <a className="link" href={safeHref(r.page)} target="_blank" rel="noopener noreferrer">{r.name}<span className="sr-only"> (its portfolio page, in a new tab)</span></a> },
  { key: "m", header: "Months kept", wrap: true, sortValue: (r) => r.months[0]?.month ?? "", cell: (r) => (r.months.length ? r.months.map((m) => monthLong(m.month)).join(", ") : "None yet") },
  { key: "f", header: "Funds read", numeric: true, sortValue: (r) => r.months[0]?.funds ?? null, cell: (r) => r.months[0]?.funds.toLocaleString("en-IN") ?? "–" },
  { key: "u", header: "Sheets not used", numeric: true, sortValue: (r) => r.months[0]?.unused ?? null, cell: (r) => r.months[0]?.unused.toLocaleString("en-IN") ?? "–" },
  { key: "s", header: "Status", wrap: true, sortValue: (r) => r.state, cell: (r) => (
    <span className="k-stack"><Light state={r.state} word={r.word} />
      <span className="k-note k-muted adm-break">{r.error ?? (r.looked ? `Looked at ${ago(r.looked)}` : "Read when someone opens a fund page")}</span></span>) },
];
const SHEETS: Column<UnusedSheet>[] = [
  { key: "h", header: "Fund house", cell: (r) => r.house },
  { key: "m", header: "Month", cell: (r) => monthLong(r.month), sortValue: (r) => r.month },
  { key: "t", header: "Sheet", rowHeader: true, wrap: true, cell: (r) => <span className="adm-break">{r.sheet}</span> },
  { key: "w", header: "Why it isn't used", wrap: true, cell: (r) => <span className="adm-break">{r.why}</span> },
];

/** Admin → Data → Fund houses (admin209; backend app/mf_portfolio.py, GET /admin/funds): each house's monthly portfolios:
 * the months kept, the funds read in the newest, the sheets not used and why, and what went wrong; with AMFI's own two lists. */
export function FundHousesPanel() {
  const { fail, notify } = useApp();
  const [v, setV] = useState<FundsStatus | null>(null);
  const [bad, setBad] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setV(await api<FundsStatus>("/admin/funds")); setBad(false); } catch { setBad(true); } }, []);
  useEffect(() => { void load(); }, [load]);
  const running = !!v && (v.portfolios.running || !!v.schemes.running);
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(() => void load(), 10_000);
    return () => window.clearInterval(t);
  }, [running, load]);
  const read = async () => {
    setBusy(true);
    try { await api("/admin/funds/read", { method: "POST" }); notify("Reading AMFI's lists and every house's page now. This takes a few minutes."); await load(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const rows = v ? houseRows(v) : [], sheets = v ? unusedSheets(v) : [];
  return (
    <Card label="Mutual fund houses" testId="fund-houses">
      <CardHead title="Mutual fund houses" info="Each house publishes what its funds hold once a month, in its own layout. StratLab reads the houses listed here, matches each sheet to a fund in AMFI's lists and keeps the newest months, so a fund page and a company page can show what was added or cut. A sheet that can't be read or matched is left out, never guessed."
        actions={<button type="button" className="btn quiet sm" disabled={busy || running} onClick={() => void read()}>{running ? "Reading…" : "Read them now"}</button>} />
      {!v ? (bad ? <ErrorState title="The fund houses couldn't be read" action={{ label: "Try again", onClick: () => void load() }} /> : <Skeleton label="Reading the fund houses" lines={4} />) : <>
        <p className="k-small" data-testid="fund-lists">
          AMFI's lists: {v.schemes.funds_in_table ? `${v.schemes.funds_in_table.toLocaleString("en-IN")} funds in its performance table${v.schemes.report ? ` of ${dateOnly(v.schemes.report)}` : ""}` : "its performance table isn't read yet"}
          {", "}{v.schemes.schemes_in_list ? `${v.schemes.schemes_in_list.toLocaleString("en-IN")} schemes in its scheme list` : "its scheme list isn't read yet"}.
          {(v.schemes.perf_error || v.schemes.master_error) && <span className="k-down"> Last problem: {v.schemes.perf_error ?? v.schemes.master_error}</span>}
        </p>
        <DataTable label="Fund houses" rows={rows} rowKey={(r) => r.id} columns={COLS} stack />
        {sheets.length > 0 && (
          <Disclosure summary={`Sheets not used in the months kept (${sheets.length})`} testId="fund-sheets">
            <DataTable label="Sheets not used" rows={sheets} rowKey={(r, i) => `${r.house}-${r.month}-${i}`} columns={SHEETS} stack />
          </Disclosure>
        )}
      </>}
    </Card>
  );
}
