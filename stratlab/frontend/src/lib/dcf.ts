/* R211 (the owner, 24 Dec): the arithmetic of the company page's discounted cash flow calculator. The filed figures come from the server
 * (GET /research/deep/{symbol}/dcf); every assumption is the reader's. It opens at the growth that makes the sum equal today's price, so the first
 * figure on the page is the price itself, never a value StratLab puts on the share. */
export type DcfYear = { year: string; sales: number | null; fcf: number | null; op?: number | null; dep?: number | null; tax_pct?: number | null; capex?: number | null;
  interest?: number | null; debt?: number | null; wc_days?: number | null };
export type DcfFacts = { ok: true; symbol: string; region: "IN" | "US"; name: string; currency: string; unit: string; years: DcfYear[]; price: number;
  price_at: string | null; market_cap: number; shares: number; debt: number | null; cash: number | null;
  /** Release 236: why the latest years have no capital spending and free cash flow, where they have none */
  capex_note?: string;
  growth_note?: string;            // Release 236: what the growth it opens at measures, and why "What the price assumes" gives another (the server's words)
  /** rel225: the last four quarters' sales and EBITDA to `to` ("Sep 2026"), where they are filed after the year; the sum starts from them */
  now?: { sales: number; ebitda: number | null; to: string };
  /** rel225: the date of the balance sheet the borrowings and cash are of, and the short-term investments counted in the cash */
  balance_at?: string; investments?: number;
  /** Release 236: the other investments on that balance sheet: named, and counted as cash only when the reader says so (as in the Excel model) */
  other_investments?: number };
/** Release 226: a bank, a lender or an insurer: its filed book value and return on equity, a year each. */
export type BookFacts = { ok: true; basis: "book"; symbol: string; region: "IN" | "US"; name: string; currency: string; unit: string;
  years: { year: string; worth: number | null; roe: number | null }[]; price: number; price_at: string | null; market_cap: number; shares: number; growth_note?: string };
export type DcfAnswer = DcfFacts | BookFacts | { ok: false; why: string };

/** Rates and margins in %, money in the filing's unit. */
export type DcfInputs = { sales: number; margin: number; g1: number; g2: number; rate: number; forever: number; netDebt: number; shares: number };
export type DcfRow = { n: number; sales: number; fcf: number; today: number };
export type DcfOut = { rows: DcfRow[]; tail: number; business: number; equity: number; share: number; tailPct: number };

export const DCF_YEARS = 10;
const HALF = 5;
/** The same round starting rates as the Excel model's DCF sheet (company_engine/docs/workbook_dcf.py): 12%, and for good the inflation each central bank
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
/** The figures each sum's boxes take, in the units they are typed in: an amount (1e12 either way) is taken as typed. The Excel model holds a reader's figures to the same table
 *  (backend app/dcf_own.py LIMITS; its test reads this one). The multiple goes up to today's own where that is higher. */
export const LIMITS = {
  basic: { g1: [-20, 60], g2: [-20, 60], margin: [-10, 60], rate: [4, 25], forever: [0, 10], sales: [-1e12, 1e12], netDebt: [-1e12, 1e12] },
  book: { roe: [-10, 60], g1: [-20, 60], g2: [-20, 60], rate: [4, 25], forever: [0, 10], book: [-1e12, 1e12] },
  full: { g1: [-20, 60], g2: [-20, 60], margin: [-20, 90], tax: [0, 60], dep: [0, 60], capex: [0, 80], capexEnd: [0, 80], wc: [-40, 60], rf: [0, 15], beta: [0, 3], erp: [0, 15],
    kd: [0, 25], forever: [0, 10], multiple: [0, 60], sales: [-1e12, 1e12], debt: [-1e12, 1e12], cash: [-1e12, 1e12] },
} as const;

/** The one growth a year for all ten years at which the sum is `price` a share; null when no growth from GROWTH.min to GROWTH.max gives it. */
export function growthFor(price: number, x: Omit<DcfInputs, "g1" | "g2">): number | null {
  const at = (g: number) => dcf({ ...x, g1: g, g2: g })?.share ?? null;
  let lo = GROWTH.min, hi = GROWTH.max;
  const a = at(lo), b = at(hi);
  if (a == null || b == null || !(a < price && price < b)) return null;
  for (let i = 0; i < 60; i++) { const mid = (lo + hi) / 2; if ((at(mid) as number) < price) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}

/** rel225 (the analyst's F10: the growth today's price needs was measured from sales eleven months old): the sales the sum starts from, and of what. */
export const startSales = (f: DcfFacts): { sales: number; of: string } => (f.now ? { sales: f.now.sales, of: `12 months to ${f.now.to}` }
  : { sales: f.years[f.years.length - 1].sales as number, of: `year to ${f.years[f.years.length - 1].year}` });

/** Where the calculator opens: the filed sales, the free cash flow margin of the last three years together, the filed net debt, round rates for the
 *  market (the reader's to change), and the growth today's price needs at them (null: none does, so the reader sets it). */
export function opening(f: DcfFacts): { inputs: DcfInputs; priced: boolean; marginFrom: string } {
  const last = f.years.filter((y) => (y.sales ?? 0) > 0 && y.fcf != null).slice(-3);
  const s = last.reduce((t, y) => t + (y.sales as number), 0), c = last.reduce((t, y) => t + (y.fcf as number), 0);
  const margin = s > 0 && c > 0 ? Math.round((c / s) * 1000) / 10 : 5;
  const base = { sales: startSales(f).sales, margin, rate: START_RATE, forever: f.region === "US" ? 2 : 4,
    netDebt: (f.debt ?? 0) - (f.cash ?? 0), shares: f.shares };
  const g = growthFor(f.price, base);
  return { inputs: { ...base, g1: g ?? 10, g2: g ?? 10 }, priced: g != null,
    marginFrom: s > 0 && c > 0 ? `${last[0].year} to ${last[last.length - 1].year} together`
      : last.length ? "a round number: its free cash flow was below nil" : "a round number: its free cash flow isn't stored" };
}

/** The value a share at rates around the reader's: a row a discount rate, a column a growth forever. */
export function around(x: DcfInputs): { rates: number[]; forever: number[]; cells: (number | null)[][] } {
  const rates = [-2, -1, 0, 1, 2].map((d) => x.rate + d), forever = [-1, 0, 1].map((d) => x.forever + d);
  return { rates, forever, cells: rates.map((rate) => forever.map((fv) => dcf({ ...x, rate, forever: fv })?.share ?? null)) };
}

/* Release 226 (the investor review: "a bank's Value it yourself tab is a dead end"): the same sum as the Excel model's "DCF, basic, on book value"
 * (workbook_dcf.py basic_book): today's book value, plus what the book earns above the cost of equity in ten years and after them. */
export type BookInputs = { book: number; roe: number; g1: number; g2: number; rate: number; forever: number; shares: number };
export type BookRow = { n: number; book: number; profit: number; above: number; today: number };
export type BookOut = { rows: BookRow[]; tail: number; equity: number; share: number; tailPct: number };

/** null when the cost of equity is not above the growth forever, or the book value or the shares are not above nil. */
export function bookValue(x: BookInputs): BookOut | null {
  if (!(x.book > 0) || !(x.shares > 0) || !(x.rate > x.forever) || !(x.rate > -100) || ![x.roe, x.g1, x.g2, x.forever].every(Number.isFinite)) return null;
  const rows: BookRow[] = [], r = 1 + x.rate / 100, spread = (x.roe - x.rate) / 100;
  let book = x.book, sum = 0;
  for (let n = 1; n <= DCF_YEARS; n++) {
    const above = book * spread, today = above / r ** n;
    rows.push({ n, book, profit: book * x.roe / 100, above, today });
    sum += today;
    book *= 1 + (n <= HALF ? x.g1 : x.g2) / 100;
  }
  const tail = book * spread / ((x.rate - x.forever) / 100) / r ** DCF_YEARS, equity = x.book + sum + tail;
  return { rows, tail, equity, share: equity / x.shares, tailPct: equity > 0 ? (tail / equity) * 100 : 0 };
}

/** The one growth a year at which the sum is today's price; null when none from GROWTH.min to GROWTH.max gives it (growth lowers the sum of a book
 *  that earns less than its cost of equity, so the search runs either way). */
export function bookGrowthFor(price: number, x: Omit<BookInputs, "g1" | "g2">): number | null {
  const at = (g: number) => (bookValue({ ...x, g1: g, g2: g })?.share ?? NaN) - price;
  let lo = GROWTH.min, hi = GROWTH.max;
  const a = at(lo), b = at(hi);
  if (!Number.isFinite(a) || !Number.isFinite(b) || a === b || a > 0 === b > 0) return null;
  for (let i = 0; i < 60; i++) { const mid = (lo + hi) / 2; if (at(mid) > 0 === a > 0) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}

/** Where it opens: the filed book value, the average of the filed returns on equity (a round 14% where they are below nil or not stored, as the
 *  Excel model), the same round rates, and the growth today's price needs. */
export function bookOpening(f: BookFacts): { inputs: BookInputs; priced: boolean; roeFrom: string } {
  const got = f.years.filter((y) => y.roe != null), mean = got.length ? got.reduce((t, y) => t + (y.roe as number), 0) / got.length : 0;
  const base = { book: f.years[f.years.length - 1].worth as number, roe: mean > 0 ? Math.round(mean * 10) / 10 : 14, rate: START_RATE, forever: f.region === "US" ? 2 : 4, shares: f.shares };
  const g = bookGrowthFor(f.price, base);
  return { inputs: { ...base, g1: g ?? 10, g2: g ?? 10 }, priced: g != null,
    roeFrom: mean > 0 ? (got.length > 1 ? `Filed: the average of ${got.length} years to ${got[got.length - 1].year}` : `Filed: ${got[0].year}`)
      : got.length ? "A round number: it was below nil" : "A round number: none is stored" };
}

export function bookAround(x: BookInputs): { rates: number[]; forever: number[]; cells: (number | null)[][] } {
  const rates = [-2, -1, 0, 1, 2].map((d) => x.rate + d), forever = [-1, 0, 1].map((d) => x.forever + d);
  return { rates, forever, cells: rates.map((rate) => forever.map((fv) => bookValue({ ...x, rate, forever: fv })?.share ?? null)) };
}

/* rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf"): the calculator's full view. The same arithmetic as the Excel model's
 * "DCF (full)" sheet (backend app/company_engine/docs/workbook_dcf.py): sales to EBITDA to operating profit, less tax, plus depreciation, less
 * capital spending and working capital; a discount rate built from its parts; the years after year ten by growth for good or an exit multiple.
 * unit/rel217-dcf.test.mjs holds the two to the same answers. It opens, as the basic view does, at the growth that gives today's price. */

/** Rates and shares of sales in %, money in the filing's unit. */
export type FullInputs = { sales: number; g1: number; g2: number; margin: number; dep: number; tax: number; capex: number; capexEnd: number; wc: number;
  forever: number; rf: number; beta: number; erp: number; kd: number; debt: number; cash: number; cap: number; shares: number;
  after: "growth" | "exit"; multiple: number; timing: "end" | "mid" };
export type FullRow = { n: number; sales: number; ebitda: number; ebit: number; tax: number; dep: number; capex: number; wc: number; fcf: number; today: number };
export type FullOut = { rows: FullRow[]; coe: number; rate: number; ten: number; tail: number; business: number; equity: number; share: number; tailPct: number };
export type FullFrom = Record<"margin" | "dep" | "tax" | "capex" | "wc" | "kd", string>;

/** Round starting numbers, a market each: the workbook's RATES and ROUND. */
export const RATES = { IN: { rf: 6.5, beta: 1, erp: 5.5, kd: 9, tax: 25, kdIn: [4, 14], forever: 4 }, US: { rf: 4.5, beta: 1, erp: 5, kd: 5.5, tax: 21, kdIn: [2, 10], forever: 2 } };
export const ROUND = { ebit: 10, dep: 3, wc: 5, multiple: 10, growth: 10 };
export const SETTLED = 1.2;

/** To a tenth of a percent, halves away from nil, as Excel's ROUND. */
const tenth = (x: number) => (Math.sign(x) * Math.round(Math.abs(x) * 10 + 1e-9)) / 10;
const held = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));

export function rates(x: FullInputs): { coe: number; rate: number } {
  const coe = x.rf + x.beta * x.erp, all = x.cap + x.debt, own = all > 0 ? x.cap / all : 1;
  return { coe, rate: own * coe + (1 - own) * x.kd * (1 - x.tax / 100) };
}

/** null when the discount rate is not above the growth for good (unless an exit multiple ends the sum), or a figure it needs is not above nil. */
export function full(x: FullInputs): FullOut | null {
  const { coe, rate } = rates(x);
  if (!(x.sales > 0) || !(x.shares > 0) || !Number.isFinite(rate) || !(rate > -100) || (x.after === "growth" && !(rate > x.forever))) return null;
  const early = x.timing === "mid" ? 0.5 : 0, r = 1 + rate / 100;
  const year = (before: number, g: number, capex: number) => {
    const sales = before * (1 + g / 100), ebitda = (sales * x.margin) / 100, dep = (sales * x.dep) / 100, ebit = ebitda - dep;
    const tax = (Math.max(0, ebit) * x.tax) / 100, spend = (sales * capex) / 100, wc = ((sales - before) * x.wc) / 100;
    return { sales, ebitda, ebit, tax, dep, capex: spend, wc, fcf: ebit - tax + dep - spend - wc };
  };
  const rows: FullRow[] = [];
  let sales = x.sales, ten = 0;
  for (let n = 1; n <= DCF_YEARS; n++) {
    const y = year(sales, n <= HALF ? x.g1 : x.g2, x.capex + ((x.capexEnd - x.capex) * (n - 1)) / (DCF_YEARS - 1));
    const today = y.fcf / r ** (n - early);
    rows.push({ n, ...y, today });
    sales = y.sales; ten += today;
  }
  const last = rows[rows.length - 1];
  const tail = x.after === "exit" ? (last.ebitda * x.multiple) / r ** DCF_YEARS
    : year(sales, x.forever, x.capexEnd).fcf / ((rate - x.forever) / 100) / r ** (DCF_YEARS - early);
  const business = ten + tail, equity = business - x.debt + x.cash;
  return { rows, coe, rate, ten, tail, business, equity, share: equity / x.shares, tailPct: business !== 0 ? (tail / business) * 100 : 0 };
}

/** The one growth a year for all ten years at which the full sum is `price` a share; null when none from GROWTH.min to GROWTH.max gives it. */
export function fullGrowthFor(price: number, x: Omit<FullInputs, "g1" | "g2">): number | null {
  const at = (g: number) => full({ ...x, g1: g, g2: g })?.share ?? null;
  let lo = GROWTH.min, hi = GROWTH.max;
  const a = at(lo), b = at(hi);
  if (a == null || b == null || !(a < price && price < b)) return null;
  for (let i = 0; i < 60; i++) { const mid = (lo + hi) / 2; if ((at(mid) as number) < price) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}

/** The filed years up to the latest with none missing between them. */
export function runOfYears(years: DcfYear[]): DcfYear[] {
  const at = (y: DcfYear) => Number(/(\d{4})/.exec(y.year)?.[1] ?? NaN);
  let i = years.length - 1;
  while (i > 0 && at(years[i]) - at(years[i - 1]) === 1) i--;
  return years.slice(Math.max(0, i));
}

/** Where the full view opens: each share of sales from the last three filed years together, round numbers where a line isn't stored or is below nil,
 *  and the growth today's price needs at them. `from` says in a few words where each came from. */
export function fullOpening(f: DcfFacts): { inputs: FullInputs; priced: boolean; from: FullFrom } {
  const R = RATES[f.region], years = runOfYears(f.years);
  const three = (k: "op" | "dep" | "capex" | "tax_pct" | "wc_days") => years.filter((y) => (y.sales ?? 0) > 0 && y[k] != null).slice(-3);
  const span = (ys: DcfYear[]) => (ys.length === 1 ? `Filed: ${ys[0].year}` : `Filed: ${ys[0].year} to ${ys[ys.length - 1].year}`);
  const sum = (ys: DcfYear[], k: "op" | "dep" | "capex" | "sales" | "tax_pct" | "wc_days") => ys.reduce((t, y) => t + (y[k] as number), 0);
  const share = (ys: DcfYear[], k: "op" | "dep" | "capex") => tenth((sum(ys, k) / sum(ys, "sales")) * 100);
  const op = three("op"), dp = three("dep"), cx = three("capex"), tx = three("tax_pct"), wd = three("wc_days");
  const dep = dp.length ? share(dp, "dep") : ROUND.dep;
  const good = op.length > 0 && sum(op, "op") > 0;
  const margin = good ? share(op, "op") : tenth(dep + ROUND.ebit);
  const tax = tx.length ? tenth(held(sum(tx, "tax_pct") / tx.length, 10, 40)) : R.tax;
  const capexEnd = tenth(SETTLED * dep);
  const capex = cx.length ? tenth(held((sum(cx, "capex") / sum(cx, "sales")) * 100, 0, 60)) : capexEnd;
  const wc = wd.length ? tenth(held((sum(wd, "wc_days") / wd.length / 365) * 100, -10, 40)) : ROUND.wc;
  const last = years[years.length - 1], before = years[years.length - 2];
  const debts = [last?.debt, before?.debt].filter((v): v is number => v != null), avg = debts.length ? debts.reduce((a, b) => a + b, 0) / debts.length : 0;
  const cost = last?.interest != null && last?.debt != null && avg > 0 ? (last.interest / avg) * 100 : NaN;
  const paid = cost >= R.kdIn[0] && cost <= R.kdIn[1];
  const debt = f.debt ?? 0, cash = f.cash ?? 0, sales = startSales(f).sales, ebitda = (f.now?.ebitda ?? last.op) ?? 0;
  const base = { sales, margin, dep, tax, capex, capexEnd, wc, forever: R.forever, rf: R.rf, beta: R.beta, erp: R.erp, kd: paid ? tenth(cost) : R.kd, debt, cash,
    cap: f.market_cap, shares: f.shares, after: "growth" as const, multiple: ebitda > 0 ? tenth((f.market_cap + debt - cash) / ebitda) : ROUND.multiple, timing: "end" as const };
  const g = fullGrowthFor(f.price, base);
  return { inputs: { ...base, g1: g ?? ROUND.growth, g2: g ?? ROUND.growth }, priced: g != null, from: {
    margin: good ? span(op) : `Depreciation and a round 10%: its EBITDA ${op.length ? "was below nil" : "isn't stored"}`, dep: dp.length ? span(dp) : "A round number: none is stored",
    tax: tx.length ? `${span(tx)}, held to 10% to 40%` : "A round number: its own isn't stored",
    capex: cx.length ? span(cx) : "As by year ten: none is stored, so put in your own if you know it",
    wc: wd.length ? `${span(wd)}: its working capital days` : "A round number", kd: paid ? `Filed: interest over borrowings, ${last.year}` : "A round number" } };
}

/** The value a share at discount rates around the reader's (points added to the built rate) and growths for good. */
export function fullAround(x: FullInputs): { rates: number[]; forever: number[]; cells: (number | null)[][] } {
  const { rate } = rates(x), steps = [-2, -1, 0, 1, 2], forever = [-1, 0, 1].map((d) => x.forever + d);
  // a point on the discount rate, whatever it is built from: the money's weights and costs replaced by the one rate
  const at = (r: number, fv: number) => full({ ...x, rf: r, beta: 0, erp: 0, kd: x.tax < 100 ? r / (1 - x.tax / 100) : r, forever: fv })?.share ?? null;
  return { rates: steps.map((d) => rate + d), forever, cells: steps.map((d) => forever.map((fv) => at(rate + d, fv))) };
}
