/* Admin → Decks and library: how the theme engine's and the company engine's switches are said (app/theme_engine/switch.py,
 * app/company_engine/switch.py, theme_engine/best.py). No React here, so the unit tests read it as it is.
 * admin209: rm199 retired v1's deck, shadow and the automatic promotion out of it, so a row has the engine's grade only, and no
 * promotion target; the side-by-side comparison with v1 (engineCompare.ts, ThemeComparePanel) went with them. */

export type Finding = { code: string; severity: string; subject: string; message: string };
/** The engine's grade of a build: the whole gate's letter, score and P0/P1/P2 counts, with its last findings (a P0 is said as "serious"). */
export type SwitchGrade = { grade: string | null; score?: number | null; counts?: Record<string, number>; source?: string; made_at?: string;
  incomplete?: string[]; findings?: Finding[] } | null;
export type SwitchBuild = { at: string; v2: string | null; score?: number | null; ok: boolean | null; why: string; strict?: boolean };
/** serve170 (theme_engine/best.py): which version is served (the new build or the last good one; "none" when nothing passes) and why. */
export type ServeDecision = {
  served: "new" | "good" | "none" | "v1"; why: string; urgent: boolean; mode: string; known_issues: number;
  grade?: string | null; score?: number | null; model_key?: string; at?: string;
};
/** The theme's last background build in this server's life: when, what came of it, and its line (a slow build's names its stages). */
export type LastBuild = { at: number; outcome: "built" | "failed" | "skipped" | string; line: string };
/** A theme's row: the mode it is served in and why, the engine's grade, its streak of passing builds, a hold and the version served. */
export type SwitchRow = {
  region: string; theme_id: string; theme: string; mode: string; why: string; stored: string | null;
  v2: SwitchGrade; streak: number; strict: boolean; held: { at: string; why: string } | null;
  last_ok: boolean | null; last_why: string; at: string | null; builds: SwitchBuild[];
  serve?: ServeDecision | null; urgent?: boolean; last_build?: LastBuild | null;
};
/** GET /admin/theme-engine/known-issues: the themes served with known issues, worst first. */
export type KnownIssueRow = {
  region: string; theme_id: string; theme: string; mode: string; served: string; why: string; urgent: boolean; known_issues: number;
  grade?: string | null; score?: number | null; at?: string | null;
};
export type KnownIssues = { themes: KnownIssueRow[] };
export type SwitchAudit = { at: string; by: string; action: string; scope?: string; region?: string; theme_id?: string; symbol?: string; from?: unknown; to?: unknown; reason?: string };
export type Switches = {
  env: { default: string; themes: Record<string, string> }; all: { mode: string; by: string; at: string } | null;
  rollback_all: { by: string; at: string; reason: string } | null; themes: SwitchRow[]; audit: SwitchAudit[];
};

// "v1" stays for a row recorded before rm199 (the old deck), until that theme or company is built again
const SERVED: Record<string, string> = { new: "the new build", good: "the last good build", none: "nothing yet (no build passes)", v1: "the old deck (retired)" };

/** "the last good build, 2 known issues (urgent)": what a theme or company is served and how it stands. */
export function servedText(x: { served?: string; known_issues?: number; urgent?: boolean } | null | undefined): string {
  if (!x || !x.served) return "–";
  const n = Number(x.known_issues) || 0;
  return `${SERVED[x.served] ?? x.served}${n ? `, ${n} known issue${n === 1 ? "" : "s"}` : ", no known issues"}${x.urgent ? " (urgent)" : ""}`;
}

const WHY: Record<string, string> = {
  rollback_all: "every theme rolled back", theme: "set for this theme", env_theme: "the server's setting for this theme",
  all: "set for every theme", env: "the server's setting for every theme", default: "the default",
};

/** Where a theme's mode comes from, in words. */
export function whyText(why: string): string {
  return WHY[why] ?? why;
}

/** The menu's two choices, short enough that the company table's actions fit 1280px (int198). */
export const MODES = [{ value: "v2", label: "Newest" }, { value: "last_good", label: "Last good" }];
/** The menu's value for a stored mode: nothing stored (or a retired one, which the server reads as the newest build) shows Newest. */
export const shownMode = (m: string | null | undefined): string => (m === "last_good" ? "last_good" : "v2");

/** A mode in words (admin209: "v2" is a code): the engine's newest passing build, or the last passing build only (a rollback). */
export function modeText(mode: string | null | undefined): string {
  return mode === "last_good" ? "Last good" : "Newest";
}

/** The engine's grade: "B (88)", "F (40, 3 serious)", or a dash when none is kept. */
export function gradeText(g: SwitchGrade | undefined): string {
  if (!g || !g.grade) return "–";
  const p0 = g.counts?.P0 ?? 0;
  const extra = [g.score != null ? String(g.score) : "", p0 ? `${p0} serious` : ""].filter(Boolean).join(", ");
  return extra ? `${g.grade} (${extra})` : g.grade;
}

/** The owner's setting for every theme, in a line: a rollback first, else the mode and where it is set. */
export function globalLine(s: Switches): string {
  if (s.rollback_all) return `Every theme is served its last passing build only (rolled back by ${s.rollback_all.by || "the owner"}${s.rollback_all.reason ? `: ${s.rollback_all.reason}` : ""}).`;
  return s.all ? `Every theme: ${modeText(s.all.mode)} (set here).` : `Every theme: ${modeText(s.env.default)} (the server's setting).`;
}

/** The last findings of a build, in words: what each says, a serious one marked; at most three. */
export function findingsText(g: SwitchGrade | undefined): string {
  return (g?.findings ?? []).slice(0, 3).map((f) => `${f.message}${f.severity === "P0" ? " (serious)" : ""}`).join("; ") || "–";
}

const TO: Record<string, string> = { v2: "the newest build", last_good: "the last good build", default: "the default" };

/** One line of the change log: what was changed, for which theme or company ("Rolled back to the last good build: every theme"). */
export function auditText(a: { action: string; to?: unknown; scope?: string; region?: string; theme_id?: string; symbol?: string }): string {
  const what = a.action === "rollback" ? "Rolled back to the last good build" : a.action === "lift_rollback" ? "Rollback lifted"
    : a.action === "mode" ? `Set to ${TO[String(a.to)] ?? "a choice that no longer exists"}` : "A switch that no longer exists was changed";
  const name = a.symbol ?? a.theme_id;
  return `${what}: ${name ? `${name} (${a.region})` : a.symbol === undefined && a.scope === "all" ? "all" : "–"}`;
}

/** A theme's last background build in words: "Built in 94s (companies 61s, model 20s): graded B (88): passed"; the build's key left out.
 * Kept by the server since it last started, so null after a restart until the theme is built again. */
export function buildText(b: LastBuild | null | undefined): string | null {
  if (!b) return null;
  const line = b.line.replace(/model (sha256:)?[\w:.-]+, /, "").replace(/; streak \d+$/, "");
  return b.outcome === "built" ? `${line[0].toUpperCase()}${line.slice(1)}` : b.outcome === "failed" ? `Last build ${line}` : `Not built: ${line}`;
}
