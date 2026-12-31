import { NAV_GROUPS, type NavEntry } from "./navGroups";

/** The whole map of StratLab: which page lives in which menu entry of which space. The sidebar, the tabs at the top of a
 * page, the entries' own pages, the breadcrumb, "All features", "More you can do" and ⌘K are all drawn from this one list,
 * so a page added here shows up in all of them. Keep it in the order people use things.
 *
 * IA-1 (owner, 29 Oct: "43 menu entries → about 15, nothing removed"): a menu entry (a NavGroup) is one page of tabs, and
 * each of its tabs (a NavPage) is a page that was an entry of its own before. Every tab keeps the address it always had,
 * so links in emails, briefs, the blog and bookmarks open the right tab; `was` keeps the old menu name for search, Help
 * and the "(Screener)" in a search result. */
export type SpaceId = "trade" | "invest" | "money";

export interface NavPage {
  /** The page's own address; its tab links here. */
  to: string;
  /** Its name in the breadcrumb, the menu and its card, and as a tab unless `tab` gives a shorter one. */
  label: string;
  /** A shorter name for its tab, where the entry's name says the rest ("Updates" under Companies): a laptop's row of tabs
   * shares one line with the breadcrumb, and a second line would put every title of the entry 40px lower (ui-lint R17). */
  tab?: string;
  /** One line on what it is for (a card on the entry's page, the line on "All features"). */
  line: string;
  /** A fuller line for its card on the entry's page. */
  blurb: string;
  /** Everyday words people might search for ("MTF", "borrowed money"): ⌘K finds the page by these too. */
  words: string;
  /** Name of a sidebar icon (ICONS in components/SideIcons). */
  icon: string;
  /** Other addresses that are part of this page (a company's page is part of "Look up a company"). */
  also?: RegExp;
  /** Plan feature flag (plans.ts) when the page is on a paid plan. */
  flag?: string;
  /** Only part of the page is on `flag`'s plan, and the page has no gate of its own (lib/gates.ts): its card says
   * "Basic for part" (My Holdings' filings and dividends, DP2-009). */
  part?: boolean;
  /** The name it had in the menu before IA-1, when that was another ("Figures" for Find stocks' Screener). */
  was?: string;
  /** A page of the entry every space shares (Calendar): the space it belongs to, which its address already says. */
  space?: SpaceId;
}
export interface NavGroup {
  id: string; label: string; blurb: string;
  /** The sidebar's icon for the entry (ICONS in components/SideIcons). */
  icon: string;
  /** What is inside, in a few plain words: the menu's second line under the name (one line at 272px: at most WHAT_MAX letters, unit/menu.test.mjs). */
  what: string;
  /** Its tabs, in order (one page: no tabs). */
  pages: NavPage[];
  /** The ids of the menu groups it took over (IA-1), so an old group page (/trade/g/build-and-test) opens this one. */
  was?: string[];
  /** Shared by every space (the Calendar): where it opens from each space, pre-filtered for that space. */
  start?: Partial<Record<SpaceId, string>>;
  /** Fixed in the sidebar's top part in every space (the Calendar, cal94), so in no space's menu list. */
  fixed?: boolean;
}

const fromData = (to: string): NavEntry | undefined =>
  [...NAV_GROUPS.Trade, ...NAV_GROUPS.Invest, ...NAV_GROUPS.Money].find((e) => e.to === to);

/** A page whose texts are already written for its card on a space's home (NAV_GROUPS) reuses them. */
function page(to: string, label: string, icon: string, words: string, o: { line?: string; blurb?: string; also?: RegExp; flag?: string; part?: boolean; was?: string; space?: SpaceId; tab?: string } = {}): NavPage {
  const d = fromData(to);
  const line = o.line ?? d?.title ?? o.blurb ?? d?.blurb ?? label;
  // the old name is one of the words search looks through, so "Figures" still finds Find stocks' Screener
  return { to, label, icon, words: o.was ? `${o.was.toLowerCase()} ${words}` : words, line, blurb: o.blurb ?? d?.blurb ?? line,
    also: o.also, flag: o.flag, part: o.part, was: o.was, space: o.space, tab: o.tab };
}

/** One Calendar (IA-1 item 3; cal94, owner 26 Nov: "one Calendar, fixed in the sidebar"): every date that matters, fixed in the sidebar's
 * top part under "Ask or do anything" in every space, and in no space's menu list. It opens on the dates for where you are (`start`):
 * Trade on the market events and F&O expiries, Money on the person's own money dates, anywhere else on every date (your stocks' when
 * you have a watchlist or holdings). One row of filters inside it switches; the Calendar's two old addresses are two of them, so a link
 * to either still opens it on that filter. The research tables (results, corporate actions, IPOs, earnings calls) are Invest's. */
export const CALENDAR: NavGroup = {
  id: "calendar", label: "Calendar", icon: "calendar", what: "Every date ahead", fixed: true,
  // kept short, with no card texts of its own (it has no page of cards): this map is in the visitor's first download (e2e/review-r5's budget)
  blurb: "Every date that matters: results, dividends and splits, IPOs, market events and expiries, and your money dates.",
  start: { trade: "/trade/events", invest: "/calendar", money: "/money/calendar" },
  pages: [
    page("/calendar", "Calendar", "calendar", "calendar all dates upcoming week ahead what is coming dates results dividends splits ex date ipo open close listing rbi fed expiry holiday tax due my stocks",
      { line: "Every date ahead: results, dividends and splits, IPO dates, market events and expiries, and your own money dates.", space: "invest" }),
    page("/trade/events", "Market events & expiries", "calendar", "market events calendar rbi policy fed data releases budget index changes expiry expiries weekly monthly f&o expiry holidays results dates",
      { was: "Market events", space: "trade" }),
    page("/money/calendar", "My money dates", "calendar", "money calendar tax due dates advance tax itr results dividends maturities premiums emi expiries own dates feed reminders",
      { was: "Money calendar", space: "money" }),
  ],
};

/** Invest's research tables of dates (cal94: they were tabs of the Calendar; the Calendar links to each and lists their dates). */
const COMPANY_DATES: NavGroup = {
  id: "company-dates", label: "Results & IPOs", icon: "calendar", what: "Results, dividends, calls", was: ["company-news"],
  blurb: "Results days, corporate actions, IPOs and results calls: the tables behind the Calendar.",
  pages: [
    page("/research/results", "Results", "calendar", "results quarterly earnings calendar results dates q1 q2 q3 q4 profit revenue announcement board meeting", { line: "Results days for your stocks, or every company, week by week.",
        // its card on the entry's page said one short line beside two of three or four: a 90px hole in it at 1280 (ui-lint R13, item 43)
        blurb: "Each company's results day this week and next, its latest quarter's revenue and profit against a year before, and how its price moved on past results days." }),
    page("/research/corporate-actions", "Corporate actions", "calendar", "corporate actions dividend dividends ex date record date bonus issue stock split rights buyback demerger", { line: "Dividends, bonus issues and splits by ex-date, for your stocks or every company.",
        blurb: "Dividends, bonus issues, splits, buybacks, rights issues and demergers by ex-date, with the record date, the amount or ratio and a dividend's yield at today's price." }),
    page("/invest/ipos", "IPOs", "calendar", "ipo ipos initial public offering new issue public issue drhp rhp red herring prospectus price band lot size subscription subscribed times allotment listing listing gain sme mainboard s-1 f-1 prospectus nasdaq nyse upcoming open closed recently listed",
      { flag: "ipo_alerts", also: /^\/invest\/ipos\/[^/]+$/,
        line: "India's and the US's IPOs: dates, price band, lot, bids and how a listing has traded against its issue price.",
        blurb: "Upcoming, open, closed and recently listed IPOs for India and the US, each with its price band, lot, size, bids by category and the facts in its offer document." }),
    page("/research/earnings-calls", "Earnings calls", "calendar", "earnings call calls concall con call conference call analyst meet investor meet analysts institutional investors webcast dial in transcript transcripts recording audio presentation results call schedule of meet",
      { flag: "earnings_calls", part: true, tab: "Calls", line: "Results calls and analyst meets coming up, with the notice and webcast link, and transcripts after.",
        blurb: "Every results call and meeting with analysts or investors in India, from the companies' own notices, and US results sessions; after a call, its transcript, recording and presentation once filed." }),
  ],
};

// said once: the Themes entry's blurb and its one tab's line (the same words twice cost the first download, which carries this file)
const THEMES_LINE = "Map a sector or trend and see the listed companies linked to it.";

export const NAV: Record<SpaceId, { label: string; home: string; groups: NavGroup[] }> = {
  trade: {
    label: "Trade", home: "/trade", groups: [
      // first, right under Trade home (owner, 5 Nov: "put it at top like below trade home"): a person's own trades before the tools
      { id: "my-trades", label: "Trade journal", icon: "news", what: "Your real trades, judged", blurb: "Your real trades, looked at honestly.", pages: [
        page("/trade/journal", "Trade journal", "book", "trade journal round trips tradebook import pnl charges notes real trades review mistakes win rate my trades"),
      ] },
      { id: "strategies", label: "Strategies", icon: "layers", what: "Notebooks, library, import", was: ["build-and-test"],
        blurb: "Turn an idea into rules and test it on years of real prices after costs, start from a strategy someone published, or bring your own.", pages: [
        page("/notebooks", "Notebooks", "book", "notebook backtest test idea strategy rules describe plain english build new test experiment verdict",
          { line: "Describe a trading idea in plain words and test it on years of real prices.",
            blurb: "Each notebook holds one idea: its rules, every test run on real prices after costs, and the verdict with its four checks for luck.", also: /^\/(new|n\/.*)$/ }),
        page("/library", "Strategy library", "library", "library community shared strategies browse copy others public published marketplace publish share rules",
          { line: "StratLab's own strategies and ones people published, each with its verdict. Copy one and re-test it." }),
        page("/import", "Import", "upload", "import pine script tradingview python metatrader amibroker config json bot code upload convert",
          { was: "Import a strategy", line: "Bring a strategy from Pine Script, Python, MetaTrader or AmiBroker, or a config file.", blurb: "Pine Script, Python, MetaTrader, AmiBroker, a config file or plain words: StratLab turns it into rules you can read, edit and test." }),
        page("/options/backtest", "Options backtest", "layers", "options backtest straddle strangle condor end of day bhavcopy expiry weekday delta premium stt costs nifty banknifty finnifty sensex",
          { line: "Test a structure from the Options builder on the exchange's end-of-day prices, with the four luck checks.", blurb: "Your options structure tested on the exchanges' daily prices, entered by weekday, days before expiry or a notebook's signal, with costs and the four luck checks.", flag: "options_backtest" }),
      ] },
      { id: "practise", label: "Practise", icon: "markets", what: "Paper, options, replay",
        blurb: "Trade with fake money: rules live on real prices, option structures at the live bid and ask, your own alerts, or past candles. Nothing here sends a real order.", pages: [
        page("/paper", "Paper trading", "pulse", "paper trading live forward test sessions running fake money simulate practice demo risk exposure all sessions",
          { line: "Run a notebook's rules live on real prices with fake money, until you stop them.", blurb: "Run rules live on real prices with fake money. Every session keeps its orders, its open position and its running result.", also: /^\/(paper|options\/s)\/.*$/ }),
        page("/options", "Options builder", "layers", "options straddle strangle iron fly condor spread ce pe nifty banknifty sensex fno f&o greeks delta gamma theta vega iv payoff what if expiry expiries",
          { line: "Build straddles, strangles, condors or any legs and paper trade them at the live bid and ask.", blurb: "Straddles, strangles, iron flies, condors or any structure, filled at the live bid and ask, with Greeks and a what-if payoff." }),
        page("/trade/signals", "Forward test", "pulse", "forward test signal signals webhook tradingview chartink alert alerts paper live out of sample go forward",
          { line: "Run your strategy forward on paper: each TradingView or Chartink alert is filled at StratLab's own price.", also: /^\/trade\/signals\/.*$/, flag: "signal_webhooks" }),
        page("/trade/replay", "Chart replay", "lens", "chart replay practise past candles bar replay manual trading practice journal", { flag: "chart_replay" }),
      ] },
      { id: "fo-desk", label: "F&O desk", icon: "rows", what: "Positions, lots, auction", blurb: "What the futures and options market is doing: who holds what, what is changing, how the closing auction prices.", pages: [
        page("/trade/positioning", "Positioning", "layers", "positioning fii dii pro client participant open interest oi pcr put call ratio max pain iv implied volatility flows cash fno f&o derivatives vix stock futures buildup rollover basis mwpl",
          { also: /^\/trade\/positioning\/stocks$/ }),
        page("/trade/fo-changes", "F&O changes", "calendar", "f&o changes lot size lot revisions entering leaving fno list ban expiry day contract exchange circular"),
        page("/trade/closing-auction", "Closing auction", "pulse", "closing auction reference price indicative price settlement expiry day"),
      ] },
    ],
  },
  invest: {
    label: "Invest", home: "/invest", groups: [
      // first, above Companies, its own row (owner, 18 Nov: "put it at top like above the companies"): the one Themes entry in the menu
      { id: "themes", label: "Themes", icon: "layers", what: "An industry, part by part", blurb: THEMES_LINE, pages: [
        page("/research/themes", "Themes", "compass", "themes sector industry shortlist ev defence banks trend map listed companies value chain", { line: THEMES_LINE }),
      ] },
      { id: "companies", label: "Companies", icon: "building", what: "Look up, compare, filings",
        blurb: "Look up any Indian or US company, put two side by side, read the monthly and quarterly updates companies file, or find where a holder is named.", pages: [
        page("/research", "Look up a company", "lens", "company stock fundamentals analysis ai read valuation news research search ticker deep dive business model capex growth margins cash flow management report card concall presentation",
          { line: "Any Indian or US company: price, key numbers, results, news, and the full analysis.", blurb: "Price, valuation, growth, news and an AI read for any Indian or US company, and a full analysis of 10 years of its numbers and its business.", tab: "Look up", also: /^\/research\/(IN|US)\/.*$/ }),
        page("/research/compare", "Compare", "layers", "compare companies versus vs side by side two stocks", { line: "Two companies side by side, or two to four as a deck, with an AI read of the differences." }),
        // IA-1 item 4: each company's own updates and holders are on its page and in Themes; the lists across companies stay here
        page("/invest/business-updates", "Business updates", "calendar", "business updates monthly sales automakers vehicle sales lenders quarterly figures advances deposits", { flag: "biz_updates", tab: "Updates" }),
        page("/invest/groups", "Business groups", "layers", "business group groups conglomerate family promoter group group companies listed companies of a group combined market value",
          { flag: "group_figures", part: true, tab: "Groups", also: /^\/invest\/groups\/[^/]+$/, line: "India's business groups from the promoters companies name: members, combined value and moves.",
            blurb: "Each business group the companies' own shareholding filings make out: its listed companies, their combined market value, how each moved and its promoter holding." }),
        page("/invest/holders", "Named holders", "layers", "named holders shareholders promoter fund fii dii mutual fund shareholding pattern above 1% who owns", { flag: "holders" }),
        // kept short: this map is in the visitor's first download (e2e/review-r5.spec.ts's budget)
        // its card said only its name, a 90px hole in it on the Companies page (ui-lint R13)
        page("/research/search", "Search filings", "search", "transcripts concall", { blurb: "Words and phrases inside call transcripts, investor presentations, annual reports and earnings releases, each linked to the filed copy.", flag: "doc_search" }),
      ] },
      { id: "find-stocks", label: "Find stocks", icon: "search", what: "Screener, trend, red flags", blurb: "Find companies by their figures, by what their charts do, or by what they filed.", pages: [
        page("/research/screens", "Screener", "search", "figures screener screen filter companies growth debt returns roe pe fundamentals ratios",
          { was: "Figures", line: "Filter companies by plain facts: growth, debt, returns." }),
        page("/research/scan", "Trend scan", "pulse", "chart rules trend scan scanner stage 2 stage two supertrend st s2 weinstein signals nifty 50 daily alert build your own custom scanner chart rules",
          { was: "Chart rules", line: "Which stocks are in a rising trend (Stage 2) with the Supertrend line also pointing up, or your own chart rules run over a group." }),
        page("/research/filings", "Filings", "bell", "red flags filings announcements qip fund raise preferential rights issue pledge resignation auditor default sebi rating downgrade",
          { was: "Red flags", line: "Fund raises, pledges, resignations and defaults your held and watched companies filed." }),
      ] },
      { id: "market-today", label: "Market today", icon: "pulse", what: "Mood, heatmap, movers", was: ["market-view"],
        blurb: "The market as a whole today: its mood, how many stocks rise and fall, which sectors lead, where the institutions' money went, and today's brief.", pages: [
        page("/research/pulse", "Market mood", "pulse", "market pulse today news mood indices nifty sensex headlines index levels", { was: "Market pulse", tab: "Mood", line: "Index levels, headlines and today's mood." }),
        page("/invest/breadth", "Breadth", "pulse", "market breadth advance decline advances declines a/d line ad ratio mcclellan oscillator summation index new highs lows 52 week dma moving average trin arms thrust sector breadth nifty 500 midcap smallcap",
          { was: "Market breadth" }),
        page("/invest/heatmap", "Heatmap", "layers", "heatmap heat map treemap tiles sector map market cap",
          { line: "A market as tiles: each company sized by its market value and coloured by what its price did.",
            blurb: "Every company of an index as a tile, sized by market value, coloured by its change, grouped by sector. India and the US." }),
        page("/invest/movers", "Movers", "pulse", "movers top gainers losers most active traded volume spikes shockers 52 week high low",
          { line: "The day's gainers, losers, most traded, volume spikes and 52-week highs and lows." }),
        page("/research/rotation", "Sector rotation", "compass", "sector rotation relative strength momentum quadrant leading lagging improving weakening rrg sectors", { was: "Sectors", tab: "Sectors", line: "Which sectors lead, weaken, lag or improve against the market." }),
        page("/invest/flows", "Flows", "wallet", "flows fii dii fpi foreign institutional domestic institutional cash market net buying selling crore money flow",
          { line: "What foreign and domestic institutions bought and sold in India's cash market, day by day.",
            blurb: "The FIIs' and DIIs' net buying in the cash market: the latest day's bought, sold and net, and every recorded day as a table and a chart." }),
        page("/news", "Today's brief", "news", "news briefs brief newsletter digest email daily weekly market close my stocks watchlist headlines subscribe", { was: "Briefs", line: "A short brief after each market close, for India, the US and the companies you follow." }),
      ] },
      { id: "market-data", label: "Market data", icon: "wallet", what: "ETFs, funds, lending", blurb: "The exchange's own data on prices and borrowing: ETFs against their NAV, margin-funded positions and stock lending fees.", pages: [
        page("/invest/etf-gaps", "ETF vs NAV", "lens", "etf nav premium discount gap price iopv nifty bees goldbees fund unit value"),
        page("/invest/funds", "Mutual funds", "layers", "mutual funds mf scheme schemes amc fund house aum expense ratio ter returns benchmark category portfolio holdings nav",
          { also: /^\/invest\/funds\/[^/]+$/ }),
        page("/invest/margin-funding", "Margin funding", "wallet", "margin funding mtf margin trading facility borrowed money broker funding leverage loan to buy shares interest pledge exposure", { flag: "mtf" }),
        page("/invest/stock-lending", "Stock lending fees", "receipt", "stock lending fees slb securities lending borrowing borrowed shares lend my shares earn on holdings"),
      ] },
      COMPANY_DATES,
      { id: "watch", label: "Watchlist", icon: "pin", what: "Your stocks and alerts", blurb: "The companies you follow, and a message when something happens to them.", pages: [
        // "Stocks", not "Watchlist" again under Watchlist (the trail read "Watchlist › Watchlist")
        page("/research/watchlist", "Stocks", "pin", "watchlist saved favourites companies i follow at a glance investor home dashboard checklist report card track record",
          { was: "Watchlist", line: "The companies you follow, as a list or each one at a glance.", also: /^\/research\/investor$/ }),
        page("/alerts", "Alerts", "bell", "alerts stock alerts price alert notify notification telegram email push trigger", { was: "Stock alerts", line: "Messages when a stock or the market does something you asked about." }),
      ] },
    ],
  },
  money: {
    label: "Money", home: "/money", groups: [
      { id: "portfolio", label: "Portfolio", icon: "wallet", what: "What you own", was: ["what-you-own"], blurb: "Everything you own and owe, from your own files, in one place.", pages: [
        page("/money/net-worth", "Net worth", "wallet", "net worth networth assets liabilities epf ppf nps fd rd fixed deposit recurring gold sgb sovereign gold bond property cash crypto loan emi prepay prepayment home loan insurance policy premium money wealth"),
        page("/holdings", "Holdings", "book", "holdings portfolio my stocks import upload broker zerodha groww upstox angel one icici direct hdfc securities csv excel xlsx pnl p&l profit loss value sector allocation connect account demat",
          // each stock's red flags, recent filings and results date are the filings feature (Basic), said on its card (DP2-009)
          { line: "Your stocks from your broker's file: value, gain or loss, sectors, dividends and filings.",
            flag: "filings", part: true }),
        page("/money/mutual-funds", "Mutual funds", "layers", "mutual funds cas cams kfintech statement xirr sip fund returns category allocation capital gains"),
      ] },
      { id: "tax", label: "Tax", icon: "news", what: "Gains, tools, ITR", blurb: "What you owe on your gains and when, laid out for you and your CA.", pages: [
        page("/tax-report", "Tax report", "receipt", "tax report capital gains stcg ltcg tradebook fifo financial year grandfathering harvest p&l loss set off"),
        page("/money/tax-tools", "Tax tools", "receipt", "tax tools dividends tds advance tax due dates ltcg exemption 1.25 lakh section 87a"),
        page("/money/us-tax", "US stocks tax", "compass", "us stocks tax foreign tax credit schedule fa form 67 tt buying rate sbi 24 month rule indian investors us shares"),
        page("/money/itr", "ITR export", "receipt", "itr export itr-ready schedule 112a cg ca pdf pack income tax return filing f&o turnover audit", { was: "ITR-ready export" }),
      ] },
      { id: "plan", label: "Plan", icon: "pulse", what: "Test a SIP, compare rates", blurb: "Look ahead: what a SIP would have done, and what your savings earn after tax.", pages: [
        page("/money/sip-test", "Test a SIP", "pulse", "sip stock sip etf sip systematic investment plan monthly weekly daily step up dip rule lump sum xirr niftybees goldbees test", { flag: "sip_luck" }),
        page("/money/rates", "Rates", "receipt", "rates fixed income fd fixed deposit t-bill treasury bill g-sec government bond repo ppf scss ssy nsc kvp post office small savings after tax yield slab tds interest", { flag: "rates_slab" }),
      ] },
    ],
  },
};

/** The menu's second lines: the longest that fits one line at the menu's 272px, beside the icon and the arrow. */
export const WHAT_MAX = 26;
/** My space's own menu rows (Shell), each with its second line. */
export const MINE_WHAT = {
  "/news": "The day in one page", "/research/watchlist": "Your stocks and alerts", "/settings#accounts": "Brokers and statements",
  "/settings": "Alerts, family, usage", "/assistant": "Use this data in your AI",
};

export const SPACE_LIST: SpaceId[] = ["trade", "invest", "money"];

export interface Located { space: SpaceId; group: NavGroup; page: NavPage }

/** Every page with where it lives: the Calendar's first (each in the space its own address belongs to), then the menus' in order, each once. */
export const ALL_PAGES: Located[] = (() => {
  const out: Located[] = CALENDAR.pages.map((p) => ({ space: p.space ?? "invest", group: CALENDAR, page: p }));
  for (const space of SPACE_LIST) for (const group of NAV[space].groups) for (const p of group.pages) {
    if (out.some((l) => l.page.to === p.to)) continue;
    out.push({ space: p.space ?? space, group, page: p });
  }
  return out;
})();

/** Every menu entry once, with its space, and the Calendar under Invest, where its own page is. */
export const ALL_GROUPS: { space: SpaceId; group: NavGroup }[] = [...SPACE_LIST.flatMap((space) => NAV[space].groups.map((group) => ({ space, group }))),
  { space: "invest", group: CALENDAR }];

/** Where a space's menu entry opens: its first tab, or the filter that space opens the shared Calendar on. */
export const startOf = (group: NavGroup, space: SpaceId) => group.start?.[space] ?? group.pages[0].to;

/** An entry's own address: the page of cards for everything in it. */
export const groupPath = (space: SpaceId, group: NavGroup | string) => `/${space}/g/${typeof group === "string" ? group : group.id}`;

/** The page an address belongs to (a company's page belongs to "Look up a company"), or null. */
export function locate(path: string): Located | null {
  const p = path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
  return ALL_PAGES.find((l) => l.page.to === p) ?? ALL_PAGES.find((l) => l.page.also?.test(p)) ?? null;
}

/** The entry page `/trade/g/practise` names (an old group's id names the entry that took it over), or null. */
export function locateGroup(path: string): { space: SpaceId; group: NavGroup } | null {
  const m = path.split(/[?#]/)[0].match(/^\/(trade|invest|money)\/g\/([a-z-]+)\/?$/);
  if (!m) return null;
  const space = m[1] as SpaceId;
  const group = NAV[space].groups.find((g) => g.id === m[2]) ?? NAV[space].groups.find((g) => g.was?.includes(m[2]));
  if (group) return { space, group };
  // cal94: each space's old Calendar entry page opens the one Calendar, on that space's dates (GroupPage sends it on)
  if (m[2] === CALENDAR.id) return { space, group: CALENDAR };
  // R61: an entry page only Release 60's one menu had (its More tools, at /trade|invest|money/g/more) still opens: the first entry it gathered
  const moved = MOVED[m[2]];
  const there = moved && NAV[moved[0]].groups.find((g) => g.id === moved[1]);
  return there ? { space: moved[0], group: there } : null;
}

/** Entry pages that existed only in Release 60's one menu, with the entry each opens now (R61: the owner had the R59 menu restored). */
const MOVED: Record<string, [SpaceId, string]> = { more: ["invest", "market-data"] };

/** The page with this exact address, wherever it lives. */
export const pageAt = (to: string): Located | null => ALL_PAGES.find((l) => l.page.to === to) ?? null;
