import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, ConfirmDialog, DataTable, Select, Skeleton, type Column } from "../../components/kit";
import { globalLine, gradeText, servedText, whyText, type KnownIssueRow, type KnownIssues, type SwitchAudit, type SwitchRow, type Switches } from "./engineCompare";

/* Admin → Library → Engine switch-over (theme engine release 3, app/theme_engine/switch.py): how each theme is served and the engine's
 * grade (the whole gate), and the owner's switches: a theme's mode, the mode for every theme and one-click rollback, for a theme or for
 * all. int198 (rm199 retired v1, shadow and v2 figures): the modes are "v2" (the engine's build, the default everywhere) and "last_good"
 * (the last passing build only: nothing is built or read); a rollback serves the last passing build only. Every change is the owner's
 * and audited (the log below). */

type ThemeRef = { id: string; label: string; q: string; region: string };
const MODES = [{ value: "v2", label: "v2" }, { value: "last_good", label: "Last passing build only" }];
/** int198: the menu's value for a stored mode (nothing stored, or a retired one the backend reads as v2, shows v2). */
const shown = (m: string | null | undefined) => (m === "last_good" ? "last_good" : "v2");

// int198: `themes` fed the retired "Put a theme in shadow" menu; a theme gets its row here once the engine has built it
export function EngineSwitchPanel(_props: { themes: ThemeRef[] }) {
  const { fail, notify } = useApp();
  const [s, setS] = useState<Switches | null>(null);
  const [busy, setBusy] = useState(false);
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
  const setMode = (r: SwitchRow, mode: string) =>
    void send("/admin/theme-engine/mode", "PUT", { scope: "theme", mode, region: r.region, theme_id: r.theme_id }, `Mode set to ${mode}.`);
  const rollback = () => {
    if (!ask) return;
    const body = ask.scope === "all" ? { scope: "all" } : { scope: "theme", region: ask.row.region, theme_id: ask.row.theme_id };
    setAsk(null);
    void send("/admin/theme-engine/rollback", "POST", body, ask.scope === "all" ? "Every theme is served its last passing build only." : "The theme is served its last passing build only.");
  };
  const cols: Column<SwitchRow>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => <>{r.theme} ({r.region}){r.promoted && <> <Badge tone="ok" dot={false}>Promoted</Badge></>}{r.held && <> <Badge tone="warn" dot={false}>Held</Badge></>}{r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "m", header: "Served", wrap: true, cell: (r) => `${r.mode} (${whyText(r.why)})${r.serve ? `; ${servedText(r.serve)}` : ""}` },
    { key: "b", header: "Grade", cell: (r) => gradeText(r.v2) },
    { key: "s", header: "Passing builds", wrap: true, cell: (r) => `${r.streak} in a row${r.strict ? ", industry layers only" : ""}${r.last_why ? `; ${r.last_why}` : ""}` },
    { key: "f", header: "Last findings", wrap: true, cell: (r) => (r.v2?.findings ?? []).slice(0, 3).map((f) => `${f.code} ${f.severity}: ${f.message}`).join("; ") || "–" },
    { key: "x", header: "", action: true, cell: (r) => (
      <div className="k-row">
        <Select label={`Mode of ${r.theme}`} small value={shown(r.stored)} disabled={busy} onChange={(v) => setMode(r, v)} options={MODES} />
        <button type="button" className="btn quiet sm" disabled={busy || r.mode === "last_good"} onClick={() => setAsk({ scope: "theme", row: r })}>Roll back</button>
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
  return (
    <Card label="Engine switch-over" testId="engine-switch">
      <CardHead title="Engine switch-over" info="How each theme is served. v2 serves the engine's build (a build with a P0 gives way to the last passing one); Last passing build only serves the last build that passed its checks and builds nothing new. Roll back serves a theme, or every theme, its last passing build only at once; a theme with none answers that it is not ready." />
      {!s ? <Skeleton label="Reading the switches" lines={3} /> : (
        <>
          <p className="k-small" data-testid="engine-switch-global">{globalLine(s)}</p>
          <div className="k-toolbar">
            <Select label="Every theme" value={shown(s.all?.mode)} disabled={busy} options={MODES}
              onChange={(v) => void send("/admin/theme-engine/mode", "PUT", { scope: "all", mode: v }, `Every theme set to ${v}.`)} />
            <Select label="Automatic promotion" value={s.auto.on ? String(s.auto.n) : "off"} disabled={busy}
              options={[{ value: "off", label: "Off" }, ...[2, 3, 5, 7].map((n) => ({ value: String(n), label: `On, after ${n} passing builds` }))]}
              onChange={(v) => void send("/admin/theme-engine/auto", "PUT", v === "off" ? { on: false, n: s.auto.n } : { on: true, n: Number(v) }, v === "off" ? "Automatic promotion is off." : "Automatic promotion is on.")} />
            {s.rollback_all
              ? <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void send("/admin/theme-engine/rollback", "DELETE", undefined, "The rollback is lifted.")}>Lift the rollback</button>
              : <button type="button" className="btn quiet sm danger" disabled={busy} onClick={() => setAsk({ scope: "all" })} data-testid="engine-switch-rollback-all">Roll back every theme</button>}
          </div>
          {issues && issues.themes.length > 0 && <DataTable label="Served with known issues, worst first" columns={issueCols} rows={issues.themes} rowKey={(r) => `${r.region}:${r.theme_id}`} stack />}
          {s.themes.length > 0 && <DataTable label="Themes and their engines" columns={cols} rows={s.themes} rowKey={(r) => `${r.region}:${r.theme_id}`} stack />}
          {s.audit.length > 0 && <DataTable label="Changes, newest first" columns={auditCols} rows={s.audit.slice(0, 15)} rowKey={(a, i) => `${a.at}-${i}`} />}
        </>
      )}
      {ask && (
        <ConfirmDialog title={ask.scope === "all" ? "Serve every theme its last passing build only?" : `Serve ${ask.row.theme} its last passing build only?`} confirmLabel="Roll back"
          onConfirm={rollback} onClose={() => setAsk(null)} busy={busy}>
          {ask.scope === "all" ? "Every theme is served its last passing build at once, whatever else is set, and nothing new is built; a theme with none answers that it is not ready. Lift the rollback here when you're ready." : "The theme is served its last passing build at once and nothing new is built for it; with none, it answers that it is not ready."}
        </ConfirmDialog>
      )}
    </Card>
  );
}
