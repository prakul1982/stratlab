import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDateTime, IST } from "../../lib/format";
import { Badge, ConfirmDialog, DataTable, Select, type Column } from "../../components/kit";
import { MODES, auditText, buildText, findingsText, globalLine, gradeText, modeText, servedText, shownMode, whyText, type KnownIssueRow, type KnownIssues, type SwitchAudit, type SwitchRow, type Switches } from "./engines";

import { ServedTag, Serving } from "./Serving";

/* Admin → Decks and library → Theme decks (theme engine release 3, app/theme_engine/switch.py): how each theme is served and the engine's
 * grade (the whole gate), and the owner's switches: a theme's mode, the mode for every theme and one-click rollback, for a theme or for
 * all. int198 (rm199 retired v1, shadow and v2 figures): the modes are "v2", said as Newest (the engine's build, the default everywhere) and "last_good"
 * (the last passing build only: nothing is built or read); a rollback serves the last passing build only. Every change is the owner's
 * and audited (the log below). admin209: the automatic-promotion menu is gone (rm199 left it nothing to promote from). */


/** `onLoad` hands the switches read to the section (its theme roll-up lists the themes the engine has built). */
export function EngineSwitchPanel({ onLoad }: { onLoad?: (s: Switches) => void }) {
  const { fail, notify } = useApp();
  const [s, setS] = useState<Switches | null>(null);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<null | { scope: "all" } | { scope: "theme"; row: SwitchRow }>(null);
  const [issues, setIssues] = useState<KnownIssues | null>(null);
  const told = useRef(onLoad);
  told.current = onLoad;
  const load = useCallback(async () => {
    try { const got = await api<Switches>("/admin/theme-engine/modes"); setS(got); told.current?.(got); } catch (e) { fail(e); }
    // serve170: the themes served with known issues, worst first (a read that fails leaves the list out, never the panel)
    try { setIssues(await api<KnownIssues>("/admin/theme-engine/known-issues")); } catch { setIssues(null); }
  }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const send = async (path: string, method: "PUT" | "POST" | "DELETE", body: unknown, done: string) => {
    setBusy(true);
    try { await api(path, { method, body }); notify(done); await load(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const setMode = (r: SwitchRow, mode: string) =>
    void send("/admin/theme-engine/mode", "PUT", { scope: "theme", mode, region: r.region, theme_id: r.theme_id }, `Mode set to ${modeText(mode)}.`);
  const rollback = () => {
    if (!ask) return;
    const body = ask.scope === "all" ? { scope: "all" } : { scope: "theme", region: ask.row.region, theme_id: ask.row.theme_id };
    setAsk(null);
    void send("/admin/theme-engine/rollback", "POST", body, ask.scope === "all" ? "Every theme is served its last passing build only." : "The theme is served its last passing build only.");
  };
  const cols: Column<SwitchRow>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => <>{r.theme} ({r.region}){r.held && <> <Badge tone="warn" dot={false}>Held</Badge></>}{r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "m", header: "Served", wrap: true, cell: (r) => <span className="k-stack k-tight"><ServedTag serve={r.serve} mode={r.mode} /><span className="k-note">{[r.why === "default" && r.serve ? "" : `${modeText(r.mode)} (${whyText(r.why)})`, r.serve ? servedText(r.serve) : ""].filter(Boolean).join("; ")}</span></span> },
    { key: "b", header: "Grade", cell: (r) => gradeText(r.v2) },
    { key: "s", header: "Builds", wrap: true, cell: (r) => <>{`${r.streak} passing in a row${r.strict ? ", industry layers only" : ""}${r.last_why ? `; ${r.last_why}` : ""}`}
      {/* admin209: how long the last one took; a build over a minute names its stages (perf211) */}
      {buildText(r.last_build) && <span className="k-sub-line" data-testid="last-build">{buildText(r.last_build)}</span>}</> },
    { key: "f", header: "Last findings", wrap: true, cell: (r) => findingsText(r.v2 ?? undefined) },
    { key: "x", header: "", action: true, cell: (r) => (
      <div className="k-stack tight">
        <Select label={`Mode of ${r.theme}`} small value={shownMode(r.stored)} disabled={busy} onChange={(v) => setMode(r, v)} options={MODES} />
        <button type="button" className="btn quiet sm" disabled={busy || r.mode === "last_good"} onClick={() => setAsk({ scope: "theme", row: r })}>Roll back</button>
      </div>) },
  ];
  const auditCols: Column<SwitchAudit>[] = [
    // admin209: in India time, as the rest of Admin (DJ-035), not the stored UTC text
    { key: "w", header: "When", sortValue: (a) => a.at, cell: (a) => fmtDateTime(a.at, { tz: IST, zone: true }) },
    { key: "b", header: "Who", cell: (a) => a.by || "–" },
    { key: "a", header: "What", wrap: true, cell: (a) => auditText(a) },
    { key: "r", header: "Why", wrap: true, cell: (a) => a.reason || "–" },
  ];
  const issueCols: Column<KnownIssueRow>[] = [
    { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => <>{r.theme} ({r.region}){r.urgent && <> <Badge tone="warn" dot={false}>Urgent</Badge></>}</> },
    { key: "n", header: "Known issues", numeric: true, cell: (r) => String(r.known_issues) },
    { key: "s", header: "Served", wrap: true, cell: (r) => `${modeText(r.mode)}: ${servedText(r)}${r.grade ? `, grade ${r.grade}` : ""}${r.score != null ? ` (${r.score})` : ""}` },
    { key: "w", header: "Why", wrap: true, cell: (r) => r.why || "–" },
  ];
  return (
    <>
      <Serving one="theme" many="themes" title="Theme decks" list="Every theme" testId="engine-switch" lineTestId="engine-switch-global" ready={!!s} waiting="Reading the switches"
        info="How each theme's page, deck and guide are served. Newest serves the engine's build (one with a serious problem gives way to the last passing one); Last good serves only the last build that passed its checks and builds nothing new. Roll back serves a theme, or every theme, its last passing build only at once; a theme with none answers that it is not ready."
        line={s ? globalLine(s) : ""} rows={s?.themes ?? []} nameOf={(r) => r.theme} table={(rows) => <DataTable label="Themes and their engines" columns={cols} rows={rows} rowKey={(r) => `${r.region}:${r.theme_id}`} stack />}
        all={s && <div className="k-toolbar">
          <Select label="Every theme" value={shownMode(s.all?.mode)} disabled={busy} options={MODES}
            onChange={(v) => void send("/admin/theme-engine/mode", "PUT", { scope: "all", mode: v }, `Every theme set to ${modeText(v)}.`)} />
          {s.rollback_all
            ? <button type="button" className="btn outline sm" disabled={busy} onClick={() => void send("/admin/theme-engine/rollback", "DELETE", undefined, "The rollback is lifted.")}>Lift the rollback</button>
            : <button type="button" className="btn outline sm danger" disabled={busy} onClick={() => setAsk({ scope: "all" })} data-testid="engine-switch-rollback-all">Roll back every theme</button>}
        </div>}
        issues={issues && { worst: issues.themes.map((r) => ({ ...r, name: r.theme })), table: <DataTable label="Served with known issues, worst first" columns={issueCols} rows={issues.themes} rowKey={(r) => `${r.region}:${r.theme_id}`} stack /> }}
        changes={{ n: Math.min(15, s?.audit.length ?? 0), table: <DataTable label="Changes, newest first" columns={auditCols} rows={(s?.audit ?? []).slice(0, 15)} rowKey={(a, i) => `${a.at}-${i}`} stack /> }} />
      {ask && (
        <ConfirmDialog title={ask.scope === "all" ? "Serve every theme its last passing build only?" : `Serve ${ask.row.theme} its last passing build only?`} confirmLabel="Roll back"
          onConfirm={rollback} onClose={() => setAsk(null)} busy={busy}>
          {ask.scope === "all" ? "Every theme is served its last passing build at once, whatever else is set, and nothing new is built; a theme with none answers that it is not ready. Lift the rollback here when you're ready." : "The theme is served its last passing build at once and nothing new is built for it; with none, it answers that it is not ready."}
        </ConfirmDialog>
      )}
    </>
  );
}
