// The "usual range" bars of Key numbers (moved out of research.ts in acc131 so the unit tests can read them: no browser needed).
/* ---------- where a number sits in a typical range (from Hindsight) ----------
 * [floor, weak edge, strong edge, ceiling, higher-is-better]. Loose large-cap defaults,
 * widened or narrowed for industries where the normal range is different. */
type Band = [number, number, number, number, boolean];
const BANDS: Record<string, Band> = {
  "P/E": [0, 12, 30, 70, false], "Fwd P/E": [0, 10, 26, 60, false], "P/S": [0, 1.5, 6, 20, false], "P/B": [0, 1.5, 6, 50, false],
  "EV/EBITDA": [0, 7, 18, 45, false], "EV/FCF": [0, 12, 30, 70, false], "PEG (fwd)": [0, 1, 2.5, 5, false],
  "Gross margin": [0, 25, 45, 90, true], "Operating margin": [-10, 8, 22, 55, true], "Net margin": [-10, 5, 18, 45, true],
  "OPM": [-10, 8, 22, 55, true], "EBITDA margin": [-10, 8, 22, 55, true], "ROE": [-10, 8, 20, 60, true], "ROA": [-5, 3, 10, 35, true], "ROCE": [-5, 8, 20, 50, true],
  "Revenue YoY": [-25, 0, 10, 45, true], "EPS YoY": [-40, 0, 12, 70, true], "Revenue 3Y": [-15, 0, 8, 35, true],
  "Revenue 5Y": [-15, 0, 8, 35, true], "EPS 5Y": [-25, 0, 10, 45, true], "Latest YoY": [-25, 0, 10, 45, true],
  "3Y CAGR": [-15, 0, 10, 35, true], "5Y CAGR": [-15, 0, 10, 35, true], "10Y CAGR": [-10, 0, 10, 30, true],
  "Current ratio": [0, 1, 2, 4, true], "LT debt / equity": [0, 0.5, 1.5, 3, false], "Long-term debt / equity": [0, 0.5, 1.5, 3, false], "Debt / equity": [0, 0.5, 1.5, 3, false], "Total debt / equity": [0, 0.5, 1.5, 3, false],
  "Interest coverage": [0, 3, 10, 30, true], "Asset turnover": [0, 0.4, 1, 2.5, true], "Beta": [0, 0.8, 1.4, 2.5, false],
  "1Y return": [-50, 0, 15, 90, true], "Div yield": [0, 0.5, 2.5, 7, true], "Payout ratio": [0, 20, 70, 120, false],
};
const SCALE: Record<string, Record<string, number>> = {
  software: { "P/S": 2.2, "P/B": 2, "P/E": 1.4 }, technology: { "P/S": 1.8, "P/B": 1.8, "P/E": 1.3 },
  semiconductors: { "P/S": 2, "P/B": 1.8, "P/E": 1.3 }, biotechnology: { "P/S": 3, "P/E": 2 },
  bank: { "P/B": 0.4, "P/S": 0.5, "Gross margin": 0.6 }, insurance: { "P/B": 0.5, "P/S": 0.4 },
  "real estate": { "P/B": 0.6, "LT debt / equity": 2, "Long-term debt / equity": 2 }, utilities: { "LT debt / equity": 2, "Long-term debt / equity": 2, "Revenue YoY": 0.5 },
  retail: { "Gross margin": 0.6, "Net margin": 0.5, "P/S": 0.4 }, energy: { "Revenue YoY": 1.6, "P/E": 0.7 },
  automobiles: { "Gross margin": 0.5, "Net margin": 0.5, "P/S": 0.5 },
};

/* acc131 (LIVE23A-005: JPM's ROA 1.4% against a 3-10% bar and its operating margin 41.2% against 8-22%, O's ROE 3.4% against 8-20%, NVDA's ROE 106.7%
 * on a bar that ends at 60): a lender's or insurer's own bars (a return on assets of 0.8-1.8%), no operating or EBITDA margin bar for a lender or
 * insurer (their "operating profit" is after interest and claims) and a property trust's lower return on equity; and a scale that never ends short
 * of the figure: one beyond the scale's end widens it to hold the figure, and the bar says "beyond the usual scale". */
const LENDER = /\bbank|insur|lend|credit|mortgage|\bfinance\b|nbfc/i;    // "Housing Finance", "Consumer Finance"; not "Financial Data & Stock Exchanges"
const LENDER_BANDS: Record<string, Band | null> = { "ROA": [-1, 0.8, 1.8, 3.5, true], "Operating margin": null, "OPM": null, "EBITDA margin": null, "Gross margin": null, "Net margin": [-10, 8, 30, 60, true] };
const PROPERTY_BANDS: Record<string, Band> = { "ROE": [-10, 2, 10, 30, true], "ROA": [-5, 1, 5, 15, true], "Net margin": [-10, 10, 40, 90, true] };

/** What a company's usual ranges go by: its industry, or "bank" for a lender whose industry's name doesn't say so ("Microfinance Institutions"). */
export const bandIndustry = (c: { industry?: string | null; bank?: boolean | null }): string | null => (c.bank && !LENDER.test(c.industry ?? "") ? "bank" : c.industry || null);

/** Where a figure sits on its measure's typical range: `pos`, `weak` and `strong` as 0-100 along the scale (the marker and the usual span's two
 *  edges), and the figures themselves (`min` and `max` the scale's ends, `from` and `to` the usual span's), so the bar can say what it is. */
export function bandPosition(label: string, value: number | null, industry?: string | null): { pos: number; weak: number; strong: number; tone: "good" | "bad" | "mid";
  min: number; max: number; from: number; to: number; scaled: boolean; beyond: boolean } | null {
  let b: Band | null | undefined = BANDS[label];
  if (!b || value == null) return null;
  let f = 1, own = false;
  const ind = (industry || "").toLowerCase();
  if (LENDER.test(ind) && label in LENDER_BANDS) { b = LENDER_BANDS[label]; own = true; }
  else if (/real estate|reit/.test(ind) && PROPERTY_BANDS[label]) { b = PROPERTY_BANDS[label]; own = true; }
  if (!b) return null;
  if (!own) for (const k in SCALE) if (ind.includes(k) && SCALE[k][label]) { f = SCALE[k][label]; break; }
  let [lo, weak, strong, hi, higher] = f === 1 ? b : [b[0] * f, b[1] * f, b[2] * f, b[3] * f, b[4]] as Band;
  const beyond = value > hi || value < lo;
  if (value > hi) hi = Math.ceil(value * 1.1);
  if (value < lo) lo = Math.floor(value * 1.1);
  const at = (v: number) => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100));
  const good = higher ? value >= strong : value <= weak;
  const bad = higher ? value <= weak : value >= strong;
  return { pos: Math.max(2.5, Math.min(97.5, at(value))), weak: at(weak), strong: at(strong), tone: good ? "good" : bad ? "bad" : "mid",
    min: lo, max: hi, from: weak, to: strong, scaled: f !== 1 || own, beyond };
}
