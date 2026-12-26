import { parseCustom, inCustom, fits, type CustomSpec } from "../components/viz/chips";
/* My mutual funds' picture (Release 246): which schemes are shown, in what order, and each one's published yearly return beside its index's. Every figure is the
 * server's own; the sums here are only of the schemes left by the filters. */
export const FUND_VIEW = { show: "held", folio: "", kind: "", plan: "", gain: "", house: "", worth: "", gap: "", taxed: "", q: "", years: "3", sort: "value", size: "value", vs: "index", cols: "" };
export type FundView = typeof FUND_VIEW;
/** The filters: what a "Clear" puts back. The rest is how the picture is drawn. */
export const FUND_FILTERS = ["show", "folio", "kind", "plan", "gain", "house", "worth", "gap", "taxed", "q"] as const;
export const FUND_SHOW = [{ value: "held", label: "Held now" }, { value: "past", label: "No longer held" }, { value: "all", label: "All" }];
export const FUND_PLANS = [{ value: "", label: "All" }, { value: "direct", label: "Direct" }, { value: "regular", label: "Regular" }];
export const FUND_GAINS = [{ value: "", label: "All" }, { value: "up", label: "In gain" }, { value: "down", label: "In loss" }];
export const FUND_WORTH = [{ value: "", label: "Any" }, { value: "50000", label: "₹50,000 or more" }, { value: "200000", label: "₹2 lakh or more" }, { value: "1000000", label: "₹10 lakh or more" }];
export const FUND_GAPS = [{ value: "", label: "All" }, { value: "ahead", label: "Ahead of it" }, { value: "behind", label: "Behind it" }];
/** The table gives these periods and no others, so the choice has no "Custom…". */
export const FUND_YEARS = [{ value: "1", label: "1 year" }, { value: "3", label: "3 years" }, { value: "5", label: "5 years" }, { value: "10", label: "10 years" }];
export const FUND_SORTS = [{ value: "value", label: "Value" }, { value: "gap", label: "Furthest ahead" }, { value: "behind", label: "Furthest behind" }, { value: "back", label: "Highest return" }, { value: "name", label: "Name" }, { value: "file", label: "As in your file" }];
export const FUND_SIZES = [{ value: "value", label: "Value" }, { value: "invested", label: "Put in" }, { value: "same", label: "All alike" }];
export const FUND_VS = [{ value: "index", label: "Its own index" }, { value: "kind", label: "Funds of its kind" }];
export const GAIN_CUSTOM: CustomSpec = { kind: "range", unit: "%" };

export interface Beside { scheme: number; index: number | null; kind: number | null }
export interface Bench { id: string; fund: string; plan: string; index: string | null; returns: Partial<Record<string, Beside>> }
export interface Benches { schemes: Record<string, Bench>; date: string | null; reading: boolean; method: string }
export interface FundLine { key: string; name: string; amc: string; folio: string; category: string; broad: string; sub: string; kind: string; units: number; value: number | null; invested: number | null; gain: number | null; gain_pct: number | null; nav: number | null }

/** The fund's own name: the plan and the option are said apart ("Parag Parikh Flexi Cap Fund", "Direct, Growth"). */
export function fundName(name: string): string {
  const cut = name.replace(/\s*[-–(]\s*(direct|regular)\b.*$/i, "").replace(/\s+(direct|regular)\s+(plan|growth|idcw|dividend)\b.*$/i, "").trim();
  return cut || name;
}
/** The plan a scheme is of: the fund list's word for it, or the one in its own name; "" when neither says. */
export const planOf = (s: Pick<FundLine, "name">, b?: Bench | null): string => b?.plan || (/\bdirect\b/i.test(s.name) ? "direct" : /\bregular\b/i.test(s.name) ? "regular" : "");
/** Its kind as the filters and the band say it: the official sub-category, or the broad one. */
export const kindName = (s: Pick<FundLine, "sub" | "broad">): string => s.sub || s.broad || "Other";

/** A scheme's own return and what it is held against over a period; null for either without a figure. */
export function besideOf(b: Bench | null | undefined, years: string, vs: string): { back: number; mark: number; gap: number } | null {
  const r = b?.returns[`${years}y`], mark = vs === "kind" ? r?.kind : r?.index;
  return r && mark != null ? { back: r.scheme, mark, gap: Math.round((r.scheme - mark) * 100) / 100 } : null;
}

export function passes(s: FundLine, f: FundView, b: Bench | null | undefined): boolean {
  const held = s.units > 0, words = f.q.trim().toLowerCase().split(/\s+/).filter(Boolean), hay = `${s.name} ${s.amc} ${s.category} ${s.folio}`.toLowerCase();
  if (f.show === "held" ? !held : f.show === "past" ? held : false) return false;
  if (f.folio && s.folio !== f.folio || f.kind && kindName(s) !== f.kind || f.plan && planOf(s, b) !== f.plan || f.house && s.amc !== f.house || f.taxed && s.kind !== f.taxed) return false;
  if (f.gain && !(f.gain === "up" ? (s.gain ?? 0) > 0 : f.gain === "down" ? (s.gain ?? 0) < 0 : inCustom(parseCustom(f.gain), s.gain_pct))) return false;
  if (!fits(f.worth, s.value)) return false;
  const g = f.gap ? besideOf(b, f.years, f.vs)?.gap : null;
  if (f.gap && !(g != null && (f.gap === "ahead" ? g > 0 : f.gap === "behind" ? g < 0 : inCustom(parseCustom(f.gap), g)))) return false;
  return words.every((w) => hay.includes(w));
}

/** The schemes in the order picked; one without the figure asked for comes last, and the file's own order settles a tie. */
export function sorted<S extends FundLine>(rows: S[], f: Pick<FundView, "sort" | "years" | "vs">, bench: (key: string) => Bench | null | undefined): S[] {
  if (f.sort === "file") return rows;
  if (f.sort === "name") return [...rows].sort((a, b) => a.name.localeCompare(b.name));
  const by = (s: S) => { const g = besideOf(bench(s.key), f.years, f.vs); return f.sort === "value" ? s.value : f.sort === "back" ? bench(s.key)?.returns[`${f.years}y`]?.scheme ?? null : g == null ? null : f.sort === "behind" ? -g.gap : g.gap; };
  return rows.map((s, i) => ({ s, i, v: by(s) })).sort((a, b) => (a.v == null || b.v == null ? Number(a.v == null) - Number(b.v == null) : b.v - a.v) || a.i - b.i).map((x) => x.s);
}

/** How many of the schemes are ahead, of those with both figures. */
export function aheadOf(rows: FundLine[], f: Pick<FundView, "years" | "vs">, bench: (key: string) => Bench | null | undefined): { ahead: number; of: number } {
  const gaps = rows.flatMap((s) => { const g = besideOf(bench(s.key), f.years, f.vs); return g ? [g.gap] : []; });
  return { ahead: gaps.filter((g) => g > 0).length, of: gaps.length };
}

/** The sums of the schemes left: the gain is of the ones with a price and a cost, on the cost of those alone, as the page's totals are. */
export function sums(rows: FundLine[]): { value: number; invested: number; gain: number; base: number; held: number } {
  const out = { value: 0, invested: 0, gain: 0, base: 0, held: 0 };
  for (const s of rows) {
    if (s.units > 0) out.held += 1;
    out.value += s.value ?? 0; out.invested += s.units > 0 ? s.invested ?? 0 : 0;
    if (s.units > 0 && s.gain != null) { out.gain += s.gain; out.base += s.invested ?? 0; }
  }
  return out;
}

/** The band "By kind of fund": each kind's value and its largest scheme. */
export function kinds(rows: FundLine[]): { id: string; name: string; value: number; count: number; lead: string }[] {
  const by = new Map<string, FundLine[]>();
  for (const s of rows) if ((s.value ?? 0) > 0) by.set(kindName(s), [...(by.get(kindName(s)) ?? []), s]);
  return [...by].map(([name, l]) => ({ id: name, name, value: l.reduce((a, s) => a + s.value!, 0), count: l.length, lead: fundName(l.reduce((a, s) => (s.value! > a.value! ? s : a)).name) }));
}

/** "8 schemes, each beside the index it is measured against." */
export function fundsLede(held: number, past: number): string {
  if (!held) return past ? "Every scheme in your files has been fully redeemed." : "Your schemes from your statement, each beside the index it is measured against.";
  return held === 1 ? "One scheme from your statement, beside the index it is measured against." : `${held} schemes from your statements, each beside the index it is measured against.`;
}
