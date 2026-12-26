import { fits } from "../components/viz/chips";
import type { CostOut, MtfMarket, MtfRow } from "./stockDesks";
import { TYPED } from "./viewState";

/* Margin funding (/invest/margin-funding): the page's choices, the market's book by day, week or month, and what a share's move does to a reader's own money
 * once the borrowing is paid for. Tested in unit/viz241b.test.mjs. */

export const MARGIN_VIEW = { s: "", range: "", show: "end", by: "day", who: "", part: "", lent: "", d30: "", step: "10", cols: "", mycols: "" };
export const MARGIN_FILTERS = ["s", "range", "show", "by", "who", "part", "lent", "d30"] as const;
export type BookKey = "end" | "fresh" | "liquidated" | "net";
export type BookStep = "day" | "week" | "month";
export const SHOWS: { value: BookKey; label: string }[] = [{ value: "end", label: "Money lent in all" }, { value: "fresh", label: "New lending" }, { value: "liquidated", label: "Paid back" }, { value: "net", label: "New less paid back" }];
export const STEPS: { value: BookStep; label: string }[] = [{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }];
export const OWN = [{ value: "", label: "Holdings and watchlist" }, { value: "held", label: "You hold" }, { value: "watch", label: "On your watchlist" }];
export const PARTS = [{ value: "", label: "Any" }, { value: "c:0.5..", label: "0.5% or more" }, { value: "c:1..", label: "1% or more" }, { value: "c:2..", label: "2% or more" }];
export const LENTS = [{ value: "", label: "Any" }, { value: "c:100..", label: "₹100 cr or more" }, { value: "c:500..", label: "₹500 cr or more" }, { value: "c:1000..", label: "₹1,000 cr or more" }];
export const CHANGES = [{ value: "", label: "Any" }, { value: "c:0..", label: "Up or level" }, { value: "c:10..", label: "Up 10% or more" }, { value: "c:..-10", label: "Down 10% or more" }];
export const MOVES = [{ value: "5", label: "5%" }, { value: "10", label: "10%" }, { value: "20", label: "20%" }];
export const MARGIN_ALLOWED = { show: SHOWS.map((o) => o.value), by: STEPS.map((o) => o.value), who: OWN.map((o) => o.value), part: [...PARTS.map((o) => o.value), TYPED], lent: [...LENTS.map((o) => o.value), TYPED],
  d30: [...CHANGES.map((o) => o.value), TYPED], step: [...MOVES.map((o) => o.value), TYPED] };

type Point = NonNullable<MtfMarket["history"]>[number];
export interface BookRow { day: string; from: string; days: number; end: number; fresh: number | null; liquidated: number | null; net: number | null }
const monday = (day: string) => { const d = new Date(`${day}T00:00:00Z`); return new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10); };
const sum = (xs: (number | null)[]) => (xs.every((x) => x != null) ? Math.round(xs.reduce<number>((n, x) => n + x!, 0) * 100) / 100 : null);
/** The book by day, or by week or month: what was lent in all at its last day's end, and its days' new lending and paid back added up (none when a day lacks it). */
export function bookRows(points: Point[], by: BookStep): BookRow[] {
  const groups: Point[][] = [];
  let was = "";
  for (const p of points) {
    const k = by === "day" ? p.day : by === "week" ? monday(p.day) : p.day.slice(0, 7);
    if (k === was) groups[groups.length - 1].push(p); else groups.push([p]);
    was = k;
  }
  return groups.map((g) => {
    const last = g[g.length - 1], fresh = sum(g.map((p) => p.fresh)), liquidated = sum(g.map((p) => p.liquidated));
    return { day: last.day, from: g[0].day, days: g.length, end: last.end, fresh, liquidated, net: fresh == null || liquidated == null ? null : Math.round((fresh - liquidated) * 100) / 100 };
  });
}

/** How the newest amount compares with the first: "5.1 times what it was", "14% more than", "8% less than". */
export function against(first: number | null | undefined, last: number | null | undefined): string | null {
  if (!first || !last) return null;
  const x = last / first, p = Math.round(Math.abs(x - 1) * 100);
  return x >= 1.95 ? `${x.toFixed(1)} times what it was` : p === 0 ? "about the same as" : `${p}% ${x > 1 ? "more" : "less"} than`;
}

export const filterOwn = (rows: MtfRow[], f: typeof MARGIN_VIEW): MtfRow[] =>
  rows.filter((r) => (!f.who || (f.who === "held" ? !!r.held : !!r.watched)) && fits(f.part, r.pct_shares) && fits(f.lent, r.crore) && fits(f.d30, r.d30?.pct));

/** What five moves of the share's price, a step apart, do to the reader's own money after the interest and charges worked out: the same sum as the server's for a price now. */
export function moneyAfter(out: Pick<CostOut, "value" | "own" | "costs">, step: number): { move: number; rupees: number; pct: number }[] {
  return [-2, -1, 0, 1, 2].map((n) => { const move = n * step, rupees = out.value * move / 100 - out.costs; return { move, rupees, pct: rupees / out.own * 100 }; });
}
