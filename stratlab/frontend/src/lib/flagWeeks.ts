/* The Filings and red flags page's picture and its choices (web246, the owner's pick 50): each kind of flag, week by week. */
import { TYPED } from "./viewState";
import { fmtDate } from "./format";
import type { SpreadTone } from "../components/viz/Spread";
import type { HeatCol, HeatRow } from "../components/viz/HeatWeeks";

export const FLAGS_VIEW = { flag: "", range: "90", frm: "", to: "", q: "", sev: "", band: "", sector: "", by: "kind", step: "", shade: "filed", order: "red", cols: "" };
export const FLAGS_FILTERS = ["flag", "range", "frm", "to", "q", "sev", "band", "sector"] as const;
export const RANGES = [{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last year" }];
export const SEVERE = [{ value: "", label: "Red and amber" }, { value: "red", label: "Red flags only" }, { value: "amber", label: "Worth a closer look" }];
export const BY = [{ value: "kind", label: "Kind of flag" }, { value: "sector", label: "Sector" }, { value: "band", label: "Company size" }, { value: "company", label: "Company" }];
export const STEPS = [{ value: "", label: "To fit the dates" }, { value: "day", label: "Days" }, { value: "week", label: "Weeks" }, { value: "month", label: "Months" }];
export const SHADES = [{ value: "filed", label: "Number filed" }, { value: "own", label: "Each row's own busiest" }, { value: "companies", label: "Companies" }];
export const ORDERS = [{ value: "red", label: "Red first" }, { value: "most", label: "Most filed" }, { value: "rise", label: "Rose the most" }, { value: "name", label: "A to Z" }];
const values = (o: { value: string }[]) => o.map((x) => x.value);
export const FLAGS_ALLOWED = { range: [...values(RANGES), "custom", TYPED], sev: values(SEVERE), by: values(BY), step: values(STEPS), shade: values(SHADES), order: values(ORDERS) };

export interface FlagGrid {
  step: "day" | "week" | "month"; by: string;
  cols: { from: string; to: string; count: number; companies: number; red: number }[];
  rows: { id: string; label: string; severity: "red" | "amber" | null; count: number; companies: number; red: number; /** filings, companies, red flags */ cells: [number, number, number][] }[];
}
/** The kinds asked for that this market has: a kind of the other market's list, kept from a visit there, never empties the page. */
export const ownKinds = (flag: string, region: string): string[] => flag.split(",").filter((x) => x && x.startsWith("8k_") === (region === "US"));
/** The two days typed, as the period choice holds them; the address keeps them as it always has (range=custom, frm, to). */
export const typedDays = (range: string, frm: string, to: string, today: string): string => (range === "custom" && frm ? `c:${frm}..${to || today}` : range === "custom" ? "90" : range);
/** A kind's name on one line of the picture: "QIP", "Credit rating revised". What else stands in brackets says what the flag is, and stays. */
export const shortKind = (label: string) => label.replace(/\s*\((?:fund raise|direction not stated)\)\s*$/, "");

const day = (d: string) => fmtDate(d, { year: false });
/** "25 to 31 Oct", "28 Sep to 4 Oct", or one day's own date. */
export function spanName(c: { from: string; to: string }): string {
  if (c.from === c.to) return day(c.from);
  return c.from.slice(0, 7) === c.to.slice(0, 7) ? `${Number(c.from.slice(8))} to ${day(c.to)}` : `${day(c.from)} to ${day(c.to)}`;
}
const things = (n: number, one: string, many: string) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
/** "17 filings from 15 companies, 9 red flags and 8 worth a closer look": each colour its own count, an amber one never among the red (the redesign, picture 95). */
export const tallyWords = (n: number, cos: number, red: number | null) => `${things(n, "filing", "filings")} from ${things(cos, "company", "companies")}${red == null ? "" : `, ${[red && (red === n ? "all red flags" : things(red, "red flag", "red flags")), n > red && (red ? `${(n - red).toLocaleString("en-IN")} worth a closer look` : "all worth a closer look")].filter(Boolean).join(" and ")}`}`;
/** The page's figures, from the picture's own columns: every filing, the red ones, the ones worth a closer look, and the busiest column. */
export function flagTotals(g: FlagGrid): { count: number; red: number; amber: number; busiest: FlagGrid["cols"][number] | null } {
  const count = g.cols.reduce((n, c) => n + c.count, 0), red = g.cols.reduce((n, c) => n + c.red, 0);
  return { count, red, amber: count - red, busiest: g.cols.reduce<FlagGrid["cols"][number] | null>((a, c) => (c.count > (a?.count ?? 0) ? c : a), null) };
}

/** The later half of the period against the earlier one, for "Rose the most". */
export function rise(cells: number[]): number {
  const half = Math.floor(cells.length / 2), sum = (l: number[]) => l.reduce((a, b) => a + b, 0);
  return half ? sum(cells.slice(-half)) - sum(cells.slice(0, half)) : 0;
}
/** The rows in the order asked for. Red first: red kinds, then amber, the most filed first in each. */
export function ordered(rows: FlagGrid["rows"], order: string): FlagGrid["rows"] {
  const last = (r: FlagGrid["rows"][number]) => (r.id === "*" || r.id === "" ? 1 : 0), name = (a: { label: string }, b: { label: string }) => a.label.localeCompare(b.label);
  const red = (r: FlagGrid["rows"][number]) => (r.severity ? (r.severity === "red" ? 1 : 0) : r.red);
  return [...rows].sort((a, b) => last(a) - last(b) || (order === "name" ? name(a, b) : order === "most" ? b.count - a.count : order === "rise" ? rise(b.cells.map((c) => c[0])) - rise(a.cells.map((c) => c[0])) : red(b) - red(a))
    || b.count - a.count || name(a, b));
}
const toneOf = (r: { severity: string | null }): SpreadTone => (r.severity === "red" ? "down" : r.severity === "amber" ? "gold" : "blue");

/** The picture's columns and rows. A shade runs up to the busiest square of its colour (a red kind is never pale beside the many resignations), or of its own row; it grows
 * with the square root, so two filings and four can be told apart beside sixty. */
export function heatOf(g: FlagGrid, shade: string, order: string, name: (r: FlagGrid["rows"][number]) => string = (r) => r.label): { cols: HeatCol[]; rows: HeatRow[] } {
  const at = shade === "companies" ? 1 : 0, rows = ordered(g.rows, order), top = new Map<string, number>();
  for (const r of rows) top.set(toneOf(r), Math.max(top.get(toneOf(r)) ?? 0, ...r.cells.map((c) => c[at])));
  return {
    cols: g.cols.map((c) => ({ id: c.from, name: g.step === "month" ? new Date(`${c.from}T12:00:00Z`).toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" }).replace("Sept", "Sep") : day(c.from), full: spanName(c), n: at ? c.companies : c.count,
      facts: tallyWords(c.count, c.companies, c.red) })),
    rows: rows.map((r) => {
      const most = shade === "own" ? Math.max(...r.cells.map((c) => c[0])) : top.get(toneOf(r))!;
      return { id: r.id, name: name(r), tone: toneOf(r), n: at ? r.companies : r.count, facts: tallyWords(r.count, r.companies, r.severity ? null : r.red),
        cells: r.cells.map((c) => ({ n: c[at], shade: c[at] ? Math.sqrt(c[at] / most) : 0, facts: tallyWords(c[0], c[1], r.severity ? null : c[2]) })) };
    }),
  };
}
