/* Section 234B on the Tax tools page: what the interest figure runs to, in a few words beside it. */

type B234 = { months: number; until: string; unpaid?: number; fully_paid?: boolean; to_today?: boolean; self_assessment?: number };

/** "for 2 months, to May 2026; paid in full, so it stops there", or that some is still unpaid and it grows each month. */
export function b234Note(b: B234, fmt: (v: number) => string): string {
  const month = new Date(`${b.until}T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  const span = `${b.months} month${b.months === 1 ? "" : "s"}, to ${month}`;
  if (b.fully_paid && (b.self_assessment ?? 0) > 0) return `${span}; paid in full, so it stops there`;
  if (b.to_today) return `${span}; ${fmt(b.unpaid ?? 0)} still unpaid, so it goes up each month until paid`;
  return `${span}, as if the rest is paid by the return's due date`;
}

/* tax106: taxes paid per financial year, as the Tax report and Tax tools edit them, and the rows read from a filed return,
 * the AIS or Form 26AS before they are used. Plain functions, so the unit tests can check them. */

export type Src = "manual" | "itr" | "ais" | "26as";
/** One TDS or TCS line as the server keeps it. */
export type TdsLine = { kind: "TDS" | "TCS"; section: string; who: string; tan?: string; amount: number; src?: Src };
/** One advance or self-assessment tax payment as the server keeps it. */
export type PaidRow = { d: string; amount: number; kind?: "advance" | "self"; bsr?: string; challan?: string; src?: Src };
/** A stored year: the one TDS figure entered before lines were kept, the lines, the payments. */
export type PaidYear = { tds: number; lines?: TdsLine[]; paid: PaidRow[] };

/** By 31 March of the year a payment is advance tax unless entered as self-assessment tax; after it, self-assessment tax. */
export function payKind(fy: number, p: { d: string; kind?: "advance" | "self" }): "advance" | "self" {
  return p.d <= `${fy + 1}-03-31` && p.kind !== "self" ? "advance" : "self";
}

/** The year's TDS and TCS lines for the editor: the one TDS figure of before becomes a line of its own, so nothing is
 * hidden and saving sends lines only (tds 0), never the same TDS twice. */
export function editorLines(y: PaidYear | undefined): TdsLine[] {
  const lines = [...(y?.lines ?? [])];
  if (y && y.tds > 0) lines.unshift({ kind: "TDS", section: "", who: "TDS for the year (one figure, entered earlier)", amount: y.tds });
  return lines;
}

/** Rows read from a file put in place of those read before from any file (a return, the AIS or Form 26AS hold the same
 * credits, so two of them would count each twice), keeping the ones typed in by hand. */
export function mergeRead<T extends { src?: Src }>(have: T[], read: T[]): T[] {
  return [...have.filter((r) => !r.src || r.src === "manual"), ...read];
}

/** The total of a set of rows. */
export const total = (rows: { amount: number }[]) => Math.round(rows.reduce((n, r) => n + (Number.isFinite(r.amount) ? r.amount : 0), 0) * 100) / 100;

/** A loss row of a filed return as read: what the page offers to keep. */
export type ReadLoss = { fy: number; ay: number; kind: string; brought: number; used: number; left: number; until_fy: number | null;
  expired: boolean; current: boolean; allowed: boolean; filed_on: string | null; keep: number };

/** The losses the confirm sends: each row ticked, with its amount, never an expired one or a zero. */
export function lossesToKeep(rows: (ReadLoss & { use: boolean; amount: string })[]): { fy: number; kind: string; amt: number }[] {
  return rows.filter((r) => r.use && !r.expired).map((r) => ({ fy: r.fy, kind: r.kind, amt: Number(String(r.amount).replace(/[,\s₹]/g, "")) }))
    .filter((r) => Number.isFinite(r.amt) && r.amt > 0);
}

/** "FY 2024-25" for a year's first year. */
export const fyText = (fy: number) => `FY ${fy}-${String(fy + 1).slice(2)}`;
