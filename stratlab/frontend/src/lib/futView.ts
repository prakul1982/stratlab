/* The stock futures desk's choices and sums (web249, page 67): what a filter keeps, whose open interest is read, and where a stock stands in the picture. No React; checked
 * in unit/fut-view.test.mjs. */
import { fits } from "../components/viz/chips";
import { TYPED } from "./viewState";
import type { Buildup, FutRow } from "./stockDesks";

export const FUT_VIEW = { s: "", b: "", m: "", sector: "", month: "", ban: "", q: "", pc: "", oc: "", r: "", ba: "", days: "", across: "pc", up: "oc", size: "m", colour: "", cols: "" };
export const FUT_FILTERS = ["b", "m", "sector", "month", "ban", "q", "pc", "oc", "r", "ba", "days"] as const;
export type FutView = typeof FUT_VIEW;
export const BUILDUPS: Buildup[] = ["LB", "SB", "SC", "LU"];
/** The four kinds in plain words (30 Dec 2026, the approved page); the market's own names for them are the server's labels, said in the "i", in a stock's own card and under Where the numbers come from. */
export const KIND: Record<Buildup, string> = { LB: "New buying", SB: "New selling", SC: "Sellers leaving", LU: "Buyers leaving" };
/** What each did on the day, under its name. */
export const DID: Record<Buildup, string> = { LB: "price up, contracts up", SB: "price down, contracts up", SC: "price up, contracts down", LU: "price down, contracts down" };

const o = (value: string, label: string) => ({ value, label });
export const LIMIT = [o("", "Any"), o("95", "95% or more"), o("80", "80% or more"), o("50", "50% or more"), o("c:..50", "Up to 50%")];
export const BAN = [o("", "Any"), o("in", "In the ban"), o("out", "Not in it")];
export const MOVED = [o("", "Any"), o("c:2..", "Up 2% or more"), o("c:0.01..", "Up"), o("c:..-0.01", "Down"), o("c:..-2", "Down 2% or more")];
export const LATER = [o("", "Any"), o("50", "50% or more"), o("25", "25% or more"), o("c:..25", "Up to 25%")];
export const YEARLY = [o("", "Any"), o("c:0.01..", "Over the share price"), o("c:..-0.01", "Under the share price"), o("10", "10% a year or more")];
export const ROW = [o("", "Any"), o("2", "2 or more"), o("3", "3 or more"), o("5", "5 or more")];

/** A stock's measures, for an axis, a circle's size or a column. */
export type Measure = "pc" | "oc" | "m" | "r" | "bp" | "ba" | "streak" | "value" | "vol";
export const MEASURES = [o("pc", "Price change"), o("oc", "Open contracts"), o("m", "Limit used"), o("r", "Later months"), o("bp", "Over spot"), o("ba", "Over spot, a year"), o("streak", "Days in a row"), o("value", "Worth of open contracts"), o("vol", "Volume")];
export const SIZES = [o("m", "Limit used"), o("value", "Worth of open contracts"), o("vol", "Volume"), o("", "All alike")];
export const COLOURS = [o("", "Kind"), o("limit", "Limit used"), o("spot", "Over or under spot")];
/** Measured on a scale of multiples: a stock's open interest is worth a hundred times another's. */
export const LOGS: Measure[] = ["value", "vol"];
export const FUT_ALLOWED = { m: ["", "95", "80", "50", TYPED], pc: ["", TYPED], oc: ["", TYPED], r: ["", "50", "25", TYPED], ba: ["", "10", TYPED], days: ["", "2", "3", "5", TYPED], month: ["", "near", "next", "far", "week"], ban: ["", "in", "out"], b: ["", ...BUILDUPS],
  across: MEASURES.map((x) => x.value), up: MEASURES.map((x) => x.value), size: SIZES.map((x) => x.value), colour: COLOURS.map((x) => x.value) };

/** The market's term for the day's price and open interest together, by the desk's own rule (backend stock_futures.buildup). */
export const buildupOf = (pc: number | null | undefined, oc: number | null | undefined): Buildup | null => (!pc || !oc ? null : oc > 0 ? (pc > 0 ? "LB" : "SB") : pc > 0 ? "SC" : "LU");

const MONTH = { near: ["n", "nc"], next: ["x", "xc"], far: ["f", "fc"] } as const;
/** The stocks with one month's open interest instead of every month's: its amount, its change on the day, and so its buildup. The days in a row are only counted over
 * every month together. */
export const inMonth = (rows: FutRow[], month: string): FutRow[] => {
  const k = MONTH[month as keyof typeof MONTH];
  return !k ? rows : rows.map((r) => { const oc = r[k[1]] ?? null; return { ...r, oi: r[k[0]], oc, b: buildupOf(r.pc, oc), streak: null }; });
};
/** "29 Dec, near": the months a stock's open interest is held in; the next one has its day only while the near one expires. */
export function monthsOf(rows: FutRow[], day: (iso: string) => string): { value: string; label: string }[] {
  const e = new Set(rows.map((r) => r.e)), near = e.size === 1 && rows[0]?.e ? `${day(rows[0].e)}, near` : "Near month", week = rows.filter((r) => r.roll_window).length;
  return [o("", "Every month"), o("near", near), o("next", "Next month"), o("far", "Later month"), ...(week && week < rows.length ? [o("week", `In their expiry week (${week})`)] : [])];
}

export const banned = (r: FutRow) => r.ban_next || r.ban_now;
/** What the filters leave, of rows already read in the chosen month. */
export const keptFut = (rows: FutRow[], f: FutView): FutRow[] => {
  const q = f.q.trim().toUpperCase();
  return rows.filter((r) => (!q || r.symbol.includes(q)) && (!f.b || r.b === f.b) && fits(f.m, r.m) && (!f.sector || r.sector === f.sector) && (f.month !== "week" || r.roll_window)
    && (!f.ban || banned(r) === (f.ban === "in")) && fits(f.pc, r.pc) && fits(f.oc, r.oc) && fits(f.r, r.r) && fits(f.ba, r.ba) && fits(f.days, r.streak));
};

export const measureOf = (r: FutRow, k: string): number | null => (k === "value" ? (r.oi != null && r.px != null ? r.oi * r.px : null) : ((r as unknown as Record<string, number | null>)[k] ?? null));
export const toneOf = (r: FutRow, colour: string, ban: number, watch: number): string =>
  colour === "limit" ? (r.m == null ? "flat" : r.m >= ban ? "down" : r.m >= watch ? "s2" : r.m >= 50 ? "s3" : "s1")
    : colour === "spot" ? (!r.bp ? "flat" : r.bp > 0 ? "up" : "down") : !r.b ? "flat" : { LB: "up", SB: "down", SC: "s1", LU: "s2" }[r.b];
export const keysOf = (rows: FutRow[], colour: string, labels: Record<Buildup, string>, ban: number, watch: number): { tone: string; name: string }[] => {
  const all = colour === "limit" ? [{ tone: "down", name: `${ban}% or more` }, { tone: "s2", name: `${watch}% to ${ban}%` }, { tone: "s3", name: `50% to ${watch}%` }, { tone: "s1", name: "Under 50%" }, { tone: "flat", name: "No limit published" }]
    : colour === "spot" ? [{ tone: "up", name: "Over the share price" }, { tone: "down", name: "Under it" }, { tone: "flat", name: "Level with it" }]
      : [...BUILDUPS.map((b) => ({ tone: toneOf({ b } as FutRow, "", ban, watch), name: labels[b] })), { tone: "flat", name: "No change" }];
  const on = new Set(rows.map((r) => toneOf(r, colour, ban, watch)));
  return all.filter((k) => on.has(k.tone));
};

export const tally = (rows: FutRow[]) => Object.fromEntries(BUILDUPS.map((b) => [b, rows.filter((r) => r.b === b).length])) as Record<Buildup, number>;
const SAID: Record<Buildup, string> = { LB: "rose while contracts were added", SB: "fell while contracts were added", SC: "rose while contracts were closed", LU: "fell while contracts were closed" };
/** The page's first sentence: the busiest corner of the day, when one is the busiest. */
export function futLine(rows: FutRow[], day: string): string {
  const n = tally(rows), top = [...BUILDUPS].sort((a, b) => n[b] - n[a]), first = n[top[0]];
  return !first ? `${rows.length} share${rows.length === 1 ? "" : "s"} on ${day}` : first === n[top[1]] ? `As many shares ${SAID[top[0]]} as ${SAID[top[1]]}: ${first} each` : `${first} share${first === 1 ? "" : "s"} ${SAID[top[0]]}, the busiest corner`;
}
export const futParams = (f: FutView): Record<string, string> => Object.fromEntries(FUT_FILTERS.filter((k) => f[k]).map((k) => [k, f[k]]));
/** What a saved set of filters showed: each stock, and how many. */
export const futSnap = (rows: FutRow[]) => ({ rows: Object.fromEntries(rows.map((r) => [r.symbol, [r.symbol, null] as [string, null]])), figures: { stocks: rows.length } });
/** A saved set's filters, as the page reads them. */
export const futFrom = (p: Record<string, string>): FutView => ({ ...FUT_VIEW, ...Object.fromEntries(FUT_FILTERS.filter((k) => p[k]).map((k) => [k, p[k]])) });
/** How a saved set names itself: "Kind New selling, limit used 80% or more". */
export const futName = (chips: { label: string; value: string }[]) => (chips.length ? chips.map((c) => `${c.label} ${c.value}`).join(", ").slice(0, 80) : "Every stock's futures");
