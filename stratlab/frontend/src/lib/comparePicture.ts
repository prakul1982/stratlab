/* The Compare page's picture (Release 241): each figure the companies share as facing bars, their prices from one start, and one plain line on how they differ, worked
 * out from the figures. Pure, with unit tests. */
import type { Company, MetricItem } from "./research";
import { bigMoney } from "./format";
import { metricText } from "./researchFormat";
import { plainMeasure } from "./companyView";

export interface CompareRow { id: string; group: string; name: string; /** a company each, in the order picked; null when it has no such figure */ cells: ({ value: number | null; text: string; note?: string } | null)[] }

const MAIN: [RegExp, RegExp][] = [[/^Valuation$/, /^P\/E$/], [/./, /^EBITDA margin$/], [/./, /^Operating margin$/], [/./, /^Net margin$/], [/./, /^ROE$/], [/./, /^ROCE$/], [/^(Sales|Revenue) growth$/, /^Latest YoY$/], [/./, /^Revenue YoY$/],
  [/^(Sales|Revenue) growth$/, /^5Y CAGR$/], [/^Profit growth$/, /^5Y CAGR$/], [/./, /^Div yield$/], [/./, /^Total debt \/ equity$/], [/./, /^Gross NPA$/], [/./, /^CET1 ratio$/]];
const WORDS: Record<string, string> = { ROE: "Return on equity", ROCE: "Return on capital", ROA: "Return on assets", "Div yield": "Dividend yield", "Total debt / equity": "Debt to equity", "Revenue YoY": "Revenue growth, last 12 months", "EPS YoY": "Earnings a share growth, last 12 months", "Fwd P/E": "P/E on next year's estimates",
  "P/B": "Price to book", "P/S": "Price to sales", "Gross NPA": "Gross bad loans", "Net NPA": "Net bad loans", "CET1 ratio": "Core capital (CET1)" };

/** A figure's name on its own, away from its section: "5Y CAGR" under Sales growth is "Sales growth, 5 years a year". */
export function measureName(group: string, label: string): string {
  const y = label.match(/^(\d+)Y(?: CAGR)?$/), head = group.replace(/ CAGR$/, "").replace(/^Stock price$/, "Share price");
  if (y) return `${head}, ${y[1]} year${y[1] === "1" ? "" : "s a year"}`;
  if (label === "Latest YoY") return `${head}, latest quarter`;
  if (WORDS[label]) return WORDS[label];
  // a US page's own short labels ("Revenue 3Y", "EPS TTM", "1Y return") in the company page's plain words: the same figure has one name on both (31 Dec 2026)
  const plain = plainMeasure(label, group);
  return /, \d+ years$/.test(plain) ? `${plain} a year` : plain;
}

const cap = (cs: Company[]): CompareRow => ({ id: "cap", group: "Size", name: "Market value", cells: cs.map((c) => (c.market_cap == null ? null : { value: c.market_cap, text: bigMoney(c.market_cap, c.currency) })) });

/** Every figure any of them has, in the company page's own order, the market value first. */
export function compareRows(cs: Company[]): CompareRow[] {
  const seen = new Map<string, CompareRow>();
  cs.forEach((c, k) => c.metrics.forEach((g) => g.items.forEach((m: MetricItem) => {
    const id = `${g.title} · ${m.label}`;
    const row = seen.get(id) ?? { id, group: g.title, name: measureName(g.title, m.label), cells: cs.map(() => null) };
    row.cells[k] = m.value == null && !m.text ? null : { value: m.value ?? null, text: `${metricText(m, c.currency)}${m.unit === "x" && m.value != null ? "x" : ""}`, note: (m as { note?: string }).note || undefined };
    seen.set(id, row);
  })));
  // "latest quarter" only when every company's figure is a quarter's: a small company files by half-years, one without quarters by the year (the notes name the period)
  const lately = (note?: string) => (/^Half-year to /.test(note ?? "") ? "half-year" : /^Year to /.test(note ?? "") ? "year" : "quarter");
  for (const r of seen.values()) if (r.name.endsWith(", latest quarter")) {
    const of = new Set(r.cells.flatMap((x) => (x?.value == null ? [] : [lately(x.note)])));
    r.name = r.name.replace(/quarter$/, of.size === 1 ? [...of][0] : of.size ? "results" : "quarter");
  }
  return [cap(cs), ...seen.values()].filter((r) => r.cells.some((x) => x?.value != null));
}

const isMain = (r: CompareRow) => r.id === "cap" || MAIN.some(([g, l]) => { const [group, label] = r.id.split(" · "); return g.test(group) && l.test(label); });
/** How far apart they are, as a share of the largest: what "widest gap first" sorts by. */
export function gapOf(r: CompareRow): number {
  const v = r.cells.flatMap((c) => (c?.value == null ? [] : [c.value]));
  if (v.length < 2) return -1;
  const top = Math.max(...v.map(Math.abs));
  return top ? (Math.max(...v) - Math.min(...v)) / top : 0;
}

/** The rows a choice of measures shows: the main ones (twelve at most, and only what two of them have), every one, or one section. */
export function pickRows(rows: CompareRow[], which: string, order: string): CompareRow[] {
  const two = (r: CompareRow) => r.cells.filter((c) => c?.value != null).length >= 2;
  let out = which === "all" ? rows : which === "main" ? rows.filter((r) => isMain(r) && two(r)) : rows.filter((r) => r.group === which);
  if (which === "main") {          // one margin is enough where a company has several
    const has = (n: string) => out.some((r) => r.name === n);
    out = out.filter((r) => !(r.name === "Operating margin" && has("EBITDA margin")) && !(r.name === "Net margin" && (has("EBITDA margin") || has("Operating margin")))).slice(0, 12);
  }
  return order === "gap" ? [...out].sort((a, b) => gapOf(b) - gapOf(a)) : out;
}

/** Each bar's length, 0 to 1, against the longest of its row; and which is the highest figure (none when two read the same). */
export function barsOf(r: CompareRow): { len: number; top: boolean; minus: boolean }[] {
  const v = r.cells.map((c) => c?.value ?? null), most = Math.max(0, ...v.map((x) => Math.abs(x ?? 0)));
  const real = v.filter((x): x is number => x != null), hi = Math.max(...real);
  const best = r.cells.find((c) => c?.value === hi)?.text, ahead = r.cells.filter((c) => c?.value != null && c.text === best).length === 1;      // two that read the same are level, whatever is behind the last decimal
  return v.map((x) => ({ len: x == null || !most ? 0 : Math.abs(x) / most, top: x != null && x === hi && ahead, minus: (x ?? 0) < 0 }));
}

const join = (xs: string[]) => (xs.length < 2 ? xs[0] ?? "" : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
/** One plain line on how they differ, from the figures alone: who earns more on sales and capital, who grew faster, who yields more. No judgement of either. */
export function howTheyDiffer(cs: Company[], names: string[]): string {
  const rows = compareRows(cs), coin = cs[0]?.currency === "USD" ? "dollar" : "rupee", many = cs.length > 2;
  const lead = (test: (r: CompareRow) => boolean) => { const r = rows.find((x) => test(x) && x.cells.filter((c) => c?.value != null).length === cs.length); return r ? barsOf(r).findIndex((b) => b.top) : -1; };
  const margin = ["EBITDA margin", "Operating margin", "Net margin"].map((n) => lead((r) => r.name === n)).find((i) => i >= 0) ?? -1;
  const capital = ["Return on capital", "Return on equity"].map((n) => lead((r) => r.name === n)).find((i) => i >= 0) ?? -1;
  const said = cs.map((): string[] => []);
  if (margin >= 0 && margin === capital) said[margin].push(`earns ${many ? "the most" : "more"} on each ${coin} of sales and capital`);
  else { if (margin >= 0) said[margin].push(`earns ${many ? "the most" : "more"} on each ${coin} of sales`); if (capital >= 0) said[capital].push(`earns ${many ? "the most" : "more"} on its capital`); }
  const five = lead((r) => /^(Sales|Revenue) growth, 5 years a year$/.test(r.name)), now = lead((r) => /^(Sales|Revenue) growth, (latest quarter|last 12 months)$/.test(r.name)), lately = rows.some((r) => r.name === "Revenue growth, last 12 months") ? "over the last 12 months" : "in the latest quarter";
  if (five >= 0) said[five].push(`grew sales ${many ? "fastest" : "faster"} over five years`); else if (now >= 0) said[now].push(`grew sales ${many ? "fastest" : "faster"} ${lately}`);
  const paid = lead((r) => r.name === "Dividend yield");
  if (paid >= 0) said[paid].push(`pays the ${many ? "highest" : "higher"} dividend yield`);
  return said.flatMap((s, i) => (s.length ? [`${names[i]} ${join(s)}.`] : [])).join(" ");
}

export interface PriceDay { t: string; c: number }
/** Each one's closes on the days given alone (a stretch of time cut from all the days held). */
export function onDays(series: (PriceDay[] | null)[], days: string[]): (PriceDay[] | null)[] {
  const keep = new Set(days);
  return series.map((s) => s && s.filter((p) => keep.has(p.t.slice(0, 10))));
}
/** Their closes as a change since the first day they all traded, on the days they all have. */
export function fromOneStart(series: (PriceDay[] | null)[]): { days: string[]; values: (number | null)[][] } {
  const have = series.filter((s): s is PriceDay[] => !!s && s.length > 1);
  if (!have.length) return { days: [], values: series.map(() => []) };
  const maps = series.map((s) => (s && s.length > 1 ? new Map(s.map((p) => [p.t.slice(0, 10), p.c])) : null));
  const live = maps.filter((m): m is Map<string, number> => !!m);
  const days = [...live[0].keys()].filter((d) => live.every((m) => m.has(d))).sort();
  return { days, values: maps.map((m) => (m ? days.map((d) => (m.get(d)! / m.get(days[0])! - 1) * 100) : days.map(() => null))) };
}
