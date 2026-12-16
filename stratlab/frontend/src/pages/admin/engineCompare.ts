/* Admin → Library → Engine comparison (theme engine release 2): how the server's side-by-side figures are said. No React here, so the unit
 * tests read it as it is. The server sends raw numbers (app/theme_engine/compare_view.py); this is an owner's check, not the theme page. */

export type CompareRow = { key: string; label: string; v1: number | null; v2: number | null; same: boolean };
export type CompareLayer = { layer: string; v1_n: number | null; v2_n: number | null; v1_revenue: number | null; v2_revenue: number | null; only: "" | "v1" | "v2" };
export type CompareFinding = { code: string; severity: string; subject: string; message: string };
export type CompareWeb = { state: "built" | "not_ready" | "error" | "no_model"; grade?: string; score?: number; counts?: Record<string, number>;
  incomplete?: string[]; findings?: CompareFinding[]; sections?: number; scenes?: number; missing?: string; error?: string };
/* r3c (release 3, switch-over): a theme's switch line (app/theme_engine/switch.py row): the mode it is served in and why, v1's grade (its
 * deck reviewed) and v2's (the whole gate), the streak of passing builds towards v2, and each side's last findings. */
export type SwitchGrade = { grade: string | null; score?: number | null; counts?: Record<string, number>; source?: string; made_at?: string;
  incomplete?: string[]; findings?: CompareFinding[] } | null;
export type SwitchBuild = { at: string; v1: string | null; v2: string | null; score?: number | null; ok: boolean | null; why: string; strict: boolean };
export type SwitchRow = {
  region: string; theme_id: string; theme: string; mode: string; why: string; base: string; stored: string | null;
  v1: SwitchGrade; v2: SwitchGrade; streak: number; need: number; strict: boolean; held: { at: string; why: string } | null;
  last_ok: boolean | null; last_why: string; at: string | null; builds: SwitchBuild[]; promoted: boolean;
  /** serve170: the version served (or, under shadow, the one that would be) and why; urgent when no candidate passes */
  serve?: ServeDecision | null; urgent?: boolean;
};
/** serve170 (theme_engine/best.py): which candidate is served (the new build, the last good one or v1's deck) and why. */
export type ServeDecision = {
  served: "new" | "good" | "v1"; why: string; urgent: boolean; legacy?: boolean; mode: string; would: boolean; known_issues: number;
  grade?: string | null; score?: number | null; model_key?: string; at?: string;
  candidates?: { id: string; grade?: string | null; score?: number | null; counts?: Record<string, number> | null }[];
};
/** serve170: GET /admin/theme-engine/known-issues: the themes served with known issues, worst first, and the shadow ones that would be. */
export type KnownIssueRow = {
  region: string; theme_id: string; theme: string; mode: string; served: string; why: string; urgent: boolean; known_issues: number;
  grade?: string | null; score?: number | null; at?: string | null;
};
export type KnownIssues = { themes: KnownIssueRow[]; shadow: KnownIssueRow[] };

const SERVED: Record<string, string> = { new: "the new build", good: "the last good build", v1: "v1's deck" };
/** "the last good build, 2 known issues (urgent)": what a theme is served and how it stands. */
export function servedText(x: { served?: string; known_issues?: number; urgent?: boolean; would?: boolean } | null | undefined): string {
  if (!x || !x.served) return "–";
  const n = Number(x.known_issues) || 0;
  return `${x.would ? "would serve " : ""}${SERVED[x.served] ?? x.served}${n ? `, ${n} known issue${n === 1 ? "" : "s"}` : ", no known issues"}${x.urgent ? " (urgent)" : ""}`;
}
export type SwitchAudit = { at: string; by: string; action: string; scope?: string; region?: string; theme_id?: string; from?: unknown; to?: unknown; reason?: string };
export type Switches = {
  env: { default: string; themes: Record<string, string> }; all: { mode: string; by: string; at: string } | null;
  rollback_all: { by: string; at: string; reason: string } | null; auto: { on: boolean; n: number; from: string };
  themes: SwitchRow[]; audit: SwitchAudit[];
};

export type Compare = {
  region: string; q: string; theme_id: string; mode: string; switch?: SwitchRow | null;
  v1: { at: number | null; as_of: string | null } | null;
  v2: { kept: "published" | "shadow"; grade: string | null; engine_version: string; built_at: string; prices_as_of: string | null } | null;
  rows: CompareRow[]; layers: CompareLayer[]; web: CompareWeb;
};

const PCT = new Set(["ebitda", "net", "roce", "top3"]);
const TIMES = new Set(["pe", "debt_equity"]);

/** A compared figure: a share in %, a multiple in x, an amount and a count as whole numbers; a dash for none. */
export function figureText(key: string, v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return "–";
  if (PCT.has(key)) return `${v.toFixed(1)}%`;
  if (TIMES.has(key)) return `${v.toFixed(1)}x`;
  return Math.round(v).toLocaleString("en-IN");
}

/** What the engine's web page is, in a line. */
export function webLine(w: CompareWeb): string {
  if (w.state === "no_model") return "No engine model is kept for this theme yet: it is built in shadow or v2data mode.";
  if (w.state === "not_ready") return `The v2 page can't be built in this release yet (${w.missing || "a module"} is not in it).`;
  if (w.state === "error") return `The v2 page failed to build: ${w.error || "an error"}.`;
  const c = w.counts ?? {};
  const counts = `${c.P0 ?? 0} P0, ${c.P1 ?? 0} P1, ${c.P2 ?? 0} P2`;
  return `The v2 page: grade ${w.grade}${w.score != null ? ` (${w.score})` : ""}, ${counts}; ${w.sections ?? 0} sections, ${w.scenes ?? 0} visuals.`;
}

/** How many compared figures differ, in words. */
export function diffLine(rows: CompareRow[]): string {
  const n = rows.filter((r) => !r.same).length;
  return n === 0 ? "Every compared figure agrees." : `${n} of ${rows.length} compared figures differ.`;
}

const WHY: Record<string, string> = {
  rollback_all: "every theme rolled back", theme: "set for this theme", env_theme: "the server's setting for this theme",
  all: "set for every theme", env: "the server's setting for every theme", default: "the default", promoted: "promoted automatically",
};

/** Where a theme's mode comes from, in words. */
export function whyText(why: string): string {
  return WHY[why] ?? why;
}

/** One side's grade: "B (88)", "F (40, 3 P0)", or a dash when none is kept. */
export function gradeText(g: SwitchGrade | undefined): string {
  if (!g || !g.grade) return "–";
  const p0 = g.counts?.P0 ?? 0;
  const extra = [g.score != null ? String(g.score) : "", p0 ? `${p0} P0` : ""].filter(Boolean).join(", ");
  return extra ? `${g.grade} (${extra})` : g.grade;
}

/** A theme's switch line: its mode and why, both grades, and where it stands towards v2. */
export function switchLine(r: SwitchRow): string {
  const mode = `Served ${r.mode} (${whyText(r.why)})`;
  const grades = `v1 ${gradeText(r.v1)}, v2 ${gradeText(r.v2)}`;
  let state = "";
  if (r.held) state = `held on v1: ${r.held.why}`;
  else if (r.promoted) state = `on v2 after ${r.streak} passing builds`;
  else if (r.base === "shadow") state = `${r.streak} of ${r.need} passing builds towards v2${r.last_why ? `; last: ${r.last_why}` : ""}`;
  return [mode, grades, state, r.strict ? "built with industry layers only" : ""].filter(Boolean).join(". ") + ".";
}

/** The owner's global settings, in a line. */
export function globalLine(s: Switches): string {
  if (s.rollback_all) return `Every theme is rolled back to v1 (by ${s.rollback_all.by || "the owner"}${s.rollback_all.reason ? `: ${s.rollback_all.reason}` : ""}).`;
  const all = s.all ? `${s.all.mode} for every theme (set here)` : `${s.env.default} for every theme (the server's setting)`;
  const auto = s.auto.on ? `automatic promotion on after ${s.auto.n} passing builds` : "automatic promotion off";
  return `Mode ${all}; ${auto}.`;
}
