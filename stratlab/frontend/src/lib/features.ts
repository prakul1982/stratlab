import { searchWords } from "./helpTopics";
import { ALL_PAGES, NAV } from "./nav";
import { placeLabel } from "./placeTrail";

/** Everything StratLab can do, with the words people might search for. Used by search and the home page grid.
 * `to` is a route; "@notebook", "@market" and "@verdict" mean the notebook you're in (or your latest one). */
export interface Feature {
  id: string; title: string; what: string; to: string; words: string; home?: boolean;
  state?: Record<string, unknown>; level?: "all" | "advanced";
  /** Which goal it serves on the home page, grouped and ordered by what the user came for. */
  goal?: Goal;
  /** The plan feature (plans.ts) it needs, so a home tile is tagged for a plan without it (DP1-020). */
  flag?: string;
  /** Other whole names it goes by (IA-1: a tab's own name and its old one), each as good as the title when typed in full. */
  names?: string[];
}

export type Goal = "find" | "understand" | "test" | "trade";

export const FEATURES: Feature[] = [
  { id: "trade_home", title: "Trade", what: "The strategy lab: your notebooks, paper trading and options in one place.", to: "/trade",
    words: "trade trading home strategy lab notebooks paper options overview space" },
  { id: "invest_home", title: "Invest", what: "Your watchlist at a glance, today's results and red flags, and any company to look up.", to: "/invest",
    words: "invest investing home research watchlist results red flags overview space" },
  { id: "money_home", title: "Money", what: "Your holdings, this year's capital gains tax estimate and everything you own.", to: "/money",
    words: "money personal finance net worth wealth home holdings tax overview space my money" },
  { id: "idea", title: "Test an idea", what: "Describe a strategy in plain words and get an honest verdict on years of real prices.", to: "/new",
    words: "new notebook backtest test idea strategy rules describe plain english build", home: true, goal: "test" },
  { id: "research", title: "Research a company", what: "Price, key numbers, results, news and an AI read that ends with ideas to test.", to: "/research",
    words: "company stock fundamentals analysis ai read valuation news research", home: true, goal: "understand" },
  { id: "group", title: "Test on a whole group", what: "Run one set of rules on NIFTY 50, F&O stocks, the largest US companies, big coins or your own list.", to: "@market",
    words: "group basket portfolio universe scanner momentum nifty 50 many stocks list", home: true, goal: "test" },
  { id: "options", title: "Paper trade options", what: "Straddles, strangles, iron flies, condors or any structure, filled at the live bid and ask, same-day only.", to: "/options",
    words: "options straddle strangle iron fly condor spread ce pe nifty banknifty sensex fno f&o expiry expiries", home: true, goal: "trade" },
  { id: "options_greeks", title: "Option Greeks and what-if", what: "IV, delta, gamma, theta and vega for every strike and your position, the payoff today, and sliders for spot, IV and days.",
    to: "/options", words: "greeks delta gamma theta vega iv implied volatility what if whatif slider payoff today t+0 before expiry roll adjust black",
    level: "advanced", goal: "trade" },
  { id: "positioning", title: "Derivatives positioning", what: "Participant-wise open interest, FII/DII cash flows, PCR, max pain, OI by strike and ATM IV.",
    to: "/trade/positioning", words: "positioning fii dii pro client participant open interest oi pcr put call ratio max pain iv implied volatility flows cash fno f&o derivatives",
    goal: "trade" },
  { id: "options_signal", title: "Options on your own signal", what: "Let a notebook's rules decide: long buys your structure, short buys its mirror, same-day only.", to: "/options?enter=rules",
    words: "options signal ema rsi rules trigger buy call put directional", home: true, level: "advanced", goal: "trade" },
  { id: "library", title: "Strategy library", what: "StratLab's own strategies and ones people published, each with the verdict it earned. Copy one and re-test it.", to: "/library",
    words: "library community shared strategies browse copy others public published marketplace", home: true, goal: "test" },
  { id: "publish", title: "Publish to the library", what: "Share a strategy's rules with its verdict. From a verdict: Share verdict → Publish.", to: "@verdict",
    words: "publish library share rules community" },
  { id: "phone", title: "Install on your phone", what: "Put StratLab on your home screen and get trade alerts and the daily report as notifications.", to: "/app",
    words: "install app phone mobile home screen notifications push alerts pwa android iphone" },
  { id: "import", title: "Import a strategy", what: "Pine Script, Python, MetaTrader, AmiBroker, a config file or plain words.", to: "/import",
    words: "import pine script tradingview python metatrader amibroker config json bot code upload", home: true, goal: "test" },
  { id: "paper", title: "Paper trade", what: "Run rules live on real prices with fake money, until you stop them.", to: "/paper",
    words: "paper trading live forward test sessions running fake money simulate", home: true, goal: "trade" },
  { id: "risk", title: "All running sessions together", what: "Open value, today, total P&L, worst day and worst fall across every paper session.", to: "/paper",
    words: "risk exposure portfolio overview all sessions combined drawdown worst day total pnl" },
  { id: "walkforward", title: "Walk-forward test", what: "Re-tune on the past, trade the next unseen stretch, repeat. On any verdict.", to: "@verdict",
    words: "walk forward walkforward out of sample optimise optimize tune robust", level: "advanced" },
  { id: "similar", title: "Does it work on similar stocks?", what: "Run the same rules on about 10 similar instruments. On any verdict.", to: "@verdict",
    words: "similar stocks peers other instruments robustness generalise", level: "advanced" },
  { id: "compare", title: "Compare tests", what: "Two runs side by side: what changed and whether it helped.", to: "@notebook",
    words: "compare tests experiments runs versions diff side by side" },
  { id: "fast", title: "Faster group entries and a spread limit", what: "Enter on the live price, skip stocks whose spread is too wide. When you paper trade a group.", to: "@notebook",
    words: "fast entries tick live price spread liquidity filter minimum price group", level: "advanced" },
  { id: "share", title: "Share a verdict", what: "A card from your phone or a public link. Your rules stay private.", to: "@verdict",
    words: "share link card image whatsapp twitter public verdict" },
  { id: "alerts", title: "Alerts and the daily report", what: "On your phone or by email for each trade, and a report after the market closes.", to: "/settings#notifications",
    words: "alerts telegram email notifications daily report close", home: true, goal: "trade", flag: "alerts" },
  { id: "themes", title: "Themes", what: "Map a sector or trend and see the listed companies linked to it.", to: "/research/themes", words: "themes sector industry shortlist ev defence banks", goal: "understand" },
  { id: "pulse", title: "Market mood", what: "Index levels, headlines and today's mood.", to: "/research/pulse", words: "market pulse today news mood indices" },
  { id: "rcompare", title: "Compare companies", what: "Two companies side by side with an AI read, or two to four side by side from their own filings.", to: "/research/compare", words: "compare companies versus vs", home: true, goal: "understand" },
  { id: "watchlist", title: "Watchlist", what: "Companies you're keeping an eye on.", to: "/research/watchlist", words: "watchlist saved favourites" },
  { id: "scan", title: "Trend scan", what: "Which stocks are in a rising trend (Stage 2) with the Supertrend line also pointing up, with a daily watchlist alert.", to: "/research/scan",
    words: "scan screener stage 2 stage two supertrend st s2 weinstein signals alert", home: true, goal: "find", flag: "scans" },
  { id: "rotation", title: "Sector rotation", what: "Which sectors lead, weaken, lag or improve against the market. Click one to see its stocks.", to: "/research/rotation",
    words: "sector rotation relative strength momentum quadrant leading lagging improving weakening rrg sectors", home: true, goal: "find" },
  { id: "breadth", title: "Market breadth", what: "How many stocks rose or fell, sit above their 50- and 200-day averages or made 52-week highs and lows, with McClellan and sectors.", to: "/invest/breadth",
    words: "market breadth advance decline advances declines a/d line ad ratio mcclellan oscillator summation index new highs lows 52 week dma moving average stage 2 trin arms thrust sector breadth nifty 500 midcap smallcap" },
  { id: "heatmap", title: "Heatmap", what: "A market as tiles: each company sized by its market value and coloured by its change over a day to a year, grouped by sector. India and the US, or one theme's companies.", to: "/invest/heatmap",
    words: "heatmap heat map treemap tiles sector map gainers losers movers market cap" },
  { id: "movers", title: "Market movers", what: "The biggest gainers and losers of the day or over a longer time, the most traded, volume spikes and new 52-week highs and lows, India and the US. The top 5 of each list on every plan; every row, any index and the CSV on Basic.", to: "/invest/movers",
    words: "movers top gainers losers most active traded volume spikes shockers 52 week high low" },
  { id: "filings", title: "Filings and red flags", what: "Fund raises (QIP), pledges, resignations and defaults your watchlist companies filed, with an evening alert.", to: "/research/filings",
    words: "filings announcements red flags qip fund raise preferential rights issue pledge resignation auditor default sebi rating downgrade nse bse alert", home: true, goal: "find", flag: "filings" },
  { id: "deepdive", title: "Company full analysis", what: "Open any Indian or US company, then Full analysis: 10 years of numbers, its business, capex plans and whether management delivered.", to: "/research",
    words: "deep dive business model segments capex capacity expansion growth margins cash flow free cash flow presentation concall transcript management guidance report card promises checklist deck slides powerpoint pptx", home: true, goal: "understand" },
  { id: "investor", title: "Watchlist at a glance", what: "Every watchlist company, India or US, on one page: trend, sector, red flags, checklist and management's track record.", to: "/research/investor",
    words: "investor home dashboard watchlist checklist report card management track record long term", home: true, goal: "find", flag: "investor_home" },
  { id: "holdings", title: "My Holdings", what: "Upload your holdings file from Zerodha, Groww, Upstox, Angel One, ICICI Direct or HDFC Securities: value, P&L, sectors and each stock's filings.", to: "/holdings",
    words: "holdings portfolio my stocks import upload broker zerodha console kite groww upstox angel one icici direct hdfc securities csv excel xlsx pnl p&l profit loss value sector allocation", home: true, goal: "find" },
  { id: "networth", title: "Net worth", what: "Everything you own minus what you owe: stocks, EPF, PPF, NPS, FDs, gold, property and loans, with your insurance policies.", to: "/money/net-worth",
    words: "net worth networth assets liabilities epf ppf nps fd rd fixed deposit recurring gold sgb sovereign gold bond property cash crypto loan emi prepay prepayment home loan insurance policy premium term health money" },
  { id: "sip_test", title: "Test a SIP", what: "What a SIP into stocks or ETFs would have done on past prices, with charges, a step-up or a dip rule, and a lump sum beside it.", to: "/money/sip-test",
    words: "sip stock sip etf sip systematic investment plan monthly weekly daily step up dip rule lump sum xirr niftybees goldbees test", goal: "test" },
  { id: "rates", title: "Rates after tax", what: "T-bill cut-offs, government bond yields, the repo rate, this quarter's small savings rates and your deposits, each after tax at your rate.", to: "/money/rates",
    words: "rates fixed income fd fixed deposit t-bill treasury bill g-sec government bond repo ppf scss ssy nsc kvp post office small savings floating rate bond after tax yield slab tds" },
  { id: "news", title: "News and newsletters", what: "A short brief after each market close, for India, the US and the companies you follow. On the page or by email.", to: "/news",
    words: "news newsletter brief digest email daily weekly market close my stocks watchlist headlines", goal: "find" },
  { id: "plans", title: "Plans", what: "What each plan includes.", to: "/plans", words: "plans pricing upgrade pro basic free price billing" },
  { id: "account", title: "Account", what: "Your profile, plan, usage, invoices and how you sign in.", to: "/account",
    words: "account profile usage invoices sign in security sign out data delete" },
  { id: "settings", title: "Settings", what: "Where alerts and emails go, what you see first, the theme and a check of every data and AI service.", to: "/settings",
    words: "settings notifications emails newsletters theme dark light experience level focus connected accounts connection check" },
  { id: "assistant", title: "Connect an AI assistant", what: "Keys that let Claude or ChatGPT use your StratLab, each one revocable.", to: "/assistant",
    words: "assistant ai claude chatgpt mcp key connect" },
  { id: "invite", title: "Invite friends", what: "Your invite link, and the free months you earn when friends join.", to: "/invite",
    words: "invite friends referral link free month share" },
];

/** Features that only name a page already in the menu (lib/nav.ts) add their words to that page instead of listing twice.
 * These stay on their own: they are a part of a page with a name people look for. */
const OWN_ROW = ["options_greeks", "risk", "deepdive"];

const EXTRA: Feature[] = [
  { id: "features", title: "All features", what: "Every page by space and menu entry, with what it is for in a line.", to: "/features",
    words: "all features pages list everything index menu map sitemap browse what can stratlab do where is" },
  { id: "mine_home", title: "My space", what: "Your net worth, today's change, the markets, what is coming up and your watchlist, in the order you choose.", to: "/mine",
    words: "mine my space home customise customize pinned dashboard today pnl net worth coming up" },
  // the pages and actions people look for by name that aren't in a space's menu (DI-003, DI-014)
  { id: "help", title: "Help", what: "The tour, every explanation StratLab has written, the connection check and how to reach a person.", to: "/help",
    words: "help support faq questions how do i guide tour stuck problem explanations articles" },
  { id: "contact", title: "Contact us", what: "Write to a person at StratLab.", to: "/contact",
    words: "contact us support email write person human team complaint feedback reach" },
  { id: "theme", title: "Theme: dark or light", what: "Dark, light or the same as your device, in Settings → Experience.", to: "/settings#theme",
    words: "dark mode light mode theme appearance night colours colors" },
  // bet 3: the share links a person made to deep dives and themes, on Account
  { id: "shares", title: "Shared research links", what: "The public links you made to company analyses and themes, each one open or turned off.", to: "/account#shares",
    words: "share shared link links public snapshot research deep dive theme turn off unshare" },
  { id: "signout", title: "Sign out", what: "Sign out of StratLab in this browser.", to: "@signout",
    words: "sign out log out logout signout leave" },
];

/** The pages that belong to the person, not to a market: a search that names one gets no "strategy ideas" (DI-003). */
export const OWN_PAGES = ["account", "settings", "plans", "assistant", "invite", "phone", "help", "contact", "theme", "signout", "features", "mine_home", "shares"];

/** What search looks through: every page in the menu (by its name, its one-liner and the everyday words for it, such as "MTF"
 * or "borrowed money" for Margin funding), then the features that are not a page of their own. */
const SEARCHABLE: Feature[] = (() => {
  const merged = new Map<string, string[]>();
  const alone: Feature[] = [];
  for (const f of FEATURES) {
    if (!OWN_ROW.includes(f.id) && ALL_PAGES.some((l) => l.page.to === f.to)) merged.set(f.to, [...(merged.get(f.to) ?? []), f.words]);
    else alone.push(f);
  }
  // IA-1: a tab is found by its new name, its entry's and its old one, and says where it is now: "Find stocks › Figures (Screener)"
  const pages: Feature[] = ALL_PAGES.map((l) => ({
    id: `page:${l.page.to}`, title: placeLabel(l, true), what: l.page.line, to: l.page.to,
    words: [l.page.label, l.page.words, ...(merged.get(l.page.to) ?? []), NAV[l.space].label, l.group.label].join(" "),
    // the entry's own name ("Find stocks", "Calendar") is its first tab's
    names: [l.page.label, l.page.was, l.group.pages.length > 1 ? `${l.group.label} ${l.page.label}` : null, l.group.pages[0] === l.page ? l.group.label : null].filter((x): x is string => !!x).map((x) => x.toLowerCase()),
  }));
  return [...pages, ...alone, ...EXTRA];
})();

const tokensOf = (s: string) => s.toLowerCase().split(/[^a-z0-9&]+/).filter(Boolean);

/** Two words one typo apart: a letter changed, added or dropped, or two side by side swapped ("relaince", "setings"). */
export function oneTypo(a: string, b: string): boolean {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  if (a.length === b.length) return a.slice(i + 1) === b.slice(i + 1) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}

/** How a typed word is found among a feature's words: 2 as a word or the start of one (or inside a long one, "forward" in
 * "walkforward"), 1 a typo away (words of five letters or more, same first letter), 0 not at all. Letters inside a word no
 * longer count ("sign" is not "signal" for "sign out", DI-003). */
function wordHit(w: string, toks: string[], hay: string): number {
  if (/[^a-z0-9]/.test(w)) return hay.includes(w) ? 2 : 0;       // "p&l", "a/d", "t+0" as written
  if (toks.some((t) => t === w || (w.length >= 2 && t.startsWith(w)))) return 2;
  if (w.length >= 5 && hay.includes(w)) return 2;
  if (w.length >= 5 && toks.some((t) => t[0] === w[0] && t.length >= 5 && oneTypo(w, t))) return 1;
  return 0;
}

export function match(q: string, limit = 6): Feature[] {
  const text = q.toLowerCase().trim();
  const words = searchWords(q);         // "what is walk-forward?" looks for walk and forward, not "is" inside "list"
  if (!words.length) return [];
  const typoOnly = new Set<Feature>();       // found only by a word one typo away
  const scored = SEARCHABLE.map((f) => {
    const title = f.title.toLowerCase();
    const hay = `${title} ${f.words}`.toLowerCase();
    const tt = tokensOf(title), ht = tokensOf(hay);
    let solid = false;
    let s = words.reduce((n, w) => {
      const inTitle = wordHit(w, tt, title);
      const inWords = inTitle ? 0 : wordHit(w, ht, hay);
      if (inTitle === 2 || inWords === 2) solid = true;
      return n + (inTitle === 2 ? 3 : inTitle === 1 ? 2 : inWords ? 1 : 0);
    }, 0);
    if (words.length > 1 && (hay.includes(text) || hay.includes(words.join(" ")))) s += 4;       // the whole phrase ("borrowed money") counts for more than its words
    if (title === text || f.names?.includes(text)) s += 6;
    // a page whose own name holds the word stands before the pages that only share its group's name ("ipo": "Results & IPOs › IPOs" before "Results & IPOs › Results")
    const own = tokensOf(title.split("›").pop() ?? title);
    if (words.every((w) => own.some((t) => t === w || t === `${w}s`))) s += 1;
    if (s > 0 && !solid) typoOnly.add(f);
    return [s, f] as const;
  }).filter(([s]) => s > 0);
  scored.sort((a, b) => b[0] - a[0]);
  // a typo's guess is for when nothing is found as typed: "contact" is Contact us, not also "F&O changes" (contracts), RC2B-030
  if (typoOnly.size < scored.length) for (let n = scored.length - 1; n >= 0; n--) if (typoOnly.has(scored[n][1])) scored.splice(n, 1);
  // a page named outright ("sign out", "dark mode") leaves out pages that share only one of its words (DI-003)
  const best = scored[0]?.[0] ?? 0;
  return scored.filter(([s]) => best < 8 || s * 3 >= best).slice(0, limit).map(([, f]) => f);
}

/** Resolve "@notebook", "@market" and "@verdict" against where you are and your latest notebook. */
export function resolve(to: string, path: string, latest: { id: string } | null): string {
  if (!to.startsWith("@")) return to;
  const m = path.match(/^\/n\/([^/]+)(?:\/e\/(\d+))?/);
  const id = m?.[1] ?? latest?.id;
  if (!id) return to === "@market" ? "/new?then=group" : "/new";
  if (to === "@market") return `/n/${id}/market#group`;
  if (to === "@verdict" && m?.[2]) return path;
  return `/n/${id}`;
}
