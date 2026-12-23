/* How a card charged in rupees is priced for a visitor whose currency is another (DK-001). Pure, with only a type import, so the unit
 * tests load it alone; lib/currency.ts re-exports it. */
import type { CurrencyRow } from "./currency";

/** An approximate converted amount, rounded to a whole unit: "€6" (the owner, 25 Oct: round every number off; it's
 * "about" anyway, and the bank's own rate differs by more than the cents). */
export function aboutMoney(row: CurrencyRow, v: number, code: string): string {
  return `${row.symbol}${Math.round(v).toLocaleString(code === "INR" ? "en-IN" : "en-US")}`;
}
