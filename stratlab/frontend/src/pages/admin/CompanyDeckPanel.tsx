import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDateTime, IST } from "../../lib/format";
import { Badge, ConfirmDialog, DataTable, Select, type Column } from "../../components/kit";
import { CompanyFlagHolds } from "./CompanyFlagHolds";
import { ServedTag, Serving } from "./Serving";
import { MODES, auditText, findingsText, gradeText, modeText, servedText, shownMode, type SwitchGrade } from "./engines";

/* Admin → Decks and library → Company decks (company plan 6.1 and 6.4, app/company_engine/switch.py): how a company's download is served.
 * int198 (rm199 retired v1, the old deck, and shadow): the modes are "v2", said as Newest (the company engine's build, the default everywhere) and
 * "last_good" (the last passing build only: nothing is built or read). Each row shows the engine's grade, the clean streak and the
 * version served. Rollback serves a company, or every company, its last passing build only at once. Every change is the owner's and
 * audited. admin209: the automatic switch is gone (rm199 left it nothing to switch). */

export type CompanyRow = {
  region: string; symbol: string; name: string; mode: string; why: string; stored: string | null;
  v2: SwitchGrade | null; streak: number; last_ok: boolean | null; last_why: string; at: string | null;
  clean_streak?: number;
  serve: { served?: string; known_issues?: number; urgent?: boolean; would?: boolean; why?: string } | null; urgent: boolean;
};
type Audit = { at: string; by: string; action: string; scope?: string; region?: string; symbol?: string; to?: unknown; reason?: string };
export type CompanySwitches = {
  env: { default: string; companies: Record<string, string> }; all: { mode: string } | null; rollback_all: { by: string; at: string } | null;
  companies: CompanyRow[]; audit: Audit[];
};

type IssueRow = { region: string; symbol: string; name: string; mode: string; served: string; why: string; urgent: boolean; known_issues: number; grade: string | null; score: number | null };
type Issues = { companies: IssueRow[] };

const WHY: Record<string, string> = { rollback_all: "every company rolled back", company: "set here", env_company: "the server's setting for this company",
  all: "set here for every company", env: "the server's setting", default: "the default" };

export function companyGlobalLine(s: CompanySwitches): string {
  const parts = [`Every company: ${modeText(s.all?.mode ?? s.env.default)} (${s.all ? "set here" : "the server's setting"})`];
  if (s.rollback_all) parts.push(`rolled back by ${s.rollback_all.by || "the owner"}`);
  return parts.join("; ") + ".";
}

export function CompanyDeckPanel() {
  const { fail, notify } = useApp();
  const [s, setS] = useState<CompanySwitches | null>(null);
  const [issues, setIssues] = useState<Issues | null>(null);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<null | { scope: "all" } | { scope: "company"; row: CompanyRow }>(null);
  const load = useCallback(async () => {
    try { setS(await api<CompanySwitches>("/admin/company-engine/modes")); } catch (e) { fail(e); }
    try { setIssues(await api<Issues>("/admin/company-engine/known-issues")); } catch { setIssues(null); }
  }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const send = async (path: string, method: "PUT" | "POST" | "DELETE", body: unknown, done: string) => {
    setBusy(true);
    try { await api(path, { method, body }); notify(done); await load(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const setMode = (r: { region: string; symbol: string }, mode: string) =>
    void send("/admin/company-engine/mode", "PUT", { scope: "company", mode, region: r.region, symbol: r.symbol }, `${r.symbol} set to ${modeText(mode)}.`);
  const rollback = () => {
    if (!ask) return;
    const body = ask.scope === "all" ? { scope: "all" } : { scope: "company", region: ask.row.region, symbol: ask.row.symbol };
    setAsk(null);
    void send("/admin/company-engine/rollback", "POST", body, ask.scope === "all" ? "Every company is served its last passing build only." : "The company is served its last passing build only.");
  };
  const cols: Column<CompanyRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => <>{r.name} ({r.symbol}, {r.region}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    // int198 fix (ui-lint R27/R29 at 1280px on CI's fonts): the grade rides in the Served cell, so the actions column stays in view
    { key: "m", header: "Served, grade", wrap: true, cell: (r) => <span className="k-stack k-tight"><ServedTag serve={r.serve} mode={r.mode} /><span className="k-note">{[r.why === "default" && r.serve ? "" : `${modeText(r.mode)} (${WHY[r.why] ?? r.why})`, r.serve ? servedText(r.serve) : "", `grade ${gradeText(r.v2 ?? undefined)}`].filter(Boolean).join("; ")}</span></span> },
    // admin209: no "of N" any more (the automatic switch it counted towards is gone); grade A in a row, and passing (B or better) in a row
    { key: "s", header: "Builds in a row", wrap: true, cell: (r) => `${r.clean_streak ?? 0} at grade A, ${r.streak} passing${r.last_why ? `; ${r.last_why}` : ""}` },
    { key: "f", header: "Last findings", wrap: true, cell: (r) => findingsText(r.v2 ?? undefined) },
    { key: "x", header: "", action: true, cell: (r) => (
      <div className="k-stack tight">
        <Select label={`Mode of ${r.symbol}`} small value={shownMode(r.stored)} disabled={busy} onChange={(v) => setMode(r, v)} options={MODES} />
        <button type="button" className="btn quiet sm" disabled={busy || r.mode === "last_good"} onClick={() => setAsk({ scope: "company", row: r })}>Roll back</button>
      </div>) },
  ];
  const issueCols: Column<IssueRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => <>{r.name} ({r.symbol}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "n", header: "Known issues", numeric: true, cell: (r) => String(r.known_issues) },
    { key: "s", header: "Served", wrap: true, cell: (r) => `${modeText(r.mode)}: ${servedText(r)}${r.grade ? `, grade ${r.grade}` : ""}` },
    { key: "w", header: "Why", wrap: true, cell: (r) => r.why || "–" },
  ];
  const auditCols: Column<Audit>[] = [
    // admin209: in India time, as the rest of Admin (DJ-035), not the stored UTC text
    { key: "w", header: "When", sortValue: (a) => a.at, cell: (a) => fmtDateTime(a.at, { tz: IST, zone: true }) },
    { key: "b", header: "Who", cell: (a) => a.by || "–" },
    { key: "a", header: "What", wrap: true, cell: (a) => auditText(a) },
    { key: "r", header: "Why", wrap: true, cell: (a) => a.reason || "–" },
  ];
  return (
    <>
      <Serving one="company" many="companies" title="Company decks" list="Every company" testId="company-decks" lineTestId="company-decks-global" ready={!!s} waiting="Reading the company decks' switches"
        info="How a company's full analysis is served: its page, its PDF, PowerPoint and Excel files. A comparison of two to four companies is drawn from the same builds, so what is set here holds there too. Newest serves the company engine's build (one with a serious problem gives way to the last passing one); Last good serves only the last build that passed its checks and builds nothing new. Roll back serves a company, or every company, its last passing build only at once; a company with none answers that it is not ready."
        line={s ? companyGlobalLine(s) : ""} rows={s?.companies ?? []} nameOf={(r) => `${r.name} ${r.symbol}`} table={(rows) => <DataTable label="Companies and their decks" columns={cols} rows={rows} rowKey={(r) => `${r.region}:${r.symbol}`} stack />}
        all={s && <div className="k-toolbar">
          <Select label="Every company" value={shownMode(s.all?.mode)} disabled={busy} options={MODES}
            onChange={(v) => void send("/admin/company-engine/mode", "PUT", { scope: "all", mode: v }, `Every company set to ${modeText(v)}.`)} />
          {s.rollback_all
            ? <button type="button" className="btn outline sm" disabled={busy} onClick={() => void send("/admin/company-engine/rollback", "DELETE", undefined, "The rollback is lifted.")}>Lift the rollback</button>
            : <button type="button" className="btn outline sm danger" disabled={busy} onClick={() => setAsk({ scope: "all" })} data-testid="company-decks-rollback-all">Roll back every company</button>}
        </div>}
        issues={issues && { worst: issues.companies, table: <DataTable label="Served with known issues, worst first" columns={issueCols} rows={issues.companies} rowKey={(r) => `${r.region}:${r.symbol}`} stack /> }}
        changes={{ n: Math.min(15, s?.audit.length ?? 0), table: <DataTable label="Changes, newest first" columns={auditCols} rows={(s?.audit ?? []).slice(0, 15)} rowKey={(a, i) => `${a.at}-${i}`} stack /> }}
        more={[{ id: "serving-holds", icon: "flag", tint: "gold", name: "Checks of the filings on hold", what: "Hold one with a reason, or lift it", body: () => <CompanyFlagHolds /> }]} />
      {ask && (
        <ConfirmDialog title={ask.scope === "all" ? "Serve every company its last passing build only?" : `Serve ${ask.row.symbol} its last passing build only?`} confirmLabel="Roll back"
          onConfirm={rollback} onClose={() => setAsk(null)} busy={busy}>
          {ask.scope === "all" ? "Every company's download is its last passing build at once, whatever else is set, and nothing new is built; a company with none answers that it is not ready. Lift the rollback here when you're ready." : "The company's download is its last passing build at once and nothing new is built for it; with none, it answers that it is not ready."}
        </ConfirmDialog>
      )}
    </>
  );
}
