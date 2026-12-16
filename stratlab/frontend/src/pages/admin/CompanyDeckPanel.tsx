import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, ConfirmDialog, DataTable, Field, Select, Skeleton, type Column } from "../../components/kit";
import { CompanyFlagHolds } from "./CompanyFlagHolds";
import { gradeText, servedText, type SwitchGrade } from "./engineCompare";

/* Admin → Library → Company decks (company plan 6.1 and 6.4, app/company_engine/switch.py): which deck a company's download is.
 * v1 is today's deck (the default everywhere); in shadow, readers get today's deck exactly as before while the company engine builds the
 * company's deck behind it and grades it beside today's; v2 serves the best graded version. Each row shows today's grade beside the
 * engine's, the clean streak and the version that would be served. cdeck2b (plan 6.4): with the automatic switch on, a shadow company
 * is served v2 after 3 clean builds in a row (passed at grade A), once every golden company passes; a build that is not clean takes it back.
 * Rollback returns a company, or every company, to today's deck at once. Every change is the owner's and audited. */

export type CompanyRow = {
  region: string; symbol: string; name: string; mode: string; why: string; stored: string | null;
  v1: SwitchGrade | null; v2: SwitchGrade | null; streak: number; need: number; last_ok: boolean | null; last_why: string; at: string | null;
  clean_streak?: number; promoted?: boolean;
  serve: { served?: string; known_issues?: number; urgent?: boolean; would?: boolean; why?: string } | null; urgent: boolean;
};
type Audit = { at: string; by: string; action: string; scope?: string; region?: string; symbol?: string; to?: unknown; reason?: string };
export type CompanySwitches = {
  env: { default: string; companies: Record<string, string> }; all: { mode: string } | null; rollback_all: { by: string; at: string } | null;
  companies: CompanyRow[]; audit: Audit[]; queue: { pending: string[]; this_hour: number; per_hour: number; running: boolean };
  auto?: { on: boolean; n: number; from: string; grade: string; golden_ready: boolean; golden_waiting: string[] };
};

/** cdeck2b: the automatic switch in one line: on or off, the rule, and the golden companies it still waits for. */
export function companyAutoLine(s: CompanySwitches): string {
  const a = s.auto;
  if (!a) return "";
  const rule = `${a.n} clean builds in a row at grade ${a.grade}`;
  if (!a.on) return `Automatic switch to v2: off (${rule} would switch a shadow company).`;
  return `Automatic switch to v2: on, after ${rule}` + (a.golden_ready ? "." : `; waiting for the golden set: ${a.golden_waiting.join(", ")}.`);
}
type IssueRow = { region: string; symbol: string; name: string; mode: string; served: string; why: string; urgent: boolean; known_issues: number; grade: string | null; score: number | null };
type Issues = { companies: IssueRow[]; shadow: IssueRow[] };

const MODES = [{ value: "default", label: "Default" }, { value: "v1", label: "v1 (today's deck)" },
  { value: "shadow", label: "Shadow (today's served, engine graded)" }, { value: "v2", label: "v2 (best graded)" }];
const WHY: Record<string, string> = { rollback_all: "every company rolled back", company: "set here", env_company: "set in the environment",
  all: "set here for every company", env: "the environment's default", default: "the default", promoted: "switched after clean builds" };

export function companyGlobalLine(s: CompanySwitches): string {
  const parts = [`Every company: ${s.all?.mode ?? s.env.default} (${s.all ? "set here" : "the environment's"})`];
  if (s.rollback_all) parts.push(`rolled back by ${s.rollback_all.by || "the owner"}`);
  parts.push(`shadow builds this hour ${s.queue.this_hour} of ${s.queue.per_hour}${s.queue.pending.length ? `, waiting: ${s.queue.pending.join(", ")}` : ""}`);
  return parts.join("; ") + ".";
}

export function CompanyDeckPanel() {
  const { fail, notify } = useApp();
  const [s, setS] = useState<CompanySwitches | null>(null);
  const [issues, setIssues] = useState<Issues | null>(null);
  const [busy, setBusy] = useState(false);
  const [sym, setSym] = useState("");
  const [region, setRegion] = useState("IN");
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
    void send("/admin/company-engine/mode", "PUT", { scope: "company", mode, region: r.region, symbol: r.symbol }, `${r.symbol} set to ${mode}.`);
  const rollback = () => {
    if (!ask) return;
    const body = ask.scope === "all" ? { scope: "all" } : { scope: "company", region: ask.row.region, symbol: ask.row.symbol };
    setAsk(null);
    void send("/admin/company-engine/rollback", "POST", body, ask.scope === "all" ? "Every company is back on today's deck." : "The company is back on today's deck.");
  };
  const cols: Column<CompanyRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => <>{r.name} ({r.symbol}, {r.region}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "m", header: "Served", wrap: true, cell: (r) => `${r.mode} (${WHY[r.why] ?? r.why})${r.serve ? `; ${servedText(r.serve)}` : ""}` },
    { key: "a", header: "Today's deck", cell: (r) => gradeText(r.v1 ?? undefined) },
    { key: "b", header: "Engine's deck", cell: (r) => gradeText(r.v2 ?? undefined) },
    { key: "s", header: "Clean builds", wrap: true, cell: (r) => `${r.clean_streak ?? 0} of ${r.need} (passing ${r.streak})${r.last_why ? `; ${r.last_why}` : ""}` },
    { key: "f", header: "Last findings", wrap: true, cell: (r) => [...(r.v2?.findings ?? []).slice(0, 3).map((f) => `engine ${f.code} ${f.severity}: ${f.message}`),
      ...(r.v1?.findings ?? []).slice(0, 2).map((f) => `today ${f.code} ${f.severity}: ${f.message}`)].join("; ") || "–" },
    { key: "x", header: "", action: true, cell: (r) => (
      <div className="k-row">
        <Select label={`Mode of ${r.symbol}`} small value={r.stored ?? "default"} disabled={busy} onChange={(v) => setMode(r, v)} options={MODES} />
        <button type="button" className="btn quiet sm" disabled={busy || r.mode === "v1"} onClick={() => setAsk({ scope: "company", row: r })}>Roll back</button>
      </div>) },
  ];
  const issueCols: Column<IssueRow>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => <>{r.name} ({r.symbol}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "n", header: "Known issues", numeric: true, cell: (r) => String(r.known_issues) },
    { key: "s", header: "Served", wrap: true, cell: (r) => `${r.mode}: ${servedText({ ...r, would: r.mode === "shadow" })}${r.grade ? `, grade ${r.grade}` : ""}` },
    { key: "w", header: "Why", wrap: true, cell: (r) => r.why || "–" },
  ];
  const auditCols: Column<Audit>[] = [
    { key: "w", header: "When", cell: (a) => a.at.replace("T", " ").replace("+00:00", " UTC") },
    { key: "b", header: "Who", cell: (a) => a.by || "–" },
    { key: "a", header: "What", wrap: true, cell: (a) => `${a.action}${a.symbol ? ` ${a.symbol} (${a.region})` : a.scope === "all" ? " every company" : ""}${a.to !== undefined ? ` to ${String(a.to)}` : ""}` },
    { key: "r", header: "Why", wrap: true, cell: (a) => a.reason || "–" },
  ];
  return (
    <Card label="Company decks" testId="company-decks">
      <CardHead title="Company decks" info="Which deck a company's download is. In shadow, readers get today's deck exactly as before while the company engine builds the company's deck behind it (at most four an hour) and grades it beside today's. v2 serves the best graded version. Roll back returns a company, or every company, to today's deck at once." />
      {!s ? <Skeleton label="Reading the company decks' switches" lines={3} /> : (
        <>
          <p className="k-small" data-testid="company-decks-global">{companyGlobalLine(s)}</p>
          {s.auto && (
            <div className="k-toolbar">
              <p className="k-small" data-testid="company-decks-auto">{companyAutoLine(s)}</p>
              <button type="button" className="btn quiet sm" disabled={busy}
                onClick={() => void send("/admin/company-engine/auto", "PUT", { on: !s.auto!.on, n: s.auto!.n }, s.auto!.on ? "The automatic switch is off." : "The automatic switch is on.")}>
                {s.auto.on ? "Turn the automatic switch off" : "Turn the automatic switch on"}</button>
            </div>)}
          <div className="k-toolbar">
            <Select label="Every company" value={s.all?.mode ?? "default"} disabled={busy} options={MODES}
              onChange={(v) => void send("/admin/company-engine/mode", "PUT", { scope: "all", mode: v }, `Every company set to ${v}.`)} />
            {s.rollback_all
              ? <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void send("/admin/company-engine/rollback", "DELETE", undefined, "The rollback is lifted.")}>Lift the rollback</button>
              : <button type="button" className="btn quiet sm danger" disabled={busy} onClick={() => setAsk({ scope: "all" })} data-testid="company-decks-rollback-all">Roll back every company</button>}
          </div>
          <div className="k-toolbar">
            <Select label="Market" value={region} onChange={setRegion} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />
            <Field label="Symbol" value={sym} onChange={(e) => setSym(e.target.value.toUpperCase())} placeholder="TCS" />
            <button type="button" className="btn quiet sm" disabled={!sym.trim() || busy} onClick={() => { setMode({ region, symbol: sym.trim() }, "shadow"); setSym(""); }}>Shadow it</button>
          </div>
          {issues && issues.companies.length > 0 && <DataTable label="Served with known issues, worst first" columns={issueCols} rows={issues.companies} rowKey={(r) => `${r.region}:${r.symbol}`} stack />}
          {issues && issues.shadow.length > 0 && <DataTable label="In shadow: would be served with known issues" columns={issueCols} rows={issues.shadow} rowKey={(r) => `s:${r.region}:${r.symbol}`} stack />}
          {s.companies.length > 0 && <DataTable label="Companies and their decks" columns={cols} rows={s.companies} rowKey={(r) => `${r.region}:${r.symbol}`} stack />}
          {s.audit.length > 0 && <DataTable label="Changes, newest first" columns={auditCols} rows={s.audit.slice(0, 15)} rowKey={(a, i) => `${a.at}-${i}`} />}
          <CompanyFlagHolds />
        </>
      )}
      {ask && (
        <ConfirmDialog title={ask.scope === "all" ? "Roll every company back to today's deck?" : `Roll ${ask.row.symbol} back to today's deck?`} confirmLabel="Roll back"
          onConfirm={rollback} onClose={() => setAsk(null)} busy={busy}>
          {ask.scope === "all" ? "Every company's download is today's deck at once, whatever else is set. Lift the rollback here when you're ready." : "The company's download is today's deck at once."}
        </ConfirmDialog>
      )}
    </Card>
  );
}
