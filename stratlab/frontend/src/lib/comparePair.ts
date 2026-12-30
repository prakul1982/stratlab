import type { IconName, Tint } from "../components/kit/blocks";
import { compareRows, type CompareRow } from "./comparePicture";
import { bigMoney } from "./format";
import type { Company } from "./research";
/* Two companies side by side (picture 98): the few figures that say what each is, drawn as facing bars, and where they differ in plain words worked out from those same
 * figures. Pure, with unit tests. */
const FIRST = ["cap", "revenue", "Net margin", "EBITDA margin", "P/E", "P/B", "ROE", "ROCE", "Div yield", "Total debt / equity", "Gross NPA", "CET1 ratio"];
const TIMES: [RegExp, number][] = [[/cr/i, 1e7], [/lakh/i, 1e5], [/b(n|illion)?\b/i, 1e9], [/m(n|illion)?\b/i, 1e6]];

/** The latest year's revenue both have, as the company page's yearly bars hold it; null when their years differ or either has none. */
export function revenueRow(cs: Company[]): CompareRow | null {
  const last = cs.map((c) => c.trend?.revenue?.filter((p) => p.v != null).slice(-1)[0] ?? null);
  if (last.some((p) => !p) || new Set(last.map((p) => p!.y)).size > 1) return null;
  return { id: "revenue", group: "Size", name: "Revenue", cells: cs.map((c, i) => { const v = last[i]!.v! * (TIMES.find(([t]) => t.test(c.trend!.unit))?.[1] ?? 1); return { value: v, text: bigMoney(v, c.currency), note: `Year ${last[i]!.y}` }; }) };
}
/** The rows drawn: only what both have, in the order a reader asks (how big, how much it keeps, what it costs, what it earns on its money, what it pays). */
export function pairRows(cs: Company[]): CompareRow[] {
  const all = [...compareRows(cs), revenueRow(cs)].filter((r): r is CompareRow => !!r && r.cells.every((c) => c?.value != null));
  return FIRST.flatMap((want) => all.find((r) => r.id === want || r.id.endsWith(` · ${want}`)) ?? []);
}

export interface PairWord { icon: IconName; tint: Tint; title: string; line: string }
const ROLE: [RegExp, Omit<PairWord, "line">][] = [
  [/p\/e|p\/b|valu|price|cheap|expensive|multiple|book|yield|dividend/i, { icon: "compass", tint: "orange", title: "Price" }],
  [/debt|borrow|leverag|loan|npa|balance sheet|capital ratio/i, { icon: "scale", tint: "gold", title: "Debt and safety" }],
  [/grow|grew|cagr|faster|slower/i, { icon: "line", tint: "teal", title: "Growth" }],
  [/margin|profit|roe\b|roce|return on|earns|efficien/i, { icon: "pulse", tint: "green", title: "Profit" }],
  [/market (cap|value)|revenue|sales|size|larger|bigger|smaller/i, { icon: "wallet", tint: "blue", title: "Size" }],
  [/promoter|holder|fund|own/i, { icon: "people", tint: "purple", title: "Owners" }]];
/** What one line of the AI's read is about, by its own first words that say so. */
export function aboutLine(line: string): PairWord {
  const at = ROLE.map(([t, r]) => ({ r, i: line.search(t) })).filter((x) => x.i >= 0).sort((a, b) => a.i - b.i)[0];
  return { ...(at?.r ?? { icon: "list", tint: "grey", title: "Also" }), line };
}

const times = (x: number) => `${x < 10 ? x.toFixed(1) : Math.round(x).toLocaleString("en-IN")} times`;
/** Where they differ in size, profit and price, from the figures alone; a figure either lacks, or below nothing, says nothing. */
export function pairWords(rows: CompareRow[], names: [string, string], coin: "₹" | "$"): PairWord[] {
  const get = (id: string) => { const r = rows.find((x) => x.id === id || x.id.endsWith(` · ${id}`)); return r && r.cells.every((c) => c?.value != null) ? { v: r.cells.map((c) => c!.value!), t: r.cells.map((c) => c!.text) } : null; };
  const out: PairWord[] = [], say = (k: number, line: string) => out.push({ ...ROLE[k][1], line });
  const worth = get("cap"), sales = get("revenue");
  if (sales && Math.min(...sales.v) > 0) {
    const hi = sales.v[0] >= sales.v[1] ? 0 : 1, x = sales.v[hi] / sales.v[1 - hi];
    let more = "";
    if (worth && Math.min(...worth.v) > 0) { const w = worth.v[hi] / worth.v[1 - hi]; more = w >= 1 ? `, and is worth ${w >= 2 ? times(w) + " as much" : `${Math.round((w - 1) * 100)}% more`}` : `, but is worth ${Math.round((1 - w) * 100)}% less`; }
    say(4, x < 1.05 ? `Their revenue is about the same: ${sales.t[0]} and ${sales.t[1]}.` : `${names[hi]} earns ${times(x)} ${names[1 - hi]}’s revenue${more}.`);
  } else if (worth && Math.min(...worth.v) > 0) { const hi = worth.v[0] >= worth.v[1] ? 0 : 1, x = worth.v[hi] / worth.v[1 - hi]; say(4, x < 1.05 ? `The market values them about the same: ${worth.t[0]} and ${worth.t[1]}.` : `The market values ${names[hi]} at ${worth.t[hi]}, ${times(x)} ${names[1 - hi]}’s ${worth.t[1 - hi]}.`); }
  const net = get("Net margin") ?? get("EBITDA margin"), before = !get("Net margin");
  if (net && Math.min(...net.v) > 0) { const hi = net.v[0] >= net.v[1] ? 0 : 1, m = (v: number) => `${coin}${v.toFixed(2)}`; say(3, net.t[0] === net.t[1] ? `Each keeps ${m(net.v[0])} of every ${coin}100 it sells${before ? ", before interest, tax and wear" : ""}.` : `${names[hi]} keeps ${m(net.v[hi])} of every ${coin}100 it sells${before ? " before interest, tax and wear" : ""}, against ${m(net.v[1 - hi])}.`); }
  const pe = get("P/E");
  if (pe && Math.min(...pe.v) > 0) { const hi = pe.v[0] >= pe.v[1] ? 0 : 1, x = (v: number) => `${v.toFixed(1)} times`; say(0, pe.t[0] === pe.t[1] ? `Both cost ${x(pe.v[0])} a year’s profit.` : `${names[hi]} costs more for each ${coin === "₹" ? "rupee" : "dollar"} of profit: ${x(pe.v[hi])} it, against ${pe.v[1 - hi].toFixed(1)}.`); }
  return out;
}
