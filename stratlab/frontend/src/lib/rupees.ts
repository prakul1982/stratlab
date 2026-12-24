/* Release 225 (the taxpayer review, P1-6): a rupee amount as people type it. "25 lakh" in the salary box was dropped without a word and the page
 * said "No advance tax due". One reader for every rupee box: "25,00,000", "₹25L", "25 lakh", "1.2 cr", "Rs 40k", with a minus for a loss. */
const UNIT: Record<string, number> = { "": 1, k: 1e3, thousand: 1e3, l: 1e5, lac: 1e5, lacs: 1e5, lakh: 1e5, lakhs: 1e5, cr: 1e7, crs: 1e7, crore: 1e7, crores: 1e7 };
const AMOUNT = /^([-−+]?)(?:₹|rs\.?|inr)?([-−+]?)(\d+(?:\.\d*)?|\.\d+)([a-z]*)\.?(?:\/-)?$/;

/** The rupees typed: null for an empty box, NaN for text that isn't an amount. */
export function rupees(text: string): number | null {
  const t = text.toLowerCase().replace(/[,\s\u00a0]/g, "");
  if (!t || t === "₹") return null;
  const m = AMOUNT.exec(t);
  if (!m || !(m[4] in UNIT) || (m[1] && m[2])) return NaN;
  const v = Math.round(Number(m[3]) * UNIT[m[4]] * 100) / 100;
  return !Number.isFinite(v) ? NaN : /[-−]/.test(m[1] + m[2]) && v ? -v : v;
}

/** Whether the text has a unit in words ("25 lakh"): the page then shows the figure it took. */
export const saidInWords = (text: string) => /\d[\s.]*[a-z]/i.test(text) && !Number.isNaN(rupees(text) ?? NaN);

/** The one line under a rupee box whose text isn't an amount. */
export const RUPEES_HELP = "Type an amount in rupees, like 2500000, 25 lakh or 1.2 cr.";
