/* The corporate actions page's days (the redesign, picture 93): every ex-date gone by and ahead, a box a day with a mark an action. Pure, so the unit tests can read it. */
import { dayIso, dayNo } from "./ipoView";
import type { ActionKind } from "../components/CorpActions";

export interface ActionMark { id: string; symbol: string; name: string | null; kind: ActionKind; text: string; ex_date: string; record_date?: string | null; mine?: boolean }
export const CORP_VIEW = { size: "", sector: "", index: "", fo: "", on: "", sort: "date", kind: "", least: "", cols: "", co: "", yr: "", rk: "" };
/** The choices that narrow the page: not the order, the columns, or the company whose whole record is open. */
export const CORP_FILTERS = ["size", "sector", "index", "fo", "on", "kind", "least"] as const;

/** The order the kinds stand in on a day. */
export const KIND_ORDER: ActionKind[] = ["dividend", "bonus", "split", "buyback", "rights", "demerger"];
export interface DayBox { date: string; day: number; weekend: boolean; /** a day outside the run, there to fill its week */ out: boolean; /** the first box, or a month's first day: it says its month */ month: boolean;
  acts: ActionMark[]; /** each kind once with its count, or a mark an action when the day has few */ marks: { kind: ActionKind; n: number }[] }
/** Every day from the first ex-date to the last, today always in it, a box a day: one row when they fit `across`, else whole weeks from Monday, one or two to a row. */
export function actionDays(marks: ActionMark[], today: string, across: number): { cols: number; weeks: boolean; days: DayBox[] } | null {
  if (!marks.length || across < 1) return null;
  const at = marks.map((m) => dayNo(m.ex_date)), now = dayNo(today), first = Math.min(now, ...at), last = Math.max(now, ...at), run = last - first + 1;
  const weeks = run > across, cols = weeks ? Math.max(1, Math.min(2, Math.floor(across / 7))) * 7 : run, back = (n: number) => (((n + 3) % 7) + 7) % 7;      // how many days a day is past its Monday
  const from = weeks ? first - back(first) : first, to = weeks ? from + Math.ceil((last - from + 1) / cols) * cols - 1 : last;
  const on = new Map<number, ActionMark[]>();
  marks.forEach((m, i) => on.set(at[i], [...(on.get(at[i]) ?? []), m]));
  const days = Array.from({ length: to - from + 1 }, (_, i): DayBox => {
    const n = from + i, date = dayIso(n), acts = [...(on.get(n) ?? [])].sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind));
    const few = acts.length <= 3, kinds = KIND_ORDER.map((kind) => ({ kind, n: acts.filter((a) => a.kind === kind).length })).filter((k) => k.n);
    return { date, day: +date.slice(8), weekend: back(n) > 4, out: n < first || n > last, month: i === 0 || date.endsWith("-01"), acts, marks: few ? acts.map((a) => ({ kind: a.kind, n: 1 })) : kinds };
  });
  return { cols, weeks, days };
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
    case "bonus": case "split": return "Worth together stays the same";
    case "buyback": return "Offered for some of the shares held";
    case "rights": return "Holders are offered new shares";
    default: return "Holders get shares of the part split off";
  }
}
