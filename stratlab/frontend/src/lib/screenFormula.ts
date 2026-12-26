/* The Screener's filters written as a formula (Release 241): the backtest runs a formula, so "Backtest it" on the filters carries over every condition a formula
 * can hold and names the ones it can't. The names are the formula box's own (backend formula_screen). */
import type { Filters, RangeId } from "./screens";
import { isOwn, ownName } from "./screenPeriod";

const FIELD: Partial<Record<RangeId, string>> = {
  market_cap: "Market cap", chg_1m: "Change 1M", chg_3m: "Change 3M", chg_1y: "Change 1Y", from_high: "52W high distance", vol_x: "Volume vs average",
  sales_cagr_3y: "Sales growth 3Y", sales_cagr_5y: "Sales growth 5Y", profit_cagr_3y: "Profit growth 3Y", profit_cagr_5y: "Profit growth 5Y",
  net_margin: "Net margin", opm: "EBITDA margin", roe: "ROE", roce: "ROCE", debt_equity: "Debt to equity", div_yield: "Dividend yield", pe: "P/E", promoters: "Promoter holding",
};

/** `formula`: the conditions as text ("" when none carries over); `left`: the filters set that a formula has no field for, by name. */
export function asFormula(f: Filters, sectorName = "Sector"): { formula: string; left: string[] } {
  const out: string[] = [], left: string[] = [];
  for (const [id, b] of Object.entries(f.ranges) as [RangeId, { min: number | null; max: number | null }][]) {
    if (!b || (b.min == null && b.max == null)) continue;
    const name = FIELD[id];
    if (!name) { left.push(isOwn(id) ? ownName(id) : id); continue; }
    if (b.min != null) out.push(`${name} >= ${b.min}`);
    if (b.max != null) out.push(`${name} <= ${b.max}`);
  }
  if (f.stage.length) out.push(f.stage.length === 1 ? `Stage = ${f.stage[0]}` : `(${f.stage.map((s) => `Stage = ${s}`).join(" OR ")})`);
  if (f.red_flags) out.push(f.red_flags === "yes" ? "Red flags 3M >= 1" : "Red flags 3M = 0");
  if (f.sector.length) left.push(sectorName);
  if (f.cap.length) left.push("Company size");
  if (f.insider_buy) left.push("Promoter or insider bought");
  if (f.surveillance) left.push("Exchange surveillance");
  return { formula: out.join(" AND "), left };
}
