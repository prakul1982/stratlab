/* R211 (the owner, 24 Dec): the arithmetic of the company page's discounted cash flow calculator. The filed figures come from the server
 * (GET /research/deep/{symbol}/dcf); every assumption is the reader's. It opens at the growth that makes the sum equal today's price, so the first
 * figure on the page is the price itself, never a value StratLab puts on the share. */
export type DcfYear = { year: string; sales: number | null; fcf: number | null };
export type DcfFacts = { ok: true; symbol: string; region: "IN" | "US"; name: string; currency: string; unit: string; years: DcfYear[]; price: number;
  price_at: string | null; market_cap: number; shares: number; debt: number | null; cash: number | null; capex_estimated: boolean };
export type DcfAnswer = DcfFacts | { ok: false; why: string };

/** Rates and margins in %, money in the filing's unit. */
export type DcfInputs = { sales: number; margin: number; g1: number; g2: number; rate: number; forever: number; netDebt: number; shares: number };
export type DcfRow = { n: number; sales: number; fcf: number; today: number };
export type DcfOut = { rows: DcfRow[]; tail: number; business: number; equity: number; share: number; tailPct: number };

export const DCF_YEARS = 10;
const HALF = 5;
/** The same round starting rates as the Excel model's DCF sheet (company_engine/docs/workbook.py): 12%, and for good the inflation each central bank
 *  aims for (India 4%, the US 2%). */
export const START_RATE = 12;

/** Ten years of free cash flow (sales x margin), brought back at the discount rate, then the years after them as a growing perpetuity, less net
 *  debt, over the shares. null when the rate is not above the growth forever, or a figure it needs is not above nil. */
export function dcf(x: DcfInputs): DcfOut | null {
  if (!(x.sales > 0) || !(x.shares > 0) || !(x.rate > x.forever) || !(x.rate > -100) || ![x.margin, x.g1, x.g2, x.forever, x.netDebt].every(Number.isFinite)) return null;
  const rows: DcfRow[] = [];
  let sales = x.sales, sum = 0;
  for (let n = 1; n <= DCF_YEARS; n++) {
    sales *= 1 + (n <= HALF ? x.g1 : x.g2) / 100;
    const fcf = sales * x.margin / 100, today = fcf / (1 + x.rate / 100) ** n;
    rows.push({ n, sales, fcf, today });
    sum += today;
  }
  const last = rows[rows.length - 1];
  const tail = last.fcf * (1 + x.forever / 100) / ((x.rate - x.forever) / 100) / (1 + x.rate / 100) ** DCF_YEARS;
  const business = sum + tail, equity = business - x.netDebt;
  return { rows, tail, business, equity, share: equity / x.shares, tailPct: business !== 0 ? (tail / business) * 100 : 0 };
}

export const GROWTH = { min: -20, max: 60 };

/** The one growth a year for all ten years at which the sum is `price` a share; null when no growth from GROWTH.min to GROWTH.max gives it. */
export function growthFor(price: number, x: Omit<DcfInputs, "g1" | "g2">): number | null {
  const at = (g: number) => dcf({ ...x, g1: g, g2: g })?.share ?? null;
  let lo = GROWTH.min, hi = GROWTH.max;
  const a = at(lo), b = at(hi);
  if (a == null || b == null || !(a < price && price < b)) return null;
  for (let i = 0; i < 60; i++) { const mid = (lo + hi) / 2; if ((at(mid) as number) < price) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}

/** Where the calculator opens: the filed sales, the free cash flow margin of the last three years together, the filed net debt, round rates for the
 *  market (the reader's to change), and the growth today's price needs at them (null: none does, so the reader sets it). */
export function opening(f: DcfFacts): { inputs: DcfInputs; priced: boolean; marginFrom: string } {
  const last = f.years.filter((y) => (y.sales ?? 0) > 0 && y.fcf != null).slice(-3);
  const s = last.reduce((t, y) => t + (y.sales as number), 0), c = last.reduce((t, y) => t + (y.fcf as number), 0);
  const margin = s > 0 && c > 0 ? Math.round((c / s) * 1000) / 10 : 5;
  const base = { sales: f.years[f.years.length - 1].sales as number, margin, rate: START_RATE, forever: f.region === "US" ? 2 : 4,
    netDebt: (f.debt ?? 0) - (f.cash ?? 0), shares: f.shares };
  const g = growthFor(f.price, base);
  return { inputs: { ...base, g1: g ?? 10, g2: g ?? 10 }, priced: g != null,
    marginFrom: s > 0 && c > 0 ? `${last[0].year} to ${last[last.length - 1].year} together` : "a round number: its free cash flow was below nil" };
}

/** The value a share at rates around the reader's: a row a discount rate, a column a growth forever. */
export function around(x: DcfInputs): { rates: number[]; forever: number[]; cells: (number | null)[][] } {
  const rates = [-2, -1, 0, 1, 2].map((d) => x.rate + d), forever = [-1, 0, 1].map((d) => x.forever + d);
  return { rates, forever, cells: rates.map((rate) => forever.map((fv) => dcf({ ...x, rate, forever: fv })?.share ?? null)) };
}
