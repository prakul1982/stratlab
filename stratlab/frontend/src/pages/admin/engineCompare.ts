/* Admin → Library → Engine comparison (theme engine release 2): how the server's side-by-side figures are said. No React here, so the unit
 * tests read it as it is. The server sends raw numbers (app/theme_engine/compare_view.py); this is an owner's check, not the theme page. */

export type CompareRow = { key: string; label: string; v1: number | null; v2: number | null; same: boolean };
export type CompareLayer = { layer: string; v1_n: number | null; v2_n: number | null; v1_revenue: number | null; v2_revenue: number | null; only: "" | "v1" | "v2" };
export type CompareFinding = { code: string; severity: string; subject: string; message: string };
export type CompareWeb = { state: "built" | "not_ready" | "error" | "no_model"; grade?: string; score?: number; counts?: Record<string, number>;
  incomplete?: string[]; findings?: CompareFinding[]; sections?: number; scenes?: number; missing?: string; error?: string };
export type Compare = {
  region: string; q: string; theme_id: string; mode: string;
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
