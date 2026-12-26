import { expect, type APIRequestContext } from "@playwright/test";
import { API } from "./pages-kit";

/** web246: mutual funds for the browser tests, uploaded as anybody would: made-up amounts in the fund pages' own test funds (backend tests/fixtures/mf207), one of them
 * sold in part, one sold whole, and one the published returns don't have. */
const LINES = [
  ["2023-10-10", "Parag Parikh Flexi Cap Fund - Direct Plan - Growth", "INF879O01027", "A-101", 6000, 58, "SIP"],
  ["2024-02-12", "Parag Parikh Flexi Cap Fund - Direct Plan - Growth", "INF879O01027", "A-101", 2000, 66, "SIP"],
  ["2023-10-10", "HDFC Flexi Cap Fund - Direct Plan - Growth", "INF179K01UT0", "A-101", 180, 1610, "Purchase"],
  ["2023-11-06", "SBI Small Cap Fund - Direct Plan - Growth", "INF200K01T51", "B-202", 1600, 152, "Purchase"],
  ["2025-08-20", "SBI Small Cap Fund - Direct Plan - Growth", "INF200K01T51", "B-202", 400, 188, "Redemption"],
  ["2023-10-10", "Nippon India Small Cap Fund - Regular Plan - Growth", "INF204K01HY3", "B-202", 1100, 128, "Purchase"],
  ["2024-06-03", "Tata Small Cap Fund - Direct Plan - Growth", "INF277K011O1", "B-202", 3000, 43, "Purchase"],
  ["2025-12-01", "Kotak Flexi Cap Fund - Direct Plan - Growth", "INF174K01LS2", "A-101", 700, 91, "Purchase"],
  ["2024-01-15", "Sample Short Duration Fund - Direct Plan - Growth", "INF111Y01SD2", "A-101", 4000, 20, "Purchase"],
  ["2023-10-10", "DSP Flexi Cap Fund - Direct Plan - Growth", "INF740K01PI2", "C-303", 500, 82, "Purchase"],
  ["2025-01-20", "DSP Flexi Cap Fund - Direct Plan - Growth", "INF740K01PI2", "C-303", 500, 101, "Redemption"],
] as const;
export const FUNDS_CSV = ["Date,Scheme,ISIN,Folio,Units,Amount,Type,NAV", ...LINES.map(([d, name, isin, folio, units, nav, type]) => [d, name, isin, folio, units, units * nav, type, nav].join(","))].join("\n");

const auth = (token: string) => ({ Authorization: `Bearer ${token}` });
/** Starts an account again with these funds (or with none). */
export async function giveFunds(request: APIRequestContext, token: string, csv: string | null = FUNDS_CSV) {
  expect((await request.delete(`${API}/money/mutual-funds`, { headers: auth(token) })).ok()).toBeTruthy();
  if (!csv) return;
  const r = await request.post(`${API}/money/mutual-funds/import`, { headers: auth(token), data: { filename: "funds.csv", data: Buffer.from(csv).toString("base64"), password: "", mode: "add" } });
  expect(r.ok(), await r.text()).toBeTruthy();
}
