/* tax122: the advance-tax landing's words (/tax/advance-tax, also /tax), for a paid ad. A tax tool for people who sell shares: facts and
 * arithmetic only, no advice, no company names. Kept out of content/seo.ts, which the landing page downloads: only the page's own file
 * (pages/TaxLanding.tsx) and the build (scripts/seoPages.mjs, its HTML and its FAQ structured data) read them (R5V-020). This file imports
 * nothing. The brokers are the ones the importers read (backend/app/holdings_file.py BRAND: unit/tax122.test.mjs and tests/test_tax122_tryout.py
 * keep them equal); the rules are the ones the tax report and Tax tools work out (backend/app/tax_lots.py, money_advance_tax.py). */
export const TAX_PATH = "/tax/advance-tax";

/* tax195 (live from 15 Dec to 18 Dec: the page still said "due 15 December" after that day had passed): the page names the NEXT advance-tax due
 * date, by a rule, not a date written here. The four instalments are backend/app/money_advance_tax.py's INSTALMENTS (unit/tax195.test.mjs keeps
 * them equal): 15% by 15 June, 45% by 15 September, 75% by 15 December, all of it by 15 March. A due date counts as passed once its day has
 * ended in India (IST), as the backend's schedule has it (today > due date: the day itself still names it). The SPA works it out as it draws
 * (TaxLanding), the build for the static HTML, its title and description (scripts/seoPages.mjs: the build's day decides there, the SPA corrects
 * it on load). Each dated line is a function of that due date (taxTitle, taxHeadline, taxMissLine...), never a constant. */
/** [month, day, cumulative share %] in the financial year's order, as money_advance_tax.INSTALMENTS. */
export const ADVANCE_TAX_INSTALMENTS: readonly (readonly [number, number, number])[] = [[6, 15, 15], [9, 15, 45], [12, 15, 75], [3, 15, 100]];
/** Release 225 (P1-10): from 1 April 2026 the Income-tax Act, 2025 applies, so this page names its sections, with the 1961 Act's number beside each:
 * 404 (208 before) who pays, 424 (234B) and 425 (234C) the interest, 156 (87A) the rebate. The rates and dates are the same.
 * https://www.incometaxindia.gov.in/w/section-404-6, /w/section-424-6 and /w/section-425-6. */
/** Section 234C's months of interest on each instalment's shortfall (money_advance_tax.MONTHS_234C). */
export const MONTHS_234C = [3, 3, 3, 1] as const;
const MONTH_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const IST_MS = 330 * 60_000;
const pad2 = (n: number) => String(n).padStart(2, "0");
export type AdvanceDue = {
  /** YYYY-MM-DD */ date: string;
  /** "15 March" */ long: string;
  /** "15 Mar" */ short: string;
  /** cumulative share of the year's tax due by it: 15, 45, 75 or 100 */ pct: number;
  /** the instalment's place in its financial year, 0 (June) to 3 (March), as the backend numbers them */ n: number;
  /** its financial year: "FY 2026-27" */ fy: string;
};
function dueOf(year: number, n: number): AdvanceDue {
  const [m, d, pct] = ADVANCE_TAX_INSTALMENTS[n];
  const start = m >= 4 ? year : year - 1;
  const long = `${d} ${MONTH_LONG[m - 1]}`;
  return { date: `${year}-${pad2(m)}-${pad2(d)}`, long, short: long.slice(0, d >= 10 ? 6 : 5), pct, n, fy: `FY ${start}-${pad2((start + 1) % 100)}` };
}
/** The next advance-tax due date on or after today in India: 18 Dec 2026 → 15 March 2027; 15 Dec itself → 15 December. */
export function nextAdvanceTaxDue(now: Date = new Date()): AdvanceDue {
  const ist = new Date(now.getTime() + IST_MS);
  const y = ist.getUTCFullYear();
  const today = `${y}-${pad2(ist.getUTCMonth() + 1)}-${pad2(ist.getUTCDate())}`;
  // a calendar year's due dates in date order: March (the last of the year before's), June, September, December
  for (const year of [y, y + 1]) for (const n of [3, 0, 1, 2]) { const due = dueOf(year, n); if (due.date >= today) return due; }
  throw new Error("unreachable: a due date falls in every quarter");
}
/** The due dates left in its financial year, from this one: 15 June → all four, 15 March → itself. */
export function dueDatesLeft(due: AdvanceDue): AdvanceDue[] {
  const year = Number(due.date.slice(0, 4));
  return [0, 1, 2, 3].filter((n) => n >= due.n).map((n) => dueOf(n === 3 && due.n !== 3 ? year + 1 : year, n));
}
/** The four due dates of its financial year, June first. */
export function dueYear(due: AdvanceDue): AdvanceDue[] {
  const year = Number(due.date.slice(0, 4)) - (due.n === 3 ? 1 : 0);
  return [0, 1, 2, 3].map((n) => dueOf(n === 3 ? year + 1 : year, n));
}
const listed = (w: string[]) => (w.length > 1 ? `${w.slice(0, -1).join(", ")} and ${w[w.length - 1]}` : w[0]);
export const taxTitle = (due: AdvanceDue) => `Advance tax on share sales: what you owe by ${due.short} · StratLab`;
export const taxHeadline = (due: AdvanceDue) => `Advance tax due ${due.long}: see what your share sales owe`;
export const taxDescription = (due: AdvanceDue) => "Upload your broker's tax P&L or tradebook, no sign-in: short-term and long-term gains, F&O and intraday income, "
  + `the ₹1.25 lakh exemption and the advance tax due by ${listed(dueDatesLeft(due).map((d) => d.long))}.`;
export const TAX_LEDE = "Upload your broker's tax P&L or tradebook (Zerodha, Groww, Upstox, Angel One…) and get short-term and long-term gains, F&O and intraday business income, the ₹1.25 lakh exemption and the instalment due. Free.";
/** The brokers whose files the importers read (holdings_file.BRAND), in the order the page lists them. */
export const TAX_BROKERS = ["Zerodha", "Groww", "Upstox", "Angel One", "ICICI Direct", "HDFC Securities"];
export const TAX_FILES_LINE = `Reads files from ${TAX_BROKERS.slice(0, -1).join(", ")} and ${TAX_BROKERS[TAX_BROKERS.length - 1]}: the tax P&L or the tradebook, as .csv, .xlsx or .zip. F&O, commodity and currency results are read from Zerodha's tax P&L for now.`;
export const TAX_TRUST = ["Your file is read in memory and not kept unless you sign in and save it.",
  "Estimates from the rules in the Income-tax Act, 2025, which applies from FY 2026-27; check with your CA."];
export const TAX_ASSUME = "Worked out from this file alone: new tax regime, no salary or other income, and no TDS or advance tax paid yet. Your own figures change the amount.";

/** The sign-up step under the result. A free account keeps the report and its dates; reminders and the ITR-ready schedules are on the plans
 * that have them (backend/app/plans.py: money_reminders is Basic, itr_export is Pro), so the page says so, not "free". */
// conv158 (owner, 8 Dec: "1 and 5"): every new account has Pro for 7 days with no card (backend/app/pro_trial.py TRIAL_DAYS), so the
// ITR-ready schedules are the thing to offer here, then the ₹499 tax pass (tax_pass.py) to keep them; the page said neither before.
export const TAX_SIGNUP_TITLE = "Get your ITR-ready schedules, free for 7 days";
export const TAX_SIGNUP_LINES = [
  "Every new account gets Pro free for 7 days, no card: this report kept with its dates, Tax tools' full-year advance tax view with the long-term exemption, and the ITR-ready schedules for your CA, made from this same file.",
  "The reminder emails before each due date are free on every plan, so after 7 days the account keeps the report and the reminders. To keep the tax tools until 31 October, the tax pass is ₹499 once. Nothing renews.",
];
/** conv158: the trial in the first screen, under the try-out (a visitor learns it before reaching the result). tax165: under the calculator's
 * button, so one short line on a phone (the sign-up card says the rest: no card, the ITR-ready schedules, staying free).
 *  Release 236: "Optional", and after the line that says the sum itself is free: a tester read "7 days free; ₹499" as the price of the sum. */
export const TAX_TRIAL_LINE = "Optional: every tax tool 7 days free; ₹499 once";
/** The same line while new payments are paused (lib/payPause.ts): the pass can't be bought, so its price isn't offered. */
export const TAX_TRIAL_PAUSED = "Optional: every tax tool 7 days free, no card";
/** conv158: under the sign-up buttons. */
export const TAX_SIGNUP_NOTE = "Free account · 7 days of Pro included · No card";
export const TAX_NEXT_LINES = [
  "Free: keep this report and its dates in an account, with an email 7 days and 1 day before each due date.",
  "Basic, from ₹699 a month: 100 backtests a month, your mutual fund gains and dividends, and reminders for the rest of the money calendar.",
  "Pro, from ₹1,999 a month: Tax tools' full-year advance tax view with the long-term exemption, and the ITR-ready schedules for your CA.",
];
export const TAX_CAL_EVENT = "tax_calendar_add";
/** perf159: sent as a visitor leaves the page, with seconds on it, how far down they read and whether they tried the estimate. */
export const TAX_LEAVE_EVENT = "tax_landing_leave";
export const TAX_CAL_BTN = "Add 15 Mar to my calendar";
export const TAX_CAL_NOTE = "A small calendar file made in your browser: nothing is sent or stored.";
// pass146: the tax pass on the sign-up card (its price and end are backend/app/tax_pass.py's TAX_PASS_INR and until_for: changed together)
export const TAX_PASS_LINE = "No plan needed: the tax pass is ₹499 once and opens every tax tool, ITR schedules included, until 31 October: the last due date for a return (31 July for most, 31 August with F&O or intraday income, 31 October with a tax audit). Nothing renews.";
export const TAX_REMIND_LABEL = "Email me before each advance-tax date (free)";
// remind145 (owner, 6 Dec): a visitor not ready to sign up leaves an address; one confirmation email, reminders only once it is pressed
export const TAX_REMIND_ME_TITLE = "Not ready? Get an email before each due date";
/** tax195: the four dates from the next one on: "15 Mar, 15 Jun, 15 Sep and 15 Dec" after 15 Dec. */
export const taxRemindMeLine = (due: AdvanceDue) => `A week before and the day before ${listed([0, 1, 2, 3].map((k) => dueOf(2000, (due.n + k) % 4).short))}. Free, no account, one click to stop.`;
export const TAX_REMIND_ME_CONSENT = "Email me advance tax reminders. I can unsubscribe in one click from any email.";

export const TAX_FAQ: { q: string; a: string }[] = [
  { q: "Who has to pay advance tax on share sales?",
    a: "Advance tax is due when your tax for the year, less TDS, is ₹10,000 or more (section 404 of the Income-tax Act, 2025; section 208 of the 1961 Act before). It counts tax on short-term and long-term gains on shares, on intraday and F&O income, and on your other income. A resident aged 60 or more with no business income does not pay advance tax." },
  { q: "What are the advance tax dates, and how much is due by each?",
    a: "The tax is paid in cumulative shares: 15% by 15 June, 45% by 15 September, 75% by 15 December and all of it by 15 March. Gains that arise after a due date cannot be foreseen, so the tax on them goes into the instalments still to come, and there is no interest for it when the tax on gains made after 15 March is paid by 31 March." },
  { q: "What are the tax rates and the exemption on share gains?",
    a: "For listed shares on which securities transaction tax is paid, short-term gains (shares held up to 12 months) are taxed at 20%, and long-term gains at 12.5% on the part above ₹1.25 lakh a year, plus 4% cess. These rates apply to sales from 23 July 2024. Losses are set off against gains in the order that leaves the least tax." },
  { q: "How are F&O and intraday trades taxed?",
    a: "Intraday share trades are speculative business income and F&O is non-speculative business income. Both are taxed at your slab rate, not at the capital gains rates, and both count in the advance tax estimate. A speculative loss can be carried forward 4 years and an F&O loss 8 years, if the return is filed in time." },
  { q: "What if I miss an instalment?",
    a: "Section 425 of the Income-tax Act, 2025 (234C before) adds interest of 1% a month on the shortfall: 3 months for each of the first three instalments and 1 month for the last. Section 424 (234B before) adds 1% a month from 1 April when less than 90% of the tax was paid as advance tax by 31 March. The interest runs until the tax is paid." },
];

/** The page as the build writes it: its heading and opening words in the plain block, its FAQ as structured data (scripts/seoPages.mjs).
 * tax195: its title, description and heading name the next due date from `due` (the build's day). */
export const taxPage = (due: AdvanceDue) => ({ path: TAX_PATH, title: taxTitle(due), description: taxDescription(due), index: true, canonical: TAX_PATH,
  heading: taxHeadline(due), summary: [TAX_LEDE, TAX_FILES_LINE, TAX_TRUST.join(" "), TAX_ASSUME] });
// /tax is the same page (scripts/seoPages.mjs writes it from taxPage too): its canonical address is the longer one.

/** utm_source and the other utm words, or Meta's click id, as analytics takes them: short words only (lib/analytics cleanProps). */
const word = (v: string | null) => { const s = (v ?? "").trim().toLowerCase(); return /^[a-z][a-z0-9_-]{0,23}$/.test(s) ? s : undefined; };
export function taxSource(search: string): { source: string; medium?: string; campaign?: string } {
  const q = new URLSearchParams(search);
  return { source: word(q.get("utm_source")) ?? (q.has("fbclid") ? "fbclid" : "direct"), medium: word(q.get("utm_medium")), campaign: word(q.get("utm_campaign")) };
}

/** conv129: the first screen's sample ladder, the one the ad shows: ₹16,900 of tax for the year in four cumulative instalments. Made-up numbers,
 * labelled so on the page. The backend's built-in sample gives the same figures (tests/test_conv129_typed.py), and unit/conv129.test.mjs keeps
 * these in step with it. The page labels it with the next due date's financial year (tax195: it said FY 2026-27 always). */
export const TAX_SAMPLE_TAX = 16900;
export const TAX_SAMPLE_LADDER: { date: string; pct: number; due: number }[] = [
  { date: "15 Jun", pct: 15, due: 2535 }, { date: "15 Sep", pct: 45, due: 7605 }, { date: "15 Dec", pct: 75, due: 12675 }, { date: "15 Mar", pct: 100, due: 16900 },
];
/** tax195: the sample's row for the next due date ("15 Mar" after 15 Dec), the one the first screen names. */
export const taxSampleNext = (due: AdvanceDue) => due.short;
export const TAX_SAMPLE_LABEL = "Sample · made-up numbers";
export const TAX_SAMPLE_NOTE = "A sample, not yours: ₹16,900 of tax for the year, paid in four cumulative instalments. Yours will differ.";
/** conv133 (LIVE23C-001/002): "do I need to pay" and the cost of missing the next date, said in the first screen. Section 208 of the 1961 Act, 404 of the 2025 Act
 * (₹10,000 after TDS), and 234C, 425 of the 2025 Act (1% a month, 3 months for the first three instalments, 1 for the last): the same rules as the FAQ. The sample's own interest is worked
 * out from the ladder above, on the next due date's row (tax195: it was always 15 Dec's). */
export const TAX_WHO_LINE = "Do I need to pay? Yes if your tax after TDS is ₹10,000 or more; share or F&O income often is.";
export const taxSample234C = (due: AdvanceDue) => Math.round((TAX_SAMPLE_LADDER[due.n]?.due ?? 0) * 0.01 * MONTHS_234C[due.n]);
export const taxMissLine = (due: AdvanceDue, sample = true) =>
  `Miss ${due.short} and section 425 (234C before) adds 1% a month on the shortfall${sample ? `: ₹${taxSample234C(due).toLocaleString("en-IN")} on the sample below` : ""}.`;
export const TAX_BTN_SAMPLE = "See how this is worked out";
/** calc134: the calculator first: the visitor's own figures, typed, before the sample. */
export const taxCalcTitle = (due: AdvanceDue) => `Your ${due.short} amount, from one number`;
export const taxBtnCalc = (due: AdvanceDue) => `Show my ${due.short} amount`;
/** one160: the same button once the live answer shows under the box: the full working (every instalment, the exemption, the next step). */
export const TAX_BTN_FULL = "See the full working";
export const TAX_QUICK_LABEL = "This year's gains from shares or F&O, in rupees";
export const TAX_MORE_BTN = "Add my other figures (TDS, other gains)";
export const TAX_CALC_NOTE = "Rough is fine. Free, no sign-in, nothing kept.";
/** tax165 (771 ad visitors, 0 sign-ups): the one box assumed no other income, so ₹2,00,000 of short-term gains came out as ₹0 (the basic
 * exemption and the 87A rebate took it), wrong for anyone with a salary. A second, optional box: with it the server works the gains out on top
 * of the salary and takes the tax on the salary as already cut as TDS (backend/app/tax_tryout.py typed `other`). */
export const TAX_OTHER_LABEL = "Salary and other income this year (optional)";
/** The one-line button that opens that box in quick mode (the four-figure grid always shows it). */
export const TAX_OTHER_ADD = "+ Add salary and other income (optional)";
export const TAX_SALARY_HINT = "Have a salary too? Add it above: the tax on these gains can change.";
/** Release 225 (P0-2): beside a file's result with no salary typed: the same file, worked out on top of it. */
export const TAX_RESULT_SALARY = "Have a salary or other income this year? It changes the tax on these trades";
/** tax165: under a live answer, before the full result (the full result has its own sign-up card). */
export const TAX_INSTANT_SIGNUP_LINE = "Free account: the full-year schedule, reminders and ITR-ready sheets. 7 days of Pro free, no card.";
export const TAX_FOCUS_EVENT = "tax_input_focus";
export const TAX_ALIVE_EVENT = "tax_landing_alive";
/** Seconds the page has been visible before TAX_ALIVE_EVENT is sent (once): a visit that stayed, told apart from one that bounced. */
export const TAX_ALIVE_SECS = 10;
export const TAX_UPLOAD_Q = "Have your broker's tax P&L file?";
export const TAX_BTN_UPLOAD = "Upload Zerodha, Groww, Upstox or Angel One P&L";
export const TAX_FIRST_EVENT = "tax_first_cta";
export const TAX_INAPP_WORDS = "You're in an app's own browser (Instagram or Facebook). Picking a file often doesn't work here. Open this page in your browser to upload a file, or type your numbers: no file needed.";

/** The app browsers an ad opens (Instagram, Facebook, Messenger, Line, Snapchat, Twitter, LinkedIn, Pinterest, TikTok), and an Android WebView
 * ("; wv)"): where a file picker, a download or a new tab often does nothing. By the user-agent words they send. */
export function inAppBrowser(ua: string): boolean {
  return /\b(FBAN|FBAV|FB_IAB|FBIOS|FBSS|Instagram|Messenger|Line\/|Snapchat|Twitter|LinkedInApp|Pinterest|musical_ly|TikTok|BytedanceWebview)\b/i.test(ua) || /; wv\)/.test(ua);
}
/** Android only: a link that hands this address to Chrome from an app's browser (an intent). iOS has no such link: the page offers to copy the address. */
export function chromeIntent(href: string): string {
  const u = new URL(href);
  return `intent://${u.host}${u.pathname}${u.search}#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${encodeURIComponent(href)};end`;
}

/** calc179 (owner, 11 Dec: ~900 ad visitors a week, median stay 2 s, none typed a figure into the one box): the box starts filled with a typical
 * example and its instant answer already under it, so the first screen shows a worked answer with no typing. The answer is the server's own sum
 * (lib/taxTryout tryTyped, the same call as the live answer), never a figure written here. The coordinator's pick (11 Dec, "a"): ₹2 lakh of
 * short-term gains on a ₹10 lakh salary, as the ad's visitors are mostly salaried (₹2 lakh alone is ₹0: the ₹4 lakh basic exemption covers it).
 * The salary is the example's only: it is shown in the example's words, not put in the salary box, and is dropped once the visitor types. */
export const TAX_EXAMPLE: { kind: "stcg" | "ltcg" | "business"; amount: number; other: number } = { kind: "stcg", amount: 200000, other: 1000000 };
/** What tryTyped is sent for the example: the live answer's own shape (TaxLanding's instant effect). */
export const taxExampleBody = (e = TAX_EXAMPLE) => ({ stcg: 0, ltcg: 0, business: 0, tds: 0, other: e.other, [e.kind]: e.amount });
/** The example's figure as it shows in the box, Indian grouping: "2,00,000". */
export const taxExampleBox = (e = TAX_EXAMPLE) => e.amount.toLocaleString("en-IN");
/** ₹ in lakh for the example's words: 200000 → "₹2 lakh", 250000 → "₹2.5 lakh"; under a lakh, in rupees. */
export function lakh(n: number): string {
  if (Math.abs(n) < 100000) return `₹${n.toLocaleString("en-IN")}`;
  return `₹${Number((n / 100000).toFixed(2)).toLocaleString("en-IN")} lakh`;
}
const EXAMPLE_KIND = { stcg: "short-term gains", ltcg: "long-term gains", business: "F&O income" } as const;
/** "Example: ₹2 lakh short-term gains, ₹10 lakh salary" (both inputs, from TAX_EXAMPLE). */
export const taxExampleLead = (e = TAX_EXAMPLE) => `Example: ${lakh(e.amount)} ${EXAMPLE_KIND[e.kind]}${e.other > 0 ? `, ${lakh(e.other)} salary` : ""}`;
/** The example's answer in words, from the server's answer for it (its advance part): the amount due by the next date, or none due. */
export function taxExampleAnswer(a: { due: boolean; instalments: { label: string; required: number; status: string }[]; by_mar?: { label: string; required: number } | null },
  rupees: (n: number) => string): string {
  const head = a.instalments.find((i) => i.status === "next") ?? a.instalments[a.instalments.length - 1];
  if (!a.due || !head) return "no advance tax due";
  if (head.status === "passed") return `${rupees(a.by_mar?.required ?? head.required)} due by ${a.by_mar?.label ?? head.label}`;
  return `${rupees(head.required)} due by ${head.label.replace(/ \d{4}$/, "")}`;
}
export const TAX_EXAMPLE_TAG = "Example";
export const TAX_EXAMPLE_CHANGE = "Change the number to yours.";
/** With a salary in the example: what the server does with it (tax_tryout.typed: the tax on the salary alone is taken as cut as TDS). */
export const TAX_EXAMPLE_SALARY_NOTE = "Salary's tax taken as TDS.";
/** The main button pressed with the example still in the box: the example is never worked out as the visitor's own figure. */
export const TAX_EXAMPLE_ASK = "That's the example. Type this year's gains, in rupees, like 250000.";
/** Sent once, the first time a visitor changes the example (the box, the salary box, a kind or the other figures). */
export const TAX_EXAMPLE_EVENT = "tax_example_edit";
