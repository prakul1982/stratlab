/* tax122: the advance-tax landing's words (/tax/advance-tax, also /tax), for a paid ad. A tax tool for people who sell shares: facts and
 * arithmetic only, no advice, no company names. Kept out of content/seo.ts, which the landing page downloads: only the page's own file
 * (pages/TaxLanding.tsx) and the build (scripts/seoPages.mjs, its HTML and its FAQ structured data) read them (R5V-020). This file imports
 * nothing. The brokers are the ones the importers read (backend/app/holdings_file.py BRAND: unit/tax122.test.mjs and tests/test_tax122_tryout.py
 * keep them equal); the rules are the ones the tax report and Tax tools work out (backend/app/tax_lots.py, money_advance_tax.py). */
export const TAX_PATH = "/tax/advance-tax";
export const TAX_TITLE = "Advance tax on share sales: what you owe by 15 Dec · StratLab";
export const TAX_HEADLINE = "Advance tax due 15 December: see what your share sales owe";
export const TAX_LEDE = "Upload your broker's tax P&L or tradebook (Zerodha, Groww, Upstox, Angel One…) and get short-term and long-term gains, F&O and intraday business income, the ₹1.25 lakh exemption and the instalment due. Free.";
export const TAX_DESCRIPTION = "Upload your broker's tax P&L or tradebook, no sign-in: short-term and long-term gains, F&O and intraday income, the ₹1.25 lakh exemption and the advance tax due by 15 December and 15 March.";
/** The brokers whose files the importers read (holdings_file.BRAND), in the order the page lists them. */
export const TAX_BROKERS = ["Zerodha", "Groww", "Upstox", "Angel One", "ICICI Direct", "HDFC Securities"];
export const TAX_FILES_LINE = `Reads files from ${TAX_BROKERS.slice(0, -1).join(", ")} and ${TAX_BROKERS[TAX_BROKERS.length - 1]}: the tax P&L or the tradebook, as .csv, .xlsx or .zip. F&O, commodity and currency results are read from Zerodha's tax P&L for now.`;
export const TAX_TRUST = ["Your file is read in memory and not kept unless you sign in and save it.",
  "Estimates from the rules in the Income-tax Act as of FY 2026-27; check with your CA."];
export const TAX_ASSUME = "Worked out from this file alone: new tax regime, no salary or other income, and no TDS or advance tax paid yet. Your own figures change the amount.";

/** The sign-up step under the result. A free account keeps the report and its dates; reminders and the ITR-ready schedules are on the plans
 * that have them (backend/app/plans.py: money_reminders is Basic, itr_export is Pro), so the page says so, not "free". */
export const TAX_SIGNUP_TITLE = "Keep it, and be reminded before 15 March";
export const TAX_SIGNUP_LINES = [
  "A free account keeps your tax report, with each instalment's date and share of the tax.",
  "Emails 7 days and 1 day before each due date are on Basic, and the ITR-ready schedules for your CA on Pro. Tick the box and we turn the reminders on when your plan has them.",
];
export const TAX_REMIND_LABEL = "Remind me before each advance-tax date (if my plan has reminders)";

export const TAX_FAQ: { q: string; a: string }[] = [
  { q: "Who has to pay advance tax on share sales?",
    a: "Advance tax is due when your tax for the year, less TDS, is ₹10,000 or more (section 207 of the Income-tax Act). It counts tax on short-term and long-term gains on shares, on intraday and F&O income, and on your other income. A resident aged 60 or more with no business income does not pay advance tax." },
  { q: "What are the advance tax dates, and how much is due by each?",
    a: "The tax is paid in cumulative shares: 15% by 15 June, 45% by 15 September, 75% by 15 December and all of it by 15 March. Gains that arise after a due date cannot be foreseen, so the tax on them goes into the instalments still to come, and there is no interest for it when the tax on gains made after 15 March is paid by 31 March." },
  { q: "What are the tax rates and the exemption on share gains?",
    a: "For listed shares on which securities transaction tax is paid, short-term gains (shares held up to 12 months) are taxed at 20%, and long-term gains at 12.5% on the part above ₹1.25 lakh a year, plus 4% cess. These rates apply to sales from 23 July 2024. Losses are set off against gains in the order that leaves the least tax." },
  { q: "How are F&O and intraday trades taxed?",
    a: "Intraday share trades are speculative business income and F&O is non-speculative business income. Both are taxed at your slab rate, not at the capital gains rates, and both count in the advance tax estimate. A speculative loss can be carried forward 4 years and an F&O loss 8 years, if the return is filed in time." },
  { q: "What if I miss an instalment?",
    a: "Section 234C adds interest of 1% a month on the shortfall: 3 months for each of the first three instalments and 1 month for the last. Section 234B adds 1% a month from 1 April when less than 90% of the tax was paid as advance tax by 31 March. The interest runs until the tax is paid." },
];

/** The page as the build writes it: its heading and opening words in the plain block, its FAQ as structured data (scripts/seoPages.mjs). */
export const TAX_PAGE = { path: TAX_PATH, title: TAX_TITLE, description: TAX_DESCRIPTION, index: true, canonical: TAX_PATH, heading: TAX_HEADLINE,
  summary: [TAX_LEDE, TAX_FILES_LINE, TAX_TRUST.join(" "), TAX_ASSUME] };
/** /tax is the same page: its canonical address is the longer one. */
export const TAX_ALIAS = { ...TAX_PAGE, path: "/tax" };

/** utm_source and the other utm words, or Meta's click id, as analytics takes them: short words only (lib/analytics cleanProps). */
const word = (v: string | null) => { const s = (v ?? "").trim().toLowerCase(); return /^[a-z][a-z0-9_-]{0,23}$/.test(s) ? s : undefined; };
export function taxSource(search: string): { source: string; medium?: string; campaign?: string } {
  const q = new URLSearchParams(search);
  return { source: word(q.get("utm_source")) ?? (q.has("fbclid") ? "fbclid" : "direct"), medium: word(q.get("utm_medium")), campaign: word(q.get("utm_campaign")) };
}
