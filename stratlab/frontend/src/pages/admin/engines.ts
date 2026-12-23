/* Admin → Decks and engines: how the theme engine's and the company engine's switches are said (app/theme_engine/switch.py,
 * app/company_engine/switch.py, theme_engine/best.py). No React here, so the unit tests read it as it is.
 * admin209: rm199 retired v1's deck, shadow and the automatic promotion out of it, so a row has the engine's grade only, and no
 * promotion target; the side-by-side comparison with v1 (engineCompare.ts, ThemeComparePanel) went with them. */

export type Finding = { code: string; severity: string; subject: string; message: string };
/** The engine's grade of a build: the whole gate's letter, score and P0/P1/P2 counts, with its last findings. */
export type SwitchGrade = { grade: string | null; score?: number | null; counts?: Record<string, number>; source?: string; made_at?: string;
  incomplete?: string[]; findings?: Finding[] } | null;
export type SwitchBuild = { at: string; v2: string | null; score?: number | null; ok: boolean | null; why: string; strict?: boolean };
/** serve170 (theme_engine/best.py): which version is served (the new build or the last good one; "none" when nothing passes) and why. */
export type ServeDecision = {
  served: "new" | "good" | "none" | "v1"; why: string; urgent: boolean; mode: string; known_issues: number;
  grade?: string | null; score?: number | null; model_key?: string; at?: string;
};
/** A theme's row: the mode it is served in and why, the engine's grade, its streak of passing builds, a hold and the version served. */
export type SwitchRow = {
  region: string; theme_id: string; theme: string; mode: string; why: string; stored: string | null;
  v2: SwitchGrade; streak: number; strict: boolean; held: { at: string; why: string } | null;
  last_ok: boolean | null; last_why: string; at: string | null; builds: SwitchBuild[];
  serve?: ServeDecision | null; urgent?: boolean;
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

/** A mode in words: "v2" is the engine's newest passing build, "last_good" the last passing build only (a rollback). */
export function modeText(mode: string | null | undefined): string {
  return mode === "last_good" ? "Last good" : "v2";
}

/** The engine's grade: "B (88)", "F (40, 3 P0)", or a dash when none is kept. */
export function gradeText(g: SwitchGrade | undefined): string {
  if (!g || !g.grade) return "–";
  const p0 = g.counts?.P0 ?? 0;
  const extra = [g.score != null ? String(g.score) : "", p0 ? `${p0} P0` : ""].filter(Boolean).join(", ");
  return extra ? `${g.grade} (${extra})` : g.grade;
}

/** The owner's setting for every theme, in a line: a rollback first, else the mode and where it is set. */
export function globalLine(s: Switches): string {
  if (s.rollback_all) return `Every theme is served its last passing build only (rolled back by ${s.rollback_all.by || "the owner"}${s.rollback_all.reason ? `: ${s.rollback_all.reason}` : ""}).`;
  return s.all ? `Every theme: ${modeText(s.all.mode)} (set here).` : `Every theme: ${modeText(s.env.default)} (the server's setting).`;
}
