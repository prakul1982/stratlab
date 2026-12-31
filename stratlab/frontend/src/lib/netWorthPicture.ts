/* Net worth's picture (Release 241): what is owned and what is owed as two bars to one scale, with the filters that also cut the table of assets. Pure, with unit tests. */
import { fits } from "../components/viz/chips";
import type { IconName, Tint } from "../components/kit/blocks/icons";
import { iconOfClass, tintOfClass } from "./owned";

export interface NwRow { id: string; kind: string; label: string; name: string; class?: string; value: number | null; basis: string }
export interface Block { id: string; name: string; value: number; tint: Tint; icon: IconName; /** the rows it is made of */ rows: string[]; /** left out by the filters, so drawn faint */ faint: boolean }

export const NW_VIEW = { show: "all", valued: "any", least: "0", blocks: "kinds", order: "size", hist: "", /** the order of the assets, the loans and the policies */ assets: "", loans: "", cover: "" };
/** What can be turned into cash within days, and what is held until retirement or a date: what each kind is, never how good it is. */
const WEEK = ["stocks_in", "stocks_us", "mf", "cash", "crypto"], LOCKED = ["epf", "ppf", "nps"], SHARES = ["stocks_in", "stocks_us", "mf"], GROUPS: Record<string, string[]> = { shares: SHARES, week: WEEK, deposits: ["deposits"], locked: LOCKED, gold: ["gold", "sgb"], rest: ["property", "crypto", "other"] };
export const NW_SHOW: [string, string][] = [["all", "Everything"], ["shares", "Shares and funds"], ["week", "Can be sold this week"], ["deposits", "Deposits"], ["locked", "Locked away"], ["gold", "Gold"], ["rest", "Property and the rest"]];
export const NW_VALUED: [string, string][] = [["any", "Any way"], ["market", "At a market price"], ["worked", "Worked out"], ["entered", "As you entered it"]];
/** How much one entry is worth, or any amount typed. */
export const NW_LEAST: [string, string][] = [["0", "Any amount"], ["100000", "₹1 lakh or more"], ["500000", "₹5 lakh or more"], ["1000000", "₹10 lakh or more"], ["5000000", "₹50 lakh or more"]];
export const NW_BLOCKS: [string, string][] = [["kinds", "A kind"], ["entries", "Each entry"]], NW_ORDER: [string, string][] = [["size", "Largest first"], ["page", "As in the table"]];
const NAMES: Record<string, string> = { stocks_in: "Indian shares", stocks_us: "US shares", mf: "Mutual funds", epf: "EPF", ppf: "PPF", nps: "NPS", deposits: "Deposits", gold: "Gold", sgb: "Gold bonds", cash: "Savings", property: "Property", crypto: "Crypto", other: "Other" };
const classOf = (r: NwRow) => r.class ?? r.kind;

/** Whether an asset passes the filters: the picture and the table of assets ask the same question. */
export function assetFits(r: NwRow, f: { show: string; valued: string; least?: string }): boolean {
  if (f.show !== "all" && !(GROUPS[f.show] ?? []).includes(classOf(r))) return false;
  if (f.least && f.least !== "0" && !fits(f.least, r.value)) return false;
  if (f.valued === "market") return r.basis === "market price";
  if (f.valued === "entered") return r.basis === "as entered" || r.basis === "your price";
  if (f.valued === "worked") return !["market price", "as entered", "your price"].includes(r.basis);
  return true;
}

/** The blocks of what is owned: a kind each, or an entry each. One with no value yet is left out. */
export function ownBlocks(rows: NwRow[], f: typeof NW_VIEW): Block[] {
  const out: Block[] = [];
  for (const r of rows) {
    if (!r.value || r.value <= 0) continue;
    const c = classOf(r), fits = assetFits(r, f), key = f.blocks === "entries" ? r.id : `${c}${fits ? "" : "·"}`, had = out.find((b) => b.id === key);
    if (had) { had.value += r.value; had.rows.push(r.id); } else out.push({ id: key, name: f.blocks === "entries" ? r.name.replace(/^My Holdings: /, "") : NAMES[c] ?? r.label, value: r.value, tint: tintOfClass(c), icon: iconOfClass(c), rows: [r.id], faint: !fits });
  }
  return f.order === "size" ? out.sort((a, b) => Number(a.faint) - Number(b.faint) || b.value - a.value) : out;
}
export const oweBlocks = (rows: NwRow[]): Block[] => rows.filter((r) => (r.value ?? 0) > 0).map((r) => ({ id: r.id, name: r.name, value: r.value!, tint: tintOfClass("loan"), icon: iconOfClass("loan"), rows: [r.id], faint: false })).sort((a, b) => b.value - a.value);

export interface NwFacts { picked: number; shares: number; week: number; locked: number }
/** The sums under the bars: what is picked by the filters, and the shares, the sellable and the locked parts of all of it. */
export function nwFacts(rows: NwRow[], f: { show: string; valued: string; least?: string }): NwFacts {
  const sum = (test: (r: NwRow) => boolean) => rows.reduce((s, r) => s + ((r.value ?? 0) > 0 && test(r) ? r.value! : 0), 0), one = (list: string[]) => sum((r) => list.includes(classOf(r)));
  return { picked: sum((r) => assetFits(r, f)), shares: one(SHARES), week: one(WEEK), locked: one(LOCKED) };
}

export interface Soon { id: string; name: string; what: string; value: number; tint: Tint }
/** How soon what is owned can be used: every kind falls in one row, so the rows add up to what is owned. Gold, property and what else has no day to wait for are the
 *  fourth row, there only when something is. Each class is rounded to the rupee first, as the server's own total is, so the rows meet that total to the rupee. */
export function soonRows(rows: NwRow[]): Soon[] {
  const by = new Map<string, number>(), dated = ["deposits"]; for (const r of rows) if ((r.value ?? 0) > 0) by.set(classOf(r), (by.get(classOf(r)) ?? 0) + r.value!);
  const sum = (test: (c: string) => boolean) => [...by].reduce((s, [c, v]) => s + (test(c) ? Math.round(v) : 0), 0);
  const sell = sum((c) => ![...WEEK, ...LOCKED, ...dated].includes(c));
  return [{ id: "week", name: "This week", what: `shares, funds, savings${(by.get("crypto") ?? 0) > 0 ? ", crypto" : ""}`, value: sum((c) => WEEK.includes(c)), tint: "blue" }, { id: "matures", name: "When it matures", what: "deposits", value: sum((c) => dated.includes(c)), tint: "gold" },
    { id: "locked", name: "Locked away", what: "provident funds and NPS", value: sum((c) => LOCKED.includes(c)), tint: "green" }, ...(sell > 0 ? [{ id: "sell", name: "Has to be sold first", what: "gold, property and other", value: sell, tint: "orange" as const }] : [])];
}
