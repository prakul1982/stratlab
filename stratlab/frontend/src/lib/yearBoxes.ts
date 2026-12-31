import type { Kind, StatementRow, Statements } from "./companyTables";

/* The full analysis's picture (the owner's pick 43): every line of a company's stored statements as one small chart, a bar a year or a quarter. The same for every company
 * from its own lines: a lender, a US company and a company with three stored years each get the boxes their figures fill. */

export type BoxTone = "good" | "plain";
export interface YearBox { id: string; name: string; group: string; kind: Kind; worked: boolean; /** "plain": more of it is neither better nor worse (debt, costs, days) */ tone: BoxTone; values: (number | null)[]; /** its colour, the same on every company's page */ tint: YearTint }
export type YearTint = "blue" | "green" | "teal" | "orange" | "red" | "purple" | "gold" | "grey";

const PLAIN = /borrow|debt|liabilit|capex|expens|interest|depreciation|tax|days|payable|investing|financing activity|equity capital|gross npa|net npa|deposits/i;
/** What a box opens on, in this order, one of each: the first line of the company's own that fits. */
const FIRST: RegExp[] = [/^(sales|revenue)$/i, /^(operating profit|operating income|financing profit|ebitda)$/i, /^net (profit|income)$/i, /^(opm|operating margin|financing margin|ebitda margin)( %)?$/i, /^free cash flow$/i, /^(borrowings|debt)$/i,
  /^(roce|return on equity|roe)( %)?$/i, /^cash from operating activity$/i, /^(working capital days|eps.*)$/i];

/** A colour for each kind of measure (the owner's approved page, 30 Dec): sales blue, what is earned green, net profit and cash from operations teal, margins orange, debts red, returns purple, a share's own gold. */
const TINTS: [RegExp, YearTint][] = [[/margin|^opm|payout|tax/i, "orange"], [/borrow|debt|liabilit|npa/i, "red"], [/roce|roe|return on|capital employed/i, "purple"], [/^eps|per share|a share|dividend|book value/i, "gold"], [/^net (profit|income)|cash from operat/i, "teal"], [/operating (profit|income)|financing profit|ebitda|free cash|profit/i, "green"], [/sales|revenue|income/i, "blue"]];
export const yearTint = (label: string): YearTint => TINTS.find(([re]) => re.test(label))?.[1] ?? "grey";

const SAID: Record<string, string> = { OPM: "Operating margin", Capex: "Capital spending", CWIP: "Work in progress", "EPS (₹)": "Earnings a share", "EPS in Rs": "Earnings a share", "EPS in $": "Earnings a share", "CFO/OP": "Cash from operations to operating profit",
  "Cash from Operating Activity": "Cash from operations", "Cash from Investing Activity": "Cash from investing", "Cash from Financing Activity": "Cash from financing" };
/** A statement's own line in plain words: no per cent sign (the figure has it), no capitals inside, the short forms written out. */
export function lineName(label: string): string {
  const bare = label.replace(/\s*%$/, "").trim();
  return SAID[bare] ?? bare.split(" ").map((w, i) => (i === 0 || /[A-Z]{2}/.test(w) ? w : w.toLowerCase())).join(" ");
}

const has = (v: (number | null)[]) => v.filter((x) => x != null).length >= 2;
/** Every line that has figures for two periods or more, in the statements' own order, with the cash left after investing worked out where both its parts are stored. */
export function boxesOf(v: Statements, per: "years" | "quarters"): YearBox[] {
  const groups: { title: string; rows: StatementRow[] }[] = per === "quarters" ? (v.quarters ? [{ title: v.quarters.months === 6 ? "Half-years" : "Quarters", rows: v.quarters.rows }] : []) : v.sections.map((s) => ({ title: s.title, rows: s.rows }));
  const out: YearBox[] = [], seen = new Set<string>();
  const add = (r: StatementRow, group: string) => {
    if (!has(r.values) || seen.has(r.label)) return;
    seen.add(r.label);
    out.push({ id: r.label, name: lineName(r.label), group, kind: r.kind, worked: !!r.worked, tone: PLAIN.test(r.label) ? "plain" : "good", values: r.values, tint: yearTint(r.label) });
  };
  for (const g of groups) {
    for (const r of g.rows) add(r, g.title);
    const cash = g.rows.find((r) => /^cash from operating activity$/i.test(r.label)), spent = g.rows.find((r) => /^capex$/i.test(r.label));
    if (cash && spent && !g.rows.some((r) => /^free cash flow$/i.test(r.label)))
      add({ label: "Free cash flow", kind: "money", worked: true, values: cash.values.map((x, i) => (x == null || spent.values[i] == null ? null : x - Math.abs(spent.values[i]!))) }, g.title);
  }
  return out;
}

/** The nine a reader meets first: one of each kind of figure, then the lines after them until nine are drawn. */
export function firstNine(boxes: YearBox[], most = 9): string[] {
  const got = new Set<string>();
  for (const re of FIRST) { const b = boxes.find((x) => re.test(x.id) && !got.has(x.id)); if (b) got.add(b.id); }
  for (const b of boxes) if (got.size < most) got.add(b.id);
  return boxes.length <= most ? boxes.map((b) => b.id).sort((a, b) => order(got, a) - order(got, b)) : [...got].slice(0, most);
}
const order = (s: Set<string>, id: string) => [...s].indexOf(id);

export type Shown = "amount" | "change" | "share";
export const SHOWN: { value: Shown; label: string }[] = [{ value: "amount", label: "Amount" }, { value: "change", label: "Change on the year before" }, { value: "share", label: "Of each 100 of sales" }];

/** The same period a year before, by its own name ("Mar 2026" and "Mar 2025"), so a missing quarter never shifts the count. */
const yearBefore = (cols: string[]): number[] => cols.map((c) => { const m = /^(.*?)(\d{4})$/.exec(c); return m ? cols.indexOf(`${m[1]}${Number(m[2]) - 1}`) : -1; });

/** A line as it is shown: its figures, each against the same period a year before (a ratio by its points), or out of 100 of that period's sales. A change from nothing or
 * from a loss has no per cent, so it is left out rather than drawn as a leap. */
export function shownAs(b: Pick<YearBox, "kind" | "values">, how: Shown, sales: (number | null)[], cols: string[]): { values: (number | null)[]; unit: "own" | "pct" | "points" } | null {
  const ratio = b.kind === "pct" || b.kind === "ratio" || b.kind === "days";
  if (how === "amount") return { values: b.values, unit: "own" };
  if (how === "share") return b.kind === "money" ? { values: b.values.map((v, i) => (v == null || !sales[i] || sales[i]! <= 0 ? null : v / sales[i]! * 100)), unit: "pct" } : null;
  const was = yearBefore(cols);
  const values = b.values.map((v, i) => { const w = was[i] < 0 ? null : b.values[was[i]]; return v == null || w == null ? null : ratio ? v - w : w > 0 ? (v / w - 1) * 100 : null; });
  return { values, unit: b.kind === "pct" ? "points" : ratio ? "own" : "pct" };
}
export const salesOf = (boxes: YearBox[]): (number | null)[] => boxes.find((b) => /^(sales|revenue)$/i.test(b.id))?.values ?? [];

const WORDS = ["", "", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"];
/** "Twelve years, one measure in each box". */
export const boxesTitle = (n: number, per: string) => `${WORDS[n] ?? n} ${per}, one measure in each box`;
