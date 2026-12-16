import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, ConfirmDialog, DataTable, Select, Skeleton, type Column } from "../../components/kit";
import { globalLine, gradeText, servedText, whyText, type KnownIssueRow, type KnownIssues, type SwitchAudit, type SwitchRow, type Switches } from "./engineCompare";

/* Admin → Library → Engine switch-over (theme engine release 3, app/theme_engine/switch.py): which engine serves each theme, v1's grade
 * (its deck reviewed) beside v2's (the whole gate), the streak of passing builds towards v2, and the owner's switches: a theme's mode, the
 * mode for every theme, automatic promotion (off until turned on here) and one-click rollback, for a theme or for all. Every change is
 * the owner's and audited (the log below). The default stays v1 everywhere: nothing changes for readers until a switch here is used. */

type ThemeRef = { id: string; label: string; q: string; region: string };
const MODES = [
  { value: "default", label: "Default" }, { value: "v1", label: "v1" }, { value: "shadow", label: "Shadow (v1 served, v2 graded)" },
  { value: "v2data", label: "v2 figures" }, { value: "v2", label: "v2" },
];

export function EngineSwitchPanel({ themes }: { themes: ThemeRef[] }) {
  const { fail, notify } = useApp();
  const [s, setS] = useState<Switches | null>(null);
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState("");
  const [ask, setAsk] = useState<null | { scope: "all" } | { scope: "theme"; row: SwitchRow }>(null);
  const [issues, setIssues] = useState<KnownIssues | null>(null);
  const load = useCallback(async () => {
    try { setS(await api<Switches>("/admin/theme-engine/modes")); } catch (e) { fail(e); }
    // serve170: the themes served with known issues, worst first (a read that fails leaves the list out, never the panel)
    try { setIssues(await api<KnownIssues>("/admin/theme-engine/known-issues")); } catch { setIssues(null); }
  }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const send = async (path: string, method: "PUT" | "POST" | "DELETE", body: unknown, done: string) => {
    setBusy(true);
    try { await api(path, { method, body }); notify(done); await load(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const setMode = (r: SwitchRow | ThemeRef, mode: string) => {
    const who = "theme_id" in r ? { region: r.region, theme_id: r.theme_id } : { region: r.region, q: r.q };
    void send("/admin/theme-engine/mode", "PUT", { scope: "theme", mode, ...who }, `Mode set to ${mode}.`);
  };
  const rollback = () => {
    if (!ask) return;
    const body = ask.scope === "all" ? { scope: "all" } : { scope: "theme", region: ask.row.region, theme_id: ask.row.theme_id };
    setAsk(null);
    void send("/admin/theme-engine/rollback", "POST", body, ask.scope === "all" ? "Every theme is back on v1." : "The theme is back on v1.");
  };
  const cols: Column<SwitchRow>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => <>{r.theme} ({r.region}){r.promoted && <> <Badge tone="ok" dot={false}>Promoted</Badge></>}{r.held && <> <Badge tone="warn" dot={false}>Held on v1</Badge></>}{r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "m", header: "Served", wrap: true, cell: (r) => `${r.mode} (${whyText(r.why)})${r.serve ? `; ${servedText(r.serve)}` : ""}` },
    { key: "a", header: "v1 grade", cell: (r) => gradeText(r.v1) },
    { key: "b", header: "v2 grade", cell: (r) => gradeText(r.v2) },
    { key: "s", header: "Towards v2", wrap: true, cell: (r) => `${r.streak} of ${r.need}${r.strict ? ", industry layers only" : ""}${r.last_why ? `; ${r.last_why}` : ""}` },
    { key: "f", header: "Last findings", wrap: true, cell: (r) => [...(r.v2?.findings ?? []).slice(0, 3).map((f) => `v2 ${f.code} ${f.severity}: ${f.message}`),
      ...(r.v1?.findings ?? []).slice(0, 2).map((f) => `v1 ${f.code} ${f.severity}: ${f.message}`)].join("; ") || "–" },
    { key: "x", header: "", action: true, cell: (r) => (
      <div className="k-row">
        <Select label={`Mode of ${r.theme}`} small value={r.stored ?? "default"} disabled={busy} onChange={(v) => setMode(r, v)} options={MODES} />
        <button type="button" className="btn quiet sm" disabled={busy || r.mode === "v1"} onClick={() => setAsk({ scope: "theme", row: r })}>Roll back</button>
      </div>) },
  ];
  const auditCols: Column<SwitchAudit>[] = [
    { key: "w", header: "When", cell: (a) => a.at.replace("T", " ").replace("+00:00", " UTC") },
    { key: "b", header: "Who", cell: (a) => a.by || "–" },
    { key: "a", header: "What", wrap: true, cell: (a) => `${a.action}${a.theme_id ? ` ${a.theme_id} (${a.region})` : a.scope === "all" ? " every theme" : ""}${a.to !== undefined ? ` to ${typeof a.to === "string" ? a.to : JSON.stringify(a.to)}` : ""}` },
    { key: "r", header: "Why", wrap: true, cell: (a) => a.reason || "–" },
  ];
  const issueCols: Column<KnownIssueRow>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => <>{r.theme} ({r.region}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "n", header: "Known issues", numeric: true, cell: (r) => String(r.known_issues) },
    { key: "s", header: "Served", wrap: true, cell: (r) => `${r.mode}: ${servedText({ ...r, would: r.mode === "shadow" })}${r.grade ? `, grade ${r.grade}` : ""}${r.score != null ? ` (${r.score})` : ""}` },
    { key: "w", header: "Why", wrap: true, cell: (r) => r.why || "–" },
  ];
  const known = new Set((s?.themes ?? []).map((r) => `${r.region}:${r.theme}`));
  const rest = themes.filter((t) => !known.has(`${t.region}:${t.label}`));
  return (
    <Card label="Engine switch-over" testId="engine-switch">
      <CardHead title="Engine switch-over" info="Which engine serves each theme. In shadow, readers get v1 exactly as before while the engine builds the theme behind the page and grades it against v1's deck. A theme in shadow is served v2 only when automatic promotion is on and its last builds each graded B or better and at least v1's grade. Roll back returns a theme, or every theme, to v1 at once." />
      {!s ? <Skeleton label="Reading the switches" lines={3} /> : (
        <>
          <p className="k-small" data-testid="engine-switch-global">{globalLine(s)}</p>
          <div className="k-toolbar">
            <Select label="Every theme" value={s.all?.mode ?? "default"} disabled={busy} options={MODES}
              onChange={(v) => void send("/admin/theme-engine/mode", "PUT", { scope: "all", mode: v }, `Every theme set to ${v}.`)} />
            <Select label="Automatic promotion" value={s.auto.on ? String(s.auto.n) : "off"} disabled={busy}
              options={[{ value: "off", label: "Off" }, ...[2, 3, 5, 7].map((n) => ({ value: String(n), label: `On, after ${n} passing builds` }))]}
              onChange={(v) => void send("/admin/theme-engine/auto", "PUT", v === "off" ? { on: false, n: s.auto.n } : { on: true, n: Number(v) }, v === "off" ? "Automatic promotion is off." : "Automatic promotion is on.")} />
            {s.rollback_all
              ? <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void send("/admin/theme-engine/rollback", "DELETE", undefined, "The rollback is lifted.")}>Lift the rollback</button>
              : <button type="button" className="btn quiet sm danger" disabled={busy} onClick={() => setAsk({ scope: "all" })} data-testid="engine-switch-rollback-all">Roll back every theme</button>}
          </div>
          {issues && issues.themes.length > 0 && <DataTable label="Served with known issues, worst first" columns={issueCols} rows={issues.themes} rowKey={(r) => `${r.region}:${r.theme_id}`} stack />}
          {issues && issues.shadow.length > 0 && <DataTable label="In shadow: would be served with known issues" columns={issueCols} rows={issues.shadow} rowKey={(r) => `s:${r.region}:${r.theme_id}`} stack />}
          {s.themes.length > 0 && <DataTable label="Themes and their engines" columns={cols} rows={s.themes} rowKey={(r) => `${r.region}:${r.theme_id}`} stack />}
          {rest.length > 0 && (
            <div className="k-toolbar">
              <Select label="Put a theme in shadow" value={pick} onChange={setPick} options={[{ value: "", label: "Choose a theme" }, ...rest.map((t) => ({ value: t.id, label: `${t.label} (${t.region})` }))]} />
              <button type="button" className="btn quiet sm" disabled={!pick || busy} onClick={() => { const t = rest.find((x) => x.id === pick); if (t) setMode(t, "shadow"); setPick(""); }}>Shadow it</button>
            </div>
          )}
          {s.audit.length > 0 && <DataTable label="Changes, newest first" columns={auditCols} rows={s.audit.slice(0, 15)} rowKey={(a, i) => `${a.at}-${i}`} />}
        </>
      )}
      {ask && (
        <ConfirmDialog title={ask.scope === "all" ? "Roll every theme back to v1?" : `Roll ${ask.row.theme} back to v1?`} confirmLabel="Roll back"
          onConfirm={rollback} onClose={() => setAsk(null)} busy={busy}>
          {ask.scope === "all" ? "Every theme is served by v1 at once, whatever else is set, and every streak towards v2 starts again. Lift the rollback here when you're ready." : "The theme is served by v1 at once and its streak towards v2 starts again."}
        </ConfirmDialog>
      )}
    </Card>
  );
}
