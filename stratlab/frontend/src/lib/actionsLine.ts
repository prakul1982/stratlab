/* The corporate actions page's timeline (Release 241): every ex-date gone by and ahead, a circle an action stacked on its day. Pure, so the unit tests can read it. */
import { dayNo } from "./ipoView";
import type { ActionKind } from "../components/CorpActions";

export interface ActionMark { id: string; symbol: string; name: string | null; kind: ActionKind; text: string; ex_date: string; record_date?: string | null; mine?: boolean }
export const CORP_VIEW = { size: "", sector: "", index: "", fo: "", on: "", sort: "date", kind: "", least: "", cols: "", co: "", yr: "", rk: "" };
/** The choices that narrow the page: not the order, the columns, or the company whose whole record is open. */
export const CORP_FILTERS = ["size", "sector", "index", "fo", "on", "kind", "least"] as const;

export interface Line { from: number; to: number; /** a circle's width */ d: number; put: { m: ActionMark; x: number; y: number }[]; mondays: number[]; weekends: [number, number][]; tall: number }
/** The circles on their days: one column where they fit, else as many across as the day is wide, each as large as the busiest day allows (`most` at the
 * largest). x is a circle's middle, y its middle above the base line. */
export function actionsLine(marks: ActionMark[], today: string, w: number, high: number, most = 26): Line | null {
  if (!marks.length || w <= 0) return null;
  const now = dayNo(today), days = marks.map((m) => dayNo(m.ex_date));
  const from = Math.min(now, ...days) - 1, to = Math.max(now, ...days) + 1, wide = w / (to - from + 1);
  const on = new Map<number, ActionMark[]>();
  marks.forEach((m, i) => on.set(days[i], [...(on.get(days[i]) ?? []), m]));
  const busiest = Math.max(...[...on.values()].map((x) => x.length));
  let d = Math.min(most, wide);
  while (d > 2 && Math.ceil(busiest / Math.max(1, Math.floor(wide / d))) * d > high) d -= 0.5;
  const across = Math.max(1, Math.floor(wide / d)), put: Line["put"] = [];
  for (const [n, list] of on) {
    const cols = Math.min(across, Math.max(1, Math.ceil(list.length * d / high)), list.length), left = (n - from + 0.5) * wide - cols * d / 2;
    list.forEach((m, i) => put.push({ m, x: left + (i % cols + 0.5) * d, y: (Math.floor(i / cols) + 0.5) * d }));
  }
  const mondays: number[] = [], weekends: [number, number][] = [];
  for (let k = from; k <= to; k++) { const wd = ((k + 4) % 7 + 7) % 7; if (wd === 1) mondays.push(k); if (wd === 6) weekends.push([k, Math.min(to, k + 1)]); else if (wd === 0 && k === from) weekends.push([k, k]); }
  return { from, to, d, put, mondays, weekends, tall: Math.max(...put.map((p) => p.y)) + d / 2 };
}
/** "3 ex-dates ahead, 6 just gone": what the page has, counted, in its title. */
export function actionsHeadline(ahead: number, gone: number, typed = false): string {
  const n = (k: number) => k.toLocaleString("en-IN"), days = (k: number) => `${n(k)} ex-date${k === 1 ? "" : "s"}`, back = typed ? "gone by" : "just gone";
  return ahead ? `${days(ahead)} ahead, ${gone ? n(gone) : "none"} ${back}` : gone ? `Nothing ahead, ${days(gone)} ${back}` : "No ex-dates in these days";
}

/** What an action does to a holder, as a fact in a line: a dividend says its share of the price (`pct`, already in words). */
export function means(kind: ActionKind, pct: string | null): string {
  switch (kind) {
    case "dividend": return pct ? `${pct} of the price now` : "No price to hold it against";
    case "bonus": case "split": return "The number of shares changes, not their worth together";
    case "buyback": return "The company offers holders a price for some of their shares";
    case "rights": return "Holders are offered new shares";
    default: return "Holders get shares of the business that is split off";
  }
}
