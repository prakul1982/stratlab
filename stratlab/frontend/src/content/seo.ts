/* What search engines and link previews are told about each public page: its title, its own description, its one
 * address (canonical) and whether it may be indexed. One table, read by the build (scripts/seoPages.mjs writes each
 * page's tags into its own HTML file, so a crawler that doesn't run scripts sees them) and by the app (lib/seo.ts keeps
 * the tags right while someone moves between pages). Plain data: no React. */

export const SITE = "https://stratlab.studio";

/** Every browser tab's title has one pattern (owner, 18 Nov): "Page · StratLab" ("Plans · StratLab", "Reliance Industries
 * (RELIANCE) · StratLab"), and the brand alone where a page has no name of its own (the landing page). This is the one place
 * it is written: the app (lib/title.ts), these public pages and the build (scripts/seoPages.mjs) use it, and the server's own
 * pages use backend/app/titles.py, which writes the same. A page's name is one part: a second part goes after a colon ("Sign
 * in: Holdings", "Run v2: My notebook"), never after another " · ". */
export const BRAND = "StratLab";
export const withBrand = (name?: string | null) => (name ? `${name} · ${BRAND}` : BRAND);
/** StratLab's Instagram: linked from every footer and named in the home page's Organization data (sameAs). */
export const INSTAGRAM = "https://www.instagram.com/stratlab.studio/";

// NAV3 (CX-1): one promise, not three jobs ("Test it, research it, track it." before)
export const TAGLINE = "Is your trading idea skill or luck?";

/** The company directories (SEO-1): every company page is a few links from the home page. [address, name]; the pages are the
 * API's (backend/app/stock_pages.py: A-Z letters under /stocks/in and /stocks/us, index lists), so plain links, not routes. */
export const BROWSE_COMPANIES: [string, string][] = [["/stocks/in", "India A–Z"], ["/stocks/us", "US A–Z"],
  ["/stocks/in/index/nifty-50", "NIFTY 50"], ["/stocks/us/index/sp-500", "S&P 500"]];
// the words people search for, not only the tagline (DK-013: "test it, research it, track it" names no keyword)
// conv101 (P9, funnel 27 Nov: the home page's title was the brand alone, "StratLab", which says nothing in a search result or a shared link):
// what StratLab does, in the owner's one tab-title pattern; the description says it in a sentence (index.html carries the same words)
export const HOME_TITLE = withBrand("Backtest trading ideas on Indian and US stocks");     // the owner's one pattern (18 Nov), "Page · StratLab"
export const HOME_DESCRIPTION = "Backtest trading ideas in plain words on years of real Indian and US prices after costs, and see if it's skill or luck. Research companies too. Facts, not tips.";

export type PageMeta = {
  /** the address the page lives at */
  path: string;
  title: string;
  description: string;
  /** false: the page is for people, not for search results (sign-in pages, a 404) */
  index: boolean;
  /** the address search engines should treat as the page's own, for an indexed page that repeats another. A page with
   * `index: false` names none (R10V-005: /about said "do not index" and "the canonical page is /" at once). */
  canonical?: string;
  /** when the page's words last changed, for the sitemap (YYYY-MM-DD) */
  updated?: string;
  /** the page's own heading and opening words, written into its HTML at build time, so a crawler that doesn't run scripts
   * reads this page's words and not the home page's (R7V-008). Without a summary, the description is the opening words. */
  heading: string;
  summary?: string[];
};

/** Pages anyone can open, and what each says about itself. */
// words two or more pages share, written once so the landing page's download carries them once (R17-003: the landing budget)
const PLANS_SUMMARY = ["StratLab has three plans: Free, Basic and Pro. Free costs nothing and needs no card. Basic and Pro are subscriptions billed monthly or yearly, with higher limits on backtests, AI builds and how many strategies you can paper trade at a time.",
  // LIVE20B-012: the cards show StratLab's own US price beside each (US price $8), not the rupees at today's rate: the no-JS words say neither way
  "Prices are in Indian rupees, with a dollar figure beside each, and the payment is charged in rupees. You can cancel any time from Account."];
const CONTACT_LINE = "How to reach StratLab for help, billing and refunds, or a privacy request, with the email address for each.";

export const PAGES: PageMeta[] = [
  // the home page's heading is the one the landing page draws (R8V-008: the raw page said "StratLab: test it, research it,
  // track it" over a drawn "Test it, research it, track it.")
  // the home page's opening words for a crawler that doesn't run scripts, the landing page's intro and three spaces in its own order
  // (R43B-006: the served page had about 89 words)
  // LAND-2: the page's intro first, its three spaces and three steps (content/intro.ts has the same words; unit/land2.test.mjs checks the
  // two agree). LIVE3-023 / LIVE2-011 (owner, 4 Nov): no "What StratLab is" sentence first any more: the page cut it as a restatement of the hero
  { path: "/", title: HOME_TITLE, description: HOME_DESCRIPTION, index: true, updated: "2026-11-04", heading: TAGLINE,
    summary: [
      "Trade, the strategy lab: test a trading idea on years of real prices, then paper trade it. Notebooks turn an idea written in plain words into a backtest after brokerage, taxes and slippage, with up to four checks for luck: the unseen years it wasn't tuned on, nearby settings, a bad-luck shuffle of its trades, and enough trades to tell skill from chance. The strategy library holds StratLab's own strategies with their checks, and paper trading, options and the F&O desk run on live prices with fake money.",
      "Invest, research: read any Indian or US company from its own numbers and filings. Company pages show prices, key numbers, results and owners; screens and IPOs filter companies and follow an issue from its dates to its listing; red flags link fund raises, pledges, resignations and defaults to the filing.",
      "Money, what you own: upload your broker's file or fund statement for value, gains and XIRR; a capital gains tax report, US stocks in Indian tax and an ITR-ready export; net worth and a Money calendar of tax dates, results and EMIs.",
      "How it works: describe an idea in plain words, see what it would have done over years of history and whether the result was luck, then trade it on paper with fake money. For Money, upload your files and see your value, gains and tax worked out.",
      "Free to start with no card; Basic and Pro raise the limits.",
      "Browse companies: every Indian and US company page, A to Z, and the NIFTY 50 and S&P 500 lists."] },
  { path: "/pricing", title: withBrand("Plans"),
    description: "What the Free, Basic and Pro plans include and cost. Prices are in rupees, with the dollar figure beside each, and charged in rupees.", index: true, canonical: "/plans", updated: "2026-10-08",     // the landing page scrolled to its prices: the plans page is the one address for them (R26-006, RC1-011)
    heading: "Plans and prices",
    summary: PLANS_SUMMARY },
  // /plans: the prices on their own page (the landing page scrolled to them is /pricing). Indexed, with its own address as the canonical
  // one, and listed in the sitemap (DK-006: it was noindex with no canonical, a page the sitemap and the menus point to)
  { path: "/plans", title: withBrand("Plans"),
    description: "Free, Basic and Pro side by side: what each plan includes and costs, with prices in rupees and about how much each is in dollars, and how to cancel.", index: true, updated: "2026-10-24",
    heading: "Plans and prices",
    summary: PLANS_SUMMARY },
  { path: "/faq", title: withBrand("Questions"),
    description: "Answers about StratLab: whether it gives tips or places real trades, how the four checks work, options, invite rewards, who can see your money data, and the app.", index: true, updated: "2026-10-08",
    heading: "Questions" },
  { path: "/library", title: withBrand("Strategy library"),
    description: "StratLab's own trading strategies, each with the rules that were tested, the results after costs and the four checks, shown as they came out on past prices.", index: true, updated: "2026-10-24",
    heading: "StratLab's own strategies",
    summary: ["Well-known rule sets that StratLab ran through its own backtest and up to four checks, each shown with the verdict it earned, the ones that failed as plainly as the ones that held up.",
      "Each strategy's page has the rules that were tested, the return after costs beside buy and hold, and the result of each check. A verdict describes the past, not what comes next, and nothing here is investment advice."] },
  { path: "/terms", title: withBrand("Terms"),
    description: "The terms for using StratLab: what it is, accounts, plans and payment, fair use, what you publish, market data and AI, and liability.", index: true, updated: "2026-12-25",
    heading: "Terms of service",
    summary: ["These terms cover your use of StratLab, the website and app at stratlab.studio. StratLab is a research and education tool: you test trading ideas on past market data and paper trade them with simulated money. No real orders are ever placed, and nothing on StratLab is investment advice.",
      "The terms cover your account, plans and payment, fair use, what you publish, market data and AI, liability, ending and changes."] },
  { path: "/privacy", title: withBrand("Privacy"),
    description: "What StratLab collects and why, who processes it, what your browser stores before and after sign-in, and how to see, correct or delete your data.", index: true, updated: "2026-12-24",
    heading: "Privacy policy" },
  { path: "/refunds", title: withBrand("Refunds"),
    description: "How to cancel a StratLab plan, the 7-day refund on a plan and how to ask. You can cancel any time from Account.", index: true, updated: "2026-12-25",
    heading: "Cancellation and refunds" },
  { path: "/contact", title: withBrand("Contact"),
    description: CONTACT_LINE, index: true, updated: "2026-09-26",
    heading: "Contact us",
    summary: [CONTACT_LINE,
      "Help: support@stratlab.studio. Billing and refunds: billing@stratlab.studio. Privacy requests: privacy@stratlab.studio."] },
  // AS1: /about is a page of its own (content/legal.ts, drawn by LegalPage like the policies and written whole into its HTML): what
  // StratLab is, who runs it, where the figures come from and how they are checked. Indexed, linked from every footer
  // (R10V-005 had kept it out of search results while it only scrolled the landing page to its three spaces)
  { path: "/about", title: withBrand("About"), description: "What StratLab is and who runs it, where its figures come from and how they are checked, and how to reach it. Facts, not advice.", index: true, updated: "2026-11-13",
    heading: "About StratLab" },
  // addresses that open the landing page at a place, or ask for sign-in: not pages of their own, so not indexed (the landing page is
  // what search engines list: /features is also kept out, by vercel.json's noindex header). Not indexed, so no canonical address either.
  { path: "/help", title: withBrand("Help"), description: "Help with StratLab: the questions people ask first, and how to reach a person.", index: false, heading: "Help" },
  { path: "/login", title: withBrand("Sign in"), description: "Sign in to StratLab with your Google account or your email address: no password to set up.", index: false, heading: "Sign in to StratLab" },
  { path: "/signup", title: withBrand("Sign up"), description: "Create a free StratLab account with your Google account or your email address. No card needed.", index: false, heading: "Sign up for StratLab" },
];

/** StratLab's own library strategies, [id, name], as backend/app/library_seed.py publishes them (backend test
 * test_review_r6v checks the two lists agree). The build writes each one's page with its own title, description and
 * address, so a crawler that doesn't run scripts never takes it for the home page (R6V-012). */
export const LIBRARY_SEEDS: [string, string][] = [
  ["seed-st-s2-in", "ST S2: Stage 2 + Supertrend · NIFTY 50 stocks"],
  ["seed-st-s2-us", "ST S2: Stage 2 + Supertrend · 20 of the largest US companies"],
  ["seed-ema-20-50-in", "20/50 EMA cross · NIFTY 50 stocks"],
  ["seed-ema-20-50-us", "20/50 EMA cross · 20 of the largest US companies"],
  ["seed-ema-20-50-eu", "20/50 EMA cross · 12 large European companies"],
  ["seed-ema-20-50-coin", "20/50 EMA cross · 10 large coins"],
  ["seed-ema-20-50-mcx", "20/50 EMA cross · 7 MCX mini contracts (metals and energy)"],
  ["seed-rsi2-revert-in", "RSI(2) mean reversion · NIFTY 50 stocks"],
  ["seed-rsi2-revert-us", "RSI(2) mean reversion · 20 of the largest US companies"],
  ["seed-rsi2-revert-uk", "RSI(2) mean reversion · 12 large UK companies"],
  ["seed-rsi2-revert-eu", "RSI(2) mean reversion · 12 large European companies"],
  ["seed-rsi2-revert-jp", "RSI(2) mean reversion · 12 large Japanese companies"],
  ["seed-breakout-52w-in", "52-week breakout with ATR stop · NIFTY 50 stocks"],
  ["seed-breakout-52w-us", "52-week breakout with ATR stop · 20 of the largest US companies"],
  ["seed-breakout-52w-eu", "52-week breakout with ATR stop · 12 large European companies"],
  ["seed-boll-squeeze-in", "Bollinger squeeze breakout · NIFTY 50 stocks"],
  ["seed-boll-squeeze-us", "Bollinger squeeze breakout · 20 of the largest US companies"],
  ["seed-orb-15m-fo", "Opening-range breakout (intraday) · 25 most liquid F&O stocks"],
  ["seed-golden-cross-in", "Golden cross · NIFTY 50 stocks"],
  ["seed-golden-cross-us", "Golden cross · 20 of the largest US companies"],
  ["seed-golden-cross-uk", "Golden cross · 12 large UK companies"],
  ["seed-golden-cross-cmd", "Golden cross · 14 global commodity futures"],
  ["seed-donchian-20-10-in", "Donchian 20/10 (turtle-style) · NIFTY 50 stocks"],
  ["seed-donchian-20-10-us", "Donchian 20/10 (turtle-style) · 20 of the largest US companies"],
  ["seed-donchian-20-10-jp", "Donchian 20/10 (turtle-style) · 12 large Japanese companies"],
  ["seed-donchian-20-10-coin", "Donchian 20/10 (turtle-style) · 10 large coins"],
  ["seed-donchian-20-10-fx", "Donchian 20/10 (turtle-style) · 7 major currency pairs"],
  ["seed-donchian-20-10-mcx", "Donchian 20/10 (turtle-style) · 7 MCX mini contracts (metals and energy)"],
  ["seed-donchian-20-10-cds", "Donchian 20/10 (turtle-style) · 4 rupee currency pairs"],
  ["seed-donchian-20-10-cmd", "Donchian 20/10 (turtle-style) · 14 global commodity futures"],
  ["seed-macd-cross-in", "MACD signal cross · NIFTY 50 stocks"],
  ["seed-macd-cross-us", "MACD signal cross · 20 of the largest US companies"],
  ["seed-macd-cross-uk", "MACD signal cross · 12 large UK companies"],
  ["seed-supertrend-in", "Supertrend flip · NIFTY 50 stocks"],
  ["seed-supertrend-us", "Supertrend flip · 20 of the largest US companies"],
  ["seed-supertrend-jp", "Supertrend flip · 12 large Japanese companies"],
  ["seed-bb-revert-coin", "Bollinger band reversion · 10 large coins"],
  ["seed-bb-revert-fx", "Bollinger band reversion · 7 major currency pairs"],
  ["seed-bb-revert-mcx", "Bollinger band reversion · 7 MCX mini contracts (metals and energy)"],
  ["seed-bb-revert-cds", "Bollinger band reversion · 4 rupee currency pairs"],
  ["seed-bb-revert-cmd", "Bollinger band reversion · 14 global commodity futures"],
  ["seed-ema-20-50-ls-fx", "20/50 EMA cross, long and short · 7 major currency pairs"],
  ["seed-ema-20-50-ls-cds", "20/50 EMA cross, long and short · 4 rupee currency pairs"],
];

/** Each library strategy's rules in words, by its slug (seed-<slug>-<group>), as backend/app/library_seed.py states them
 * (backend test test_review_r7v checks they agree): the opening words of the strategy's page before any script runs. */
export const LIBRARY_RULES: Record<string, string> = {
  "st-s2": "Enters when a stock is in Stage 2 (price above a rising 150-day average) and its price is above the Supertrend (10, 3); leaves when the price crosses back below the Supertrend.",
  "ema-20-50": "Enters when the 20-day exponential average crosses above the 50-day one; leaves when it crosses back below.",
  "rsi2-revert": "Enters after a sharp short-term drop (2-day RSI under 10) while the price is above its 200-day average; leaves when the 2-day RSI is back above 70.",
  "breakout-52w": "Enters when the price closes above the highest high of the previous 252 trading days (about 52 weeks); the stop is 3 times the 14-day ATR below the entry; leaves when the price closes below its 50-day average.",
  "boll-squeeze": "A quiet spell followed by a breakout: enters when the price closes above the upper Bollinger band (20, 2) after the previous day's ATR was under 2% of the price; leaves when the price closes below the middle band. The quiet spell is measured by ATR, a stand-in for a narrow band.",
  "orb-15m": "On 15-minute candles, from 09:45 to 11:30, enters when a candle closes above the day's high so far (after the first half hour); one trade a day, a 0.6% stop, a 1.2% target, and everything is closed at 15:15.",
  "golden-cross": "Enters when the 50-day average crosses above the 200-day average; leaves when it crosses back below (the death cross).",
  "donchian-20-10": "Enters when the price closes above the highest high of the previous 20 days; leaves when it closes below the lowest low of the previous 10 days; the stop is 2 times the 14-day ATR below the entry.",
  "macd-cross": "Enters when the MACD line (12, 26) crosses above its 9-day signal line while the price is above its 200-day average; leaves when the MACD line crosses back below the signal line.",
  "supertrend": "Enters when the price crosses above the Supertrend (10, 3); leaves when it crosses back below.",
  "bb-revert": "Enters when the price drops below the lower Bollinger band (20, 2); leaves when it closes back above the middle band.",
  "ema-20-50-ls": "Goes long when the 20-day exponential average crosses above the 50-day one and short when it crosses below; each position is closed when the two averages cross back.",
};

/** A library entry's strategy slug: "seed-golden-cross-in" → "golden-cross". */
export const librarySlug = (id: string) => id.replace(/^seed-/, "").replace(/-(in|us|fo|uk|eu|jp|coin|fx|mcx|cds|cmd)$/, "");

/** Where it was tested, unless the strategy's own name already says so ("Supertrend flip · 20 of the largest US companies"): by the
 * words shown, or by the group's own name (`group`, when `where` adds a count to it). */
export const whereShown = (name: string, where: string | null | undefined, group?: string | null) => {
  const n = name.toLowerCase();
  return where && !n.includes(where.toLowerCase()) && !(group && n.includes(group.toLowerCase())) ? where : null;
};

/** The lead of a verdict's headline, for a tab title: "117.1 points behind buy and hold after costs" from "117.1 points
 * behind buy and hold after costs; passed all 3 checks run." Without a headline, the verdict's label. */
const lead = (factHeadline?: string | null, label?: string | null) =>
  ((factHeadline ?? "").split(";")[0].trim() || (label ?? "").trim()).replace(/\.\s*$/, "");

/** Every verdict has four checks (lib/tradeUi CHECKS; this file takes no imports, the prerender script reads it). */
const ALL_CHECKS = 4;

/** LIVE20B-001 (auto105): the checks part of a strategy page's headline, "Held up: all 3 checks passed" or "1 of 3 checks passed"; null when
 * it didn't trade (the engine's own headline says so). The page's headline adds the return to it; the tab title keeps this part (rel105). */
export function checksLead(e: { ran?: boolean | null; stats?: { trades?: number | null } | null; verdict?: { passed?: number | null; total?: number | null } | null }): string | null {
  const v = e.verdict;
  if (e.ran === false || (e.stats?.trades ?? 1) <= 0 || !v?.total) return null;
  // ux132 (LIVE23B-006): `total` counts the checks that ran. "Held up" is for all four run and passed; when one was not run the headline says
  // so ("3 of 4 checks run, all passed"), never "Held up" as if every check had been done
  const passed = v.passed ?? 0, ran = v.total, ofFour = ran < ALL_CHECKS;
  if (ofFour) return passed >= ran ? `${ran} of ${ALL_CHECKS} checks run, all passed` : `${ran} of ${ALL_CHECKS} checks run, ${passed} passed`;
  return passed === ran ? `Held up: all ${ran} checks passed` : `${passed} of ${ran} checks passed`;
}

/** The longest title and description a search result shows whole: about 60 characters of title, 160 of description
 * (R10V-005: the verdict pages' titles ran to 117 characters and their descriptions to 293, which cut off the strategy's
 * name and StratLab). */
export const TITLE_MAX = 64;
export const DESCRIPTION_MAX = 160;

/** A strategy's short name for a title: "Stage 2 + Supertrend · NIFTY 50 stocks" is "Stage 2 + Supertrend" (the page and
 * the description say where it was tested). */
export const shortName = (name: string) => plainTerms(name).split(" · ")[0].trim();

/** `text` cut at a word to at most `max` characters, with "…" when it was cut. */
const cut = (text: string, max: number) => {
  if (text.length <= max) return text;
  const head = text.slice(0, Math.max(0, max - 1));
  return head.replace(/\s+\S*$/, "").replace(/[\s,;:·(+-]+$/, "") + "…";
};

/** A library strategy's tab title, the result first, as the page's headline leads with it (R7V-006: the title said
 * "Passed all 3 checks run" over a page that leads with "117.1 points behind buy and hold"), then a short strategy name and
 * StratLab, in at most TITLE_MAX characters: "117.1 points behind buy and hold: Supertrend flip · StratLab". Too long, the
 * lead says "pts", then the name loses its bracket, then its tail (R10V-005). */
export const libraryTitle = (name: string, factHeadline?: string | null, label?: string | null, checks?: string | null) => {
  // (rel105: the page's headline now leads with the checks, LIVE20B-001, so the tab title leads with them too)
  const l = checks || lead(factHeadline, label).replace(/\s+after costs$/i, "");
  const short = shortName(name);
  const make = (a: string, n: string) => withBrand(a ? `${a}: ${n}` : n);
  const abbreviated = l.replace(/\bpoints\b/, "pts");
  const bare = short.replace(/\s*\([^)]*\)/g, "").trim() || short;
  const clause = abbreviated.split(/;|,(?!\d)/)[0].trim();           // a long label ("Passed all 3 checks run, and returned…") to its first clause
  for (const [a, n] of [[l, short], [abbreviated, short], [abbreviated, bare], [clause, short], [clause, bare]]) {
    const t = make(a, n);
    if (t.length <= TITLE_MAX) return t;
  }
  return make(clause, cut(bare, TITLE_MAX - make(clause, "").length));
};

/** The sentences, in order, that fit in `max` characters: the first is always kept (cut if it alone is too long), each
 * later required one only whole, then each optional one that still fits, then the first closer that fits. */
const sentences = (required: string[], optional: string[], closers: string[], max: number) => {
  let out = "";
  const add = (t: string) => { const next = out ? `${out} ${t}` : t; if (next.length <= max) { out = next; return true; } return false; };
  required.forEach((t, i) => { if (!add(t) && i === 0) out = cut(t, max); });
  optional.forEach(add);
  closers.some(add);
  return out;
};

/** A library strategy's description for search results and link previews, in at most DESCRIPTION_MAX characters: the
 * headline first, then the strategy, with where it was tested only when its name doesn't already say it (R7V-006: "… 20 of the largest
 * US companies on 20 of the largest US companies"), then the entry's own reason and a closing line when they fit (R10V-005). */
export const libraryDescription = (e: { name: string; where?: string | null; group?: string | null; factHeadline?: string | null;
  headline?: string | null; reason?: string | null }) => {
  const on = whereShown(e.name, e.where, e.group);
  const one = (t?: string | null) => (t ?? "").replace(/\s+/g, " ").trim();
  const end = (t: string) => (t && !/[.!?]$/.test(t) ? `${t}.` : t);
  return sentences(
    [end(one(e.factHeadline ?? e.headline)), `${e.name}${on ? ` on ${on}` : ""}.`].filter(Boolean),
    [end(one(e.reason))].filter(Boolean),
    ["The rules, results after costs and the four checks, on past prices.", "The rules, results after costs and four checks.", "Rules and results after costs."],
    DESCRIPTION_MAX,
  ).replace(/\.\s*\./g, ".");
};

/** The scan's internal short name, spelled out: "ST S2: Stage 2 + Supertrend · NIFTY 50 stocks" becomes
 * "Stage 2 + Supertrend · NIFTY 50 stocks", and "Fresh ST S2" "Fresh Stage 2 + Supertrend" (lib/plainTerms.ts gives it to the app). */
export function plainTerms(text: string | null | undefined): string {
  return (text ?? "").replace(/\bST S2:\s*Stage 2 \+ Supertrend/g, "Stage 2 + Supertrend").replace(/\bST S2\b/g, "Stage 2 + Supertrend");
}

/** What a test group holds, said accurately: a group named "NIFTY 50 stocks" that holds 5 of them is "5 of the NIFTY 50
 * stocks", not "NIFTY 50 stocks (5)". A name with no number in it gets the count after it ("My banks · 3 in the test"). */
export function groupLabel(name: string, members?: number | null): string {
  if (members == null || !Number.isFinite(members) || members < 1) return name;
  const named = name.match(/\b(\d+)\b/);
  if (named) return Number(named[1]) === members ? name : `${members} of the ${name}`;
  return `${name} · ${members} in the test`;
}

/** What the build reads of a library entry from the server's public library (GET /public/library). */
export type LibraryEntryWords = {
  name?: string; reason?: string | null; market?: string; instrument?: { symbol?: string } | null;
  group?: { name: string; members?: unknown[] | null } | null;
  ran?: boolean | null; stats?: { trades?: number | null } | null;
  verdict?: { passed?: number | null; total?: number | null; fact_headline?: string | null; headline?: string | null; label?: string | null; fact_summary?: string | null; summary?: string | null } | null;
};

/** Where an entry was tested, as its page says it: the group with its count, else the instrument or the market. */
const testedOn = (e: LibraryEntryWords) =>
  e.group ? groupLabel(e.group.name, Array.isArray(e.group.members) ? e.group.members.length : null) : e.instrument?.symbol ?? e.market ?? null;

/** A library strategy's page: its own title, description and address, and its heading and rules as the opening words.
 * With its entry from the server (`e`, read at build time), the title, description and heading are the ones the page
 * shows once drawn, the result first (R8V-008: the raw page said "…: rules and verdict" while the drawn one led with
 * "117.1 points behind buy and hold after costs"). */
export const libraryMeta = (id: string, name: string, e?: LibraryEntryWords | null): PageMeta => {
  const rules = LIBRARY_RULES[librarySlug(id)] ? [`The rules: ${LIBRARY_RULES[librarySlug(id)]}`] : [];
  const about = "StratLab ran these rules through its own backtest on every stock in the group, after costs, and through the checks for luck: unseen years, a bad-luck drawdown, enough trades and, on a single stock, nearby settings. The page shows the return beside buy and hold and the result of each check. A verdict describes the past, not what comes next, and nothing here is investment advice.";
  const v = e?.verdict;
  const head = v ? (v.fact_headline ?? v.headline ?? "").trim() : "";
  if (e && v && head) {
    const shown = plainTerms(e.name ?? name);
    return {
      path: `/library/${id}`, index: true,
      title: libraryTitle(shown, v.fact_headline, v.label ?? v.headline, checksLead(e)),
      description: libraryDescription({ name: shown, where: testedOn(e), group: e.group?.name, factHeadline: v.fact_headline, headline: v.headline, reason: e.reason }),
      heading: head,
      summary: [shown, ...((v.fact_summary ?? v.summary) ? [String(v.fact_summary ?? v.summary)] : []), ...rules, about],
    };
  }
  // no entry from the server at build time: the strategy's own words, in the same lengths
  const plainTitle = (n: string) => withBrand(`${n}: rules and verdict`);
  const bare = shortName(name).replace(/\s*\([^)]*\)/g, "").trim();
  return {
    path: `/library/${id}`, index: true,
    title: [shortName(name), bare].map(plainTitle).find((t) => t.length <= TITLE_MAX) ?? plainTitle(cut(bare, TITLE_MAX - plainTitle("").length)),
    description: sentences([`${name}: the rules StratLab tested, the return after costs beside buy and hold, and the four checks.`],
      [], ["Facts about the past, not advice.", "Facts, not advice."], DESCRIPTION_MAX),
    heading: name,
    summary: [...rules, about],
  };
};

/** A landing-page address's own heading ("Plans and prices" at /pricing), the h1 the landing page shows there, so the
 * address's own HTML and the drawn page agree (R8V-008); none for the home page and addresses without their own page. */
export const landingHeading = (path: string): string | undefined => {
  const p = pageMeta(path);
  return p && p.path !== "/" && p.heading !== TAGLINE ? p.heading : undefined;
};

/** The line under such an address's own heading: its description (DI-033: /help, /faq, /pricing and /about each drew the
 * home page's hero). */
export const landingIntro = (path: string): string | undefined => (landingHeading(path) ? pageMeta(path)?.description : undefined);

/** What a page that is not in the table says: a sign-in page for an address inside the app, or a missing page. */
export const GATE_DESCRIPTION = "Sign in to StratLab to open this page.";
export const FEATURES_DESCRIPTION = "What StratLab does: test trading ideas on real prices, research companies from their filings, and track your holdings and tax.";
export const NOT_FOUND_DESCRIPTION = "There is no page at this address on StratLab.";
export const VERDICT_DESCRIPTION = "A strategy's verdict on past prices, shared by link: the result after costs and the four checks it was put through.";

const tidy = (path: string) => (path.split(/[?#]/)[0].replace(/\/+$/, "") || "/");

/** Signed-in addresses a visitor can land on that have no page of their own: they say what the page they lead to says
 * (/upgrade opens Plans), or have a description of their own. Not written as pages by the build. */
export const GATE_ALIASES: Record<string, string> = { "/upgrade": "/pricing" };
export const GATE_DESCRIPTIONS: Record<string, string> = { "/features": FEATURES_DESCRIPTION };

/** The table's entry for an address, if it has one. */
export const pageMeta = (path: string): PageMeta | undefined => PAGES.find((p) => p.path === tidy(path));

/** The full web address for a path on the site. */
export const absolute = (path: string) => SITE + (path === "/" ? "/" : path);

/** The pages a sitemap lists: indexable, and the page itself rather than an alias or a page whose canonical address is another's. */
export const sitemapPages = (): Pick<PageMeta, "path" | "updated">[] =>
  [...PAGES.filter((p) => p.index && (p.canonical ?? p.path) === p.path), TAX_SITEMAP];
/** tax122: the advance-tax landing's address in the sitemap. Its words (content/taxLanding.ts) stay out of this file, which the landing page downloads (R5V-020). */
const TAX_SITEMAP = { path: "/tax/advance-tax", updated: "2026-12-03" };
