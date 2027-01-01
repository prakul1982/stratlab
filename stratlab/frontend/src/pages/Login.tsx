import { lazy, Suspense, use, useEffect, useId, useLayoutEffect, useRef, useState, type JSX, type KeyboardEvent, type ReactNode, type SyntheticEvent } from "react";
import { Link } from "react-router-dom";
import { aboutUsd, usdCheckoutOn, usdNote, usePriceCur, usePricing } from "../lib/currency";
import { foundingOf, foundingPrice } from "../lib/founding";
import { cardPrice, checkoutCur, dollarText, freePrice, usdPricesNote, usdRowOf } from "../lib/priceCurrency";
import { CurrencySwitch } from "../components/CurrencySwitch";
import { finePrint, landingAction, oneTimePlans, pricingIntro, YEARLY_LABEL, YEARLY_LABEL_USD, YEARLY_SHORT, yearlySaving } from "../lib/offerCore";
import { INDIA_PRICING_LINE, KEY, LIMITS, PLAN_IDS, PLAN_NAME, PRICE, WHO, type PlanId } from "../lib/planCore";   // the cards only: the tables (plans.ts) stay off the landing download
import { early, emailSignInOn, signIn, signInUnfinished, startSignIn } from "../lib/signin";
import { rememberNext } from "../lib/returnTo";
import { useDetailsDismiss } from "../lib/useDetailsDismiss";
import { signInProblem } from "../lib/signinError";
import { FAQ } from "../content/faq";
import { HOW_MONEY, HOW_STEPS, HOW_TITLE, INTRO_SPACES } from "../content/intro";
import { Google } from "../components/IconsLite";
import { wantsTryOut } from "../lib/entry";
import { Logo } from "../components/Logo";
import { MenuLinks, SiteFoot } from "../components/PublicFrame";
import { SkipLink } from "../components/SkipLink";
import { Box, IconSquare, Tag, type IconName, type Tint } from "../components/kit/blocks";
import { PubBoxes, type PubBox } from "../components/pub/PubBoxes";
import { SignInSwitch, SignInWhy } from "../components/pub/SignInParts";
import { Seg } from "../components/kit/Seg";
import { publicGet } from "../lib/http";
import { plainTerms } from "../content/seo";
import { checksLine, LOST_CHECKS, lostMoney, underHeadline } from "../lib/checksWords";
import type { LibEntry } from "../components/LibraryBits";
import { exampleEyebrow, heroExample, matchedHold, pickExamples } from "../lib/landingExamples";
import { TRUST_LINE, DATA_LINE, CANCEL_NOTE, ONE_PAYMENT_NOTE, DECK_LINE } from "../content/trust";
import { importWithRetry } from "../lib/lazyRetry";
import { emailFormNow, emailFormSettled, loadEmailForm } from "../lib/emailForm";
import { adsLive } from "../lib/ads";
import { homeRegion } from "../lib/homeMarket";
import { CONFIG } from "../lib/adsConfig";

/** A landing card's checks line, unless its headline already gives the count (R61-007). */
const cardChecks = (e: LibEntry) => underHeadline(lostMoney(e.verdict.verdict, e.stats?.ret) ? LOST_CHECKS : checksLine(e.verdict.passed, e.verdict.total),
  e.verdict.card_headline ?? e.verdict.fact_headline ?? e.verdict.headline);
// asked for again when its download fails, like every other lazy piece (R64-005: a 502 on a chunk just after a deploy)
// ADS-1, AS1: the ad slot's code loads only when ads can draw here; with ads off (the default) the landing page asks for no extra file
const ADS_HERE = adsLive(CONFIG, "public");
const PublicAdLazy = lazy(() => import("../components/AdUnit").then((m) => ({ default: m.PublicAd })));
const PublicAd = () => (ADS_HERE ? <Suspense fallback={null}><PublicAdLazy /></Suspense> : null);
// conv101 (P1): try one idea without signing in; its code loads only when a visitor opens it (the landing's 450 KB budget, review-r5)
const GuestTry = lazy(() => importWithRetry(() => import("../components/GuestTry")).then((m) => ({ default: m.GuestTry })));
const Words = lazy(() => importWithRetry(() => import("../components/Words")).then((m) => ({ default: m.Words })));
const OneTimePrices = lazy(() => importWithRetry(() => import("../components/OneTimePrices")).then((m) => ({ default: m.OneTimePrices })));      // Release 225: on /plans only
const PlanCompare = lazy(() => importWithRetry(() => import("../components/PlanCompare")).then((m) => ({ default: m.PlanCompare })));
const MakerBlock = lazy(() => import("../components/MakerBlock"));        // LIVE20B-010: who makes StratLab, hidden until the owner names himself
/** rel105: the maker block's code and its read come only as a visitor nears the foot of the page, so the landing's first download stays under
 * its budget (the block sits below the plans; most visitors who scroll there get it before it is on screen). */
function MakerWhenNear() {
  const at = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const el = at.current;
    if (near || !el) return;
    if (!("IntersectionObserver" in window)) { setNear(true); return; }
    const io = new IntersectionObserver((seen) => { if (seen.some((e) => e.isIntersecting)) { setNear(true); io.disconnect(); } }, { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [near]);
  return <div ref={at} className="lp-wrap" data-testid="maker-slot">{near && <Suspense fallback={null}><MakerBlock className="lp-maker" /></Suspense>}</div>;
}
// sign-in by email (owner, 16 Nov): on the sign-in page only while /config.js switches it on; its code loads only then
import { EmailWay } from "../components/EmailWay";
import { SampleDeckLink, SampleDeckPageLink, useSampleDeck } from "../components/SampleDeck";
import { PayPausedButton, PaymentsPausedNotice } from "../components/PaymentsPaused";
// LIVE16B-001: on the sign-in page itself the email form's code is asked for as this file runs, and drawn straight away once here, so the form
// the start-up frame shows is never swapped for an empty slot while it downloads
// (LIVE17B-002: lib/emailForm, so a plan card's email button asks for it before it opens this page)
const EmailSignIn = lazy(() => loadEmailForm().then((m) => ({ default: m.EmailSignIn })));
if (/^\/(login|signup)\/?$/.test(location.pathname)) loadEmailForm().catch(() => undefined);

/* The public landing page: what StratLab does, in its three spaces (Trade, the strategy lab it began as, first; then
 * Invest and Money), the alerts across them, the plans, and one way in (Google sign-in). Every button that signs in
 * says so ("Continue with Google"); a button that needs an account for what it opens says that too. */

type Status = "pass" | "warn" | "fail";
const STATUS: Record<Status, string> = { pass: "Passed", warn: "Warning", fail: "Failed" };

/** Three sample ideas for the hero demo: what you write, how it's read, what the verdict says. One that held up first, then one that failed
 * and one with too few trades (NAV3, CX-1: the first screen showed only a failure). */
const DEMOS: {
  tab: string; idea: string; rule: [string, boolean][]; meta: string; verdict: string; tone: "blue" | "orange" | "ink"; why: string; checks: [string, Status][];
  /** ux128 (B-009): the library's real verdict of the same kind of rule, when it has one: [address, words] */
  real?: [string, string]; home?: "IN" | "US";
  /** the sample's own curve, as made up as its verdict: money over the years, the last three in ten the ones it was never tuned on */
  curve: number[];
}[] = [
  {
    // ux128 (C22-3): an Indian visitor's first sample is an Indian stock; a visitor in the Americas still starts with Bitcoin (see demosFor)
    tab: "RELIANCE", idea: "Buy RELIANCE when RSI(2) drops below 10, sell when it closes above its 5-day average",
    rule: [["Buy when", false], ["RSI 2", true], ["falls below", true], ["10", true], ["· sell when above", false], ["5-day average", true]],
    curve: [10, 14, 13, 19, 24, 22, 29, 33, 30, 38, 43, 41, 48, 53, 50, 57, 62, 60, 68, 74],
    meta: "Example · RELIANCE · 52 trades", verdict: "Held up on unseen years.", tone: "blue", home: "IN",
    why: "It kept working on data it had never seen, and small changes to the settings didn't break it.",
    checks: [["Unseen data", "pass"], ["Nearby settings", "pass"], ["Bad-luck drawdown", "warn"], ["Enough trades", "pass"]],
  },
  {
    tab: "Bitcoin", home: "US", idea: "Buy Bitcoin when RSI drops below 30, sell when it goes back above 55",
    rule: [["Buy when", false], ["RSI 14", true], ["falls below", true], ["30", true], ["· sell when above", false], ["55", true]],
    curve: [10, 18, 14, 25, 21, 33, 29, 38, 45, 39, 48, 55, 47, 58, 64, 56, 66, 73, 69, 78],
    meta: "Example · BTC/USD · 61 trades", verdict: "Held up on unseen years.", tone: "blue",
    why: "It kept working on data it had never seen, and small changes to the settings didn't break it.",
    checks: [["Unseen data", "pass"], ["Nearby settings", "pass"], ["Bad-luck drawdown", "warn"], ["Enough trades", "pass"]],
  },
  {
    tab: "NIFTY 50", idea: "Buy NIFTY 50 when the 20-day average crosses above the 50-day, with a 2% stop loss",
    rule: [["Buy when", false], ["SMA 20", true], ["crosses above", true], ["SMA 50", true], ["· stop loss", false], ["2%", true]],
    curve: [10, 15, 21, 19, 28, 34, 40, 37, 46, 53, 58, 55, 63, 68, 60, 54, 57, 48, 42, 37],
    meta: "Example · NIFTY 50 · 38 trades", verdict: "Failed on unseen years.", tone: "orange",
    real: ["/library/seed-ema-20-50-in", "the 20/50 average cross on the NIFTY 50 stocks"],
    why: "It made money on the years it was tuned on, then lost on years it had never seen.",
    checks: [["Unseen data", "fail"], ["Nearby settings", "fail"], ["Bad-luck drawdown", "warn"], ["Enough trades", "pass"]],
  },
  {
    tab: "NVIDIA", idea: "Short NVDA when it falls below its 20-day low, with a 5% trailing stop",
    rule: [["Sell short when", false], ["price", true], ["falls below", true], ["20-day low", true], ["· trail the stop", false], ["5%", true]],
    curve: [30, 30, 38, 38, 38, 33, 33, 44, 44, 44, 40, 40, 40, 49, 49, 46, 46, 46, 52, 52],
    meta: "Example · NVDA · 9 trades", verdict: "Too few trades to tell.", tone: "ink",
    why: "Nine trades in five years is too few to tell skill from chance. Try a longer period or a looser rule.",
    checks: [["Unseen data", "warn"], ["Nearby settings", "pass"], ["Bad-luck drawdown", "pass"], ["Enough trades", "fail"]],
  },
];

const CHECKS: { title: string; body: string; art: JSX.Element }[] = [
  { title: "Unseen data", body: "Does it still beat buying and holding on the 30% of years it was never tuned on?", art: <ArtUnseen /> },
  { title: "Nearby settings", body: "Do small changes to its settings still work, or only your exact numbers?", art: <ArtNearby /> },
  { title: "Bad-luck drawdown", body: "How deep could the losses get with worse luck, over 1,000 reshuffles?", art: <ArtDrawdown /> },
  { title: "Enough trades", body: "Under 15 trades, luck dominates; 30 or more is a fair sample.", art: <ArtTrades /> },
];

/* What StratLab does today, in the spaces the page is built around, one short line each. Facts about the product only:
 * nothing here says what to buy or sell, rates a company or names a data source. */
const RESEARCH: [string, string][] = [
  ["Companies", "Any NSE, BSE or US company: price, key numbers, results, owners and news."],
  ["Full analysis", "Ten years of numbers, then the business and its plans in its own words."],
  ["Report card and checklist", "What management promised on past calls, against what followed."],
  ["Themes", "Any theme's listed companies and their numbers, as a deck too."],
  ["Company decks", "A company's analysis as slides (Basic and Pro)."],
  ["Market mood", "The day in one page: breadth, sectors, flows."],
  ["Heatmap", "An index's companies as tiles, coloured by their move."],
  ["Flows", "FII and DII buying and selling, day by day."],
  ["Briefs", "After each close: India, the US and your stocks."],
  ["Market Watch", "Live lists of stocks, indices, coins and currencies."],
  ["Research posts", "Studies on our own data, open on the blog."],
  ["IPOs", "India and the US: dates, bands, bids, the offer document's facts."],
  ["Results calendar", "Results dates, a week back to four weeks ahead."],
  ["Corporate actions", "Dividends, bonuses, splits and buybacks by ex-date and record date."],
  ["Deals and insider trades", "Insiders' trades, pledges, bulk and block deals."],
  ["Business updates", "Monthly sales and quarterly figures, read into numbers."],
  ["Named holders", "Every holder above 1%, searchable across companies."],
  ["Surveillance lists", "ASM, GSM, ESM, trade-to-trade and the F&O ban, and what each means."],
  ["Filings and red flags", "Fund raises, pledges, resignations and defaults, linked to the filing."],
  ["Screens", "Filter by size, growth, debt, returns and more; new matches by email."],
  ["Stage 2 scan", "Stocks in Stage 2 with the Supertrend up, fresh signals first."],
  ["Sector rotation", "Every sector against the market: leading, weakening, lagging, improving."],
  ["Market breadth", "How many stocks rose, fell, or sit above their 20, 50 and 200-day averages."],
  ["Price charts", "Candles, indicators, drawings and compare."],
  ["ETF price vs NAV", "How far each ETF trades from its NAV, with 30 days of history."],
  ["Stock lending fees", "What borrowing or lending shares costs on the exchange."],
  ["Watchlist at a glance", "Trend, rotation and red flags for each company."],
  ["Compare", "Two companies side by side on the same numbers."],
];

const PORTFOLIO: [string, string, string][] = [
  ["My Holdings", "From your broker's file: Zerodha, Groww, Upstox, Angel One and more.", "Seen only by you"],
  ["Tax report", "Capital gains from your tradebooks or their ZIP, first in, first out.", "An estimate for your CA"],
  ["Mutual funds", "Your CAMS or KFintech statement as one list: value, XIRR and gains by year.", "Never fund ratings"],
  ["Fund costs", "Each fund's expense ratio in rupees a year, direct and regular side by side.", "Rupees, not just %"],
  ["Net worth", "Stocks, funds, PF, PPF, NPS, deposits, gold and property, minus loans. One tap adds each kind.", "Each value explained"],
  ["Loans and insurance", "EMIs, interest this year, what a prepayment changes, and premiums due.", "Your own figures"],
  ["Dividends, bonuses and splits", "What's ahead on what you hold; a bonus or split applied in one click.", "Nothing changes without you"],
  ["Tax tools", "Dividends with TDS, advance tax by due date, the exemption left.", "Dates and totals"],
  ["US stocks in Indian tax", "From a trade list or a realised-gains report: sales in rupees, the 24-month rule, tax credit, Schedule FA.", "For a resident individual"],
  ["ITR-ready export", "Your year laid out like the ITR schedules, as a spreadsheet or PDF.", "Not a filed return"],
  ["Test a SIP", "An amount every day, week or month into stocks or ETFs: charges, XIRR and the worst fall.", "Past prices only"],
  ["Rates after tax", "Small savings rates, T-bill cut-offs and bond yields, each after tax at your rate.", "Dated rates"],
  ["Money calendar", "Tax dates, results, dividends, maturities and EMIs in one feed.", "Dates only"],
  ["Share cards and invites", "Share a company's facts as a card; invite friends for a month of Basic.", "A month of Basic each"],
];

/** The strategy lab beyond the four steps, one line each. */
const TOOLS: [string, string][] = [
  ["Real trading costs", "STT, stamp duty, GST, exchange fees and slippage, per market."],
  ["Long, short and intraday", "Stops in %, points or ATR, trailing stops, square-off, a daily loss cap."],
  ["Walk-forward test", "Re-tune on the past, trade the stretch the tuning never saw, repeat."],
  ["Whole groups", "One set of rules on NIFTY 50, the F&O stocks, the largest US companies or your list."],
  ["Options, live", "Any structure up to eight legs at the real bid and ask, with breakevens and the most it can make or lose after every charge."],
  ["Greeks and what-if", "Delta, gamma, theta and vega, the payoff today and at expiry, and sliders."],
  ["F&O changes", "Stocks entering or leaving F&O, lot sizes and expiry days, by date."],
  ["Trades on the chart", "Each backtest trade's entry and exit on the candles, with the rules' indicators."],
  ["Paper trading", "Run it live on real prices with fake money, with a report after each close."],
  ["Positioning", "Who holds index futures and options, FII and DII flows, PCR and max pain."],
  ["Stock futures", "Open interest, buildup, rollover and basis for each F&O stock; margin-funded positions."],
  ["Closing auction", "The day-end auction's reference and indicative prices, live."],
  ["Market events", "RBI policy, data releases, the Fed, index changes, expiries and holidays in one calendar."],
  ["Chart replay", "Practise on past candles one bar at a time; each trade goes to your journal."],
  ["Forward test", "Your TradingView or Chartink alerts move a paper session, judged by the same checks."],
  ["Trade journal", "Your real trades as round trips after charges, with the same four checks."],
  ["Bring any strategy", "Pine Script, Python, MetaTrader, AmiBroker or plain words."],
  ["Strategy library", "StratLab's own strategies for every market, each with its checks. Copy and re-test."],
  ["Compare tests", "Every run saved; two side by side show what changed. Lab notes keep your thoughts."],
  ["Share the verdict", "A card or a public link with all four checks. Your rules stay private."],
];

const ALERTS: [string, string][] = [
  ["Stock alerts", "A price, a big move, a moving average, RSI, a Stage change, insider trades or a red flag."],
  ["Results and corporate actions", "Results day, and dividends, bonuses or splits on stocks you follow."],
  ["Market breadth", "When a group's share of stocks above the 50-day average crosses your level."],
  ["Advance tax", "A week and a day before each due date. The amounts stay on the page."],
  ["Money calendar", "One morning message for the dates you pick: tax, results, EMIs, your own."],
  ["Newsletters", "The Market Brief and My Stocks, daily or weekly, by email."],
  ["F&O changes", "When an exit, lot size or expiry change touches your watchlist or paper sessions."],
  ["ETF price vs NAV", "When an ETF you pick trades further above or below its NAV than your level."],
  ["IPOs", "When an issue opens, closes, is allotted or lists."],
  ["Market events", "RBI policy, data releases, the Fed, index changes and expiries, on the day or ahead of it."],
  ["Stock futures and margin funding", "When a stock's MWPL use or margin-funded level crosses your line."],
  ["Paper trades", "Each trade as it happens, and a short report after the close."],
];

/** The bitcoin sign, drawn: the page's fonts have no ₿, and the fallback font drew one that read as the baht's ฿. */
function BitcoinSign() {
  return (
    <svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true" className="lp-btc">
      <text x="10" y="15" textAnchor="middle" fontSize="15" fontWeight="600" fontFamily="var(--sans)" fill="currentColor">B</text>
      <path d="M8.3 1.5v3M11.3 1.5v3M8.3 15.5v3M11.3 15.5v3" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

const MARKETS: [ReactNode, string][] = [
  ["₹", "India"], [<BitcoinSign key="btc" />, "Crypto"], ["$", "United States"], ["£", "United Kingdom"], ["€", "Europe"], ["¥", "Japan"],
  ["€$", "Forex"], ["₹$", "Indian currency futures"], ["₹Au", "Indian commodities"], ["$Au", "Global commodities"], ["+", "Your own data (CSV)"],
];

/** Real public company pages the Invest section links to, beside its made-up sample (DK-008). */
const REAL_COMPANIES: [string, string][] = [["/stocks/in/RELIANCE", "Reliance Industries"], ["/stocks/us/AAPL", "Apple"]];

/** /help's short list: where each kind of question goes (DK-011). */
const HELP_LINKS: [string, string, IconName, Tint][] = [["/help#words", "New to shares? The words, explained", "book", "blue"], ["/contact", "Contact us", "mail", "green"], ["/plans", "Plans and prices", "coins", "gold"],
  ["/refunds", "Cancel a plan and refunds", "swap", "orange"], ["/library", "How a strategy's checks come out, in the library", "check", "purple"], ["/privacy", "What we keep, and who sees it", "lock", "teal"]];

/** The header's links: the site's public pages, the same list on the landing page as on every other public page and the pages the
 * server draws (NAV3, LIVE9A-019: the landing page had its own row of section links, "Trade Invest Money Alerts Plans FAQ…"). */
/** A section's eyebrow, heading and one line under it. */
function Head({ eyebrow, title, children, h1 }: { eyebrow?: string; title: string; children?: ReactNode; h1?: boolean }) {
  const H = h1 ? "h1" : "h2";       // /help has no hero above it, so its own heading is the page's (VR1-170)
  return (
    <div className="lp-head">
      {eyebrow && <span className="eyebrow">{eyebrow}</span>}
      <H className={h1 ? "serif lp-h2 lp-page-h1" : "serif lp-h2"}>{title}</H>
      {children && <p className="lp-p">{children}</p>}
    </div>
  );
}

/** LIVE5 partial (landing 13,297 px on an iPhone): on a phone a long block is one fold away under `label`, on a wider screen it is in
 * view. Decided once, as the page opens (no listener: the landing's JavaScript stays small). */
const phoneNow = (): boolean => typeof window !== "undefined" && !!window.matchMedia?.("(max-width: 640px)").matches;
function PhoneFold({ label, children }: { label: string; children: ReactNode }) {
  const [phone] = useState(phoneNow);
  return phone ? <details className="lp-more lp-phone-fold"><summary>{label}</summary><div className="stack g24">{children}</div></details> : <>{children}</>;
}

/** Every tool of a kind, each in its own tile, two to a row on a phone's box and three on a wide screen: nothing is one more click away inside an open box. */
const ToolTiles = ({ items }: { items: [string, string, string?][] }) => (
  <ul className="lp-tiles">{items.map(([t, b, tag]) => <li key={t}><b>{t}</b><span className="small muted">{b}</span>{tag && <Tag>{tag}</Tag>}</li>)}</ul>
);

/** The three things people come for, each a box with its own way in (30 Dec 2026, the approved picture 61). The spaces' names and lines are content/intro.ts's, as crawlers read them. */
const WAYS: Record<string, { icon: IconName; tint: Tint; title: string; to: string; label: string }> = {
  trade: { icon: "pulse", tint: "orange", title: "Test a trading idea", to: "#try", label: "Write an idea" },
  invest: { icon: "search", tint: "green", title: "Read a company", to: "/stocks", label: "Look up a company" },
  money: { icon: "wallet", tint: "gold", title: "Work out my share tax", to: "/tax/advance-tax", label: "Open the tax tool" },
};

/** What a question is about says its drawing and colour. */
const askedIcon = (q: string): [IconName, Tint] => /real trades/i.test(q) ? ["warn", "red"] : /money data|track me/i.test(q) ? ["lock", "green"] : /cost|invite/i.test(q) ? ["coins", "gold"]
  : /tax/i.test(q) ? ["receipt", "orange"] : /backtest/i.test(q) ? ["pulse", "orange"] : /code/i.test(q) ? ["list", "grey"] : ["question", "purple"];
/** The questions as boxes, two to a row; the line under a question is its answer's own first words, when they are few. */
const questionBoxes = (): PubBox[] => FAQ.map((f, i) => {
  const first = /^[^.]{2,58}\./.exec(f.a[0])?.[0], [icon, tint] = askedIcon(f.q);
  return { id: `q${i + 1}`, icon, tint, name: f.q, what: first, body: f.a.map((t) => <p key={t}>{t}</p>) };
});

/** An address of its own that draws only its part of the landing page, not the whole of it scrolled to a section (RC2B-032:
 * /help, /faq, /about, /login each were the 14,000 px page): the questions, the three spaces, or just the way in. */
const INSIDE: PubBox[] = [
  { id: "trade", icon: "pulse", tint: "orange", name: "Trade tools", count: TOOLS.length, what: "Tests, paper trading, a journal", body: <>
    <Head eyebrow="Trade · the strategy lab" title="From a sentence to a verdict.">Most backtests are tuned until the curve looks good. StratLab tests the idea on real prices after real costs, then checks whether the result holds up.</Head>
    <ToolTiles items={TOOLS} /></> },
  { id: "options", icon: "scale", tint: "purple", name: "Options", what: "Paper traded on live prices", body: <>
    <h3>Paper trade option structures on live prices, same-day only.</h3>
    <p>Straddles, strangles, condors or any structure up to eight legs, filled at the real bid and ask. See the Greeks, the payoff today beside the one at expiry, and breakevens after charges.</p></> },
  { id: "markets", icon: "compass", tint: "teal", name: "Markets", count: MARKETS.length, what: "India, the US, crypto and more", body: <>
    <h3>Test where you trade.</h3>
    <p>Each market with its own hours, currency, holidays, fees and taxes.</p>
    <div className="lp-markets">{MARKETS.map(([sym, n]) => <div key={n} className="lp-market"><span className="lp-sym" aria-hidden="true">{sym}</span><b>{n}</b></div>)}</div></> },
  { id: "invest", icon: "building", tint: "blue", name: "Company research", count: RESEARCH.length, what: "Results, filings, screens, themes", body: <>
    <div className="lp-split lp-split-top"><div className="stack g20">
      <Head eyebrow="Invest · research" title="Start with any company, Indian or US.">Reported numbers, exchange filings and the company's own documents. Plain numbers, never scores, ratings or calls on the stock.</Head>
      {/* the picture beside is made up; these are real public pages anyone can open (DK-008) */}
      <div className="stack g6" data-testid="real-companies">
        <b className="small">See real company pages</b>
        <div className="row wrap g12">{REAL_COMPANIES.map(([to, label]) => <a key={to} className="btn outline sm" href={to}>{label}</a>)}<a className="btn quiet sm" href="/stocks">All companies →</a></div>
      </div></div><ResearchMock /></div>
    <ToolTiles items={RESEARCH} /></> },
  { id: "money", icon: "wallet", tint: "gold", name: "What you own, and tax", count: PORTFOLIO.length, what: "Holdings, funds, net worth, tax", body: <>
    <Head eyebrow="Money" title="What you own, and what it means at tax time.">Bring the files you already have. StratLab keeps them private and reports facts and arithmetic about what you own.</Head>
    <ToolTiles items={PORTFOLIO} /></> },
  { id: "alerts", icon: "bell", tint: "green", name: "Alerts", count: ALERTS.length, what: "On your phone or by email", body: <>
    <Head eyebrow="Alerts" title="Hear about it when it happens.">On your phone or by email, including every paper trade. Alerts report what happened, never what to do about it.</Head>
    <ToolTiles items={ALERTS} /></> },
];

export type Slim = "faq" | "about" | "login";

/** `section`: scroll there first (the page was opened as /pricing, /faq…). `heading`: the address's own heading (content/seo.ts: "Plans and prices" at
 * /pricing), the page's one h1, with the tagline beside it as words, so the heading a crawler reads in the address's
 * own HTML is the one the page shows (R8V-008). `plansOnly`: /plans, the prices on their own page under that heading, not the
 * whole landing page scrolled down to them: a phone drew the page's top and then jumped about 8,900 px (R22-005). */
export function Login({ section: asked = null, heading, intro, plansOnly = false, slim }: { section?: string | null; heading?: string; intro?: string; plansOnly?: boolean; slim?: Slim } = {}) {
  // Google sends a refused or failed sign-in back with ?error= or #error= in the address: say so at the top, in words
  const [error, setError] = useState<string | null>(() => signInProblem(location.search, location.hash, signInUnfinished()));
  const section = plansOnly || slim ? null : asked;          // the plans page is only the prices: it starts at the top, nothing to scroll to (R22-005)
  const full = !plansOnly && !slim;                           // the whole landing page
  const helpOnly = !plansOnly && slim === "faq" && heading === "Help";       // /help: the questions, with no hero over them
  // ux128 (B-005): /faq is the same: the questions under their own one heading, no hero over them (it said "Questions", then "Good to know.", over a
  // repeat of the home page's promise and a sign-in pair, with the right half empty)
  const faqOnly = !plansOnly && slim === "faq" && !!heading && !helpOnly;
  const ownMenu = plansOnly || !!slim;                        // a page with no sections to scroll to carries the public pages' links (DK-004)
  // LIVE7B-008: /login and /signup are one sign-in panel: the heading, one line, one Google button and what signing in reads (a dialog
  // with the same heading and button over the page, and a second band with a third button, said it all three times)
  const login = slim === "login";
  // fix98: opened for its email form (#email) before the form's code is here (a cold /login#email, or a press whose wait ran out), the
  // whole page waits for it (the Suspense around the page keeps what was on screen; a failed download still draws the page), so the sign-in
  // page never draws a frame without its form
  if (login && location.hash === "#email" && !emailFormNow()) use(emailFormSettled());
  const EmailNow = emailFormNow()?.EmailSignIn;     // the email form's code, once here (LIVE17B-002: a plan card asks for it before it opens this page)
  const signup = login && location.pathname === "/signup";   // LIVE10B-003: "Sign up for StratLab" over "Sign in with…" lines
  // LIVE17B-002: the sign-in panel opened from another page (a plan card at /plans' foot) starts at its top, not at that page's scroll
  // position; with its email form here and #email asked, the form has already put itself in view (EmailSignIn, drawn before this runs)
  useLayoutEffect(() => {
    if (login && !(location.hash === "#email" && emailFormNow() && emailSignInOn()) && window.scrollY > 0) window.scrollTo(0, 0);
  }, [login]);     // the same page as /plans (VisitorApp draws one Login for both): asked again when it becomes the sign-in panel
  useLayoutEffect(() => {
    if (!section) return;
    const go = () => document.getElementById(section)?.scrollIntoView({ behavior: "instant" });
    go();                                        // before the first paint: drawn at its section, never at the top and then moved (R10V-006)
    // ...and held there while the layout above it settles (the fonts, the plans' prices arriving and changing the height
    // of what comes before): each change puts the section back under the header, its heading clear of it (the section's
    // scroll-margin-top), until the visitor scrolls, touches or presses a key, or a few seconds pass (R12-008: a cold
    // /faq on a phone landed with "Good to know." under the 71 px header)
    let moved = false, y = window.scrollY;
    const stop = () => { moved = true; };
    const opts = { passive: true, capture: true } as const;
    for (const ev of ["wheel", "touchstart", "keydown", "pointerdown"]) window.addEventListener(ev, stop, opts);
    const root = document.querySelector(".lp") ?? document.body;
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(() => { if (!moved) { go(); y = window.scrollY; } }) : null;
    ro?.observe(root);
    // once the fonts and the first images have settled the layout, unless the visitor has already scrolled
    const t = window.setTimeout(() => { if (moved) return; if (Math.abs(window.scrollY - y) < 2) go(); }, 150);
    const end = window.setTimeout(() => ro?.disconnect(), 4000);
    return () => {
      window.clearTimeout(t); window.clearTimeout(end); ro?.disconnect();
      for (const ev of ["wheel", "touchstart", "keydown", "pointerdown"]) window.removeEventListener(ev, stop, opts);
    };
  }, [section]);
  useEffect(() => {
    if (error && /[?#&]error/.test(location.search + location.hash)) history.replaceState(null, "", location.pathname);
  }, [error]);
  const menu = useRef<HTMLDetailsElement>(null);
  useDetailsDismiss(menu);

  const go = () => { void signIn().catch(() => setError("Couldn't start Google sign-in. Check your connection and try again.")); };
  useEffect(() => {
    if (!login) return;
    // a plan picked on a plan card (/login?plan=basic): its card is the one marked on /plans after sign-in, by Google or by email (LIVE16B-001)
    const plan = new URLSearchParams(location.search).get("plan");
    if (plan === "basic" || plan === "pro") rememberNext(`/plans?plan=${plan}`);
    // Continue with Google pressed in the start-up frame before this page drew: done now, once
    const e = early();
    if (e.way === "google") { e.way = undefined; go(); }
  }, [login]);     // eslint-disable-line react-hooks/exhaustive-deps
  const cta = (label = "Continue with Google", closing = false) => (
    <button type="button" className={full ? `btn outline ${closing ? "lp-cta" : "lp-cta-2"}` : "btn lp-cta"} onClick={go}><Google />{label}</button>
  );

  return (
    <div className={plansOnly || faqOnly ? "lp lp-wide" : "lp"}>
      <SkipLink />
      <header className="lp-nav">
        <a href={ownMenu ? "/" : "#top"} className="brand" aria-label="StratLab home"><Logo size={46} /></a>
        <nav aria-label="Site">
          <MenuLinks />
        </nav>
        {/* on a phone the section links fold into a small menu (the row above hides there) */}
        <details className="lp-menu" ref={menu}>
          <summary>Menu</summary>
          <nav aria-label="Site (menu)" onClick={(e) => { if ((e.target as HTMLElement).closest("a")) (e.currentTarget.parentElement as HTMLDetailsElement).open = false; }}>
            <MenuLinks />
          </nav>
        </details>
        {!login && <button type="button" className="btn outline sm" onClick={() => void startSignIn().catch(() => setError("Couldn't start sign-in. Check your connection and try again."))}>Sign in</button>}
      </header>

      <main id="main" tabIndex={-1}>
      {!plansOnly && <>
      {/* VR1-170: /help starts at the questions: no hero with a second "Help" title, the home page's tagline and a sign-in button above them */}
      {(helpOnly || faqOnly) && error && <p className="banner lp-wrap" role="alert">{error}</p>}
      {!helpOnly && !faqOnly && <section id="top" className="lp-hero ruled">
        {/* /login and /signup: one centred column the width of the sign-in on a gated page, not a block in the left 45% (LIVE9B-012) */}
        <div className={`lp-wrap lp-hero-grid${full ? "" : " lp-hero-solo"}${login ? " lp-in" : ""}`}>
          <div className={`stack g22 lp-hero-copy${login ? " lp-card lp-in-card" : ""}`}>
            {/* an address of its own (/help, /faq, /pricing, /about) leads with its own heading and line, not the home page's
                hero under a renamed eyebrow (DI-033) */}
            {/* NAV3 (CX-1: "Test it, research it, track it" named three products and nothing said why over what people use): one promise,
                who it is for, and what is different, in facts (content/seo.ts TAGLINE says the same to crawlers) */}
            {login ? <SignInSwitch signup={signup} />
              : <span className={`eyebrow${full ? " lp-eyebrow-hero" : ""}`}>{heading ? <>Is your trading idea <em>skill</em> or luck?</> : "For traders and investors in India and the US"}</span>}
            {heading
              ? <h1 className="serif lp-h1 lp-own-h1">{heading}</h1>
              : <h1 className="serif lp-h1">Is your trading idea <em>skill</em> or luck?</h1>}
            <p className="serif lp-lede">{login ? `${signup ? "Sign up" : "Sign in"} with your Google account${emailSignInOn() ? " or your email address" : ""}: no password to set up.` : heading && intro ? intro : "StratLab tests a trading idea on years of real prices after every charge, then checks whether the result was skill or luck. Company research, your holdings and your tax sit beside it."}</p>
            {/* ux128 (B-007): on a phone the first screen had only words and buttons; the sample verdict's headline is under the lede, the card itself below */}
            {full && <p className="lp-teaser small" data-testid="hero-teaser"><span className="muted">Sample result:</span> <b className="serif">{TEASER.verdict}</b></p>}
            <div className="row wrap g12">
              {/* Release 107: on the landing the main button is the no-sign-in try-out (#try, opened by GuestTrySection); Google is the second */}
              {full && <a className="btn lp-cta lp-try-main" href="#try" data-testid="hero-try">Try it free, no sign-up</a>}
              {/* NAV3: a real result anyone can open without signing in; conv101 (P4): one that held up, explained on its own page, not the list.
                  Release 236: before the sign-in pair here as on the screen, so the Tab key goes down the page */}
              {full && <HeroProof />}
              {/* ux128 (B-006): on the landing the two sign-in buttons are one quieter row after the try-out and the verdict link (order in
                  the stylesheet), so the first block has one main button and one second */}
              <div className={full ? "lp-hero-signin" : "row wrap g12 lp-signin-wrap"}>
              {full && <span className="small muted">Have an account?</span>}
              {cta()}
              {/* R61/R64: beside Continue with Google, the email way in as a button of its own, while email sign-in is on (the sign-in page has the form itself) */}
              {!login && <EmailWay className="lp-cta-2" />}
              </div>
            </div>
            {/* Release 225: a person new to shares found nothing on the first screen meant for them */}
            {full && <p className="small muted lp-new" data-testid="hero-new">New to shares? <Link className="link" to="/help#words">Learn the words</Link> or <a className="link" href="/stocks">see a company</a>.</p>}
            {/* its place held from the first frame (LIVE12B-008: the form arrived after it and pushed the small print 208 px down on a phone) */}
            {login && emailSignInOn() && (EmailNow ? <EmailNow signup={signup} /> : <Suspense fallback={<i className="email-slot" />}><EmailSignIn signup={signup} /></Suspense>)}
            {error && <p className="banner" role="alert">{error}</p>}
            {login ? <p className="small muted">Google sign-in reads only your name and email address{emailSignInOn() ? "; email sign-in reads only your email address" : ""}. By continuing you agree to the <Link className="link" to="/terms">Terms</Link> and <Link className="link" to="/privacy">Privacy policy</Link>.</p> : <p className="small muted">Free to try · No sign-up needed · No card · No coding</p>}
          </div>
          {full && <HeroDemo />}
          {login && <SignInWhy />}
        </div>
      </section>}

      {full && <GuestTrySection />}

      {/* LAND-2: in the first screens under the hero, the three spaces with three real things each, then the three steps. It replaced
          the three picture cards and Trade's own four steps, which said the same less plainly. The same words are in the page's HTML for
          crawlers (content/seo.ts). LIVE3-023 / LIVE2-011 (owner, 4 Nov): the "What StratLab is" heading and its one sentence are cut
          (they restated the hero), so the space names and "How it works" are the section's h2s, straight under the page's h1. */}
      {(full || slim === "about") && <section className="lp-sec lp-spaces-sec" aria-label="Trade, Invest and Money">
        <div id="about" className="lp-wrap lp-stack">
          <div className="lp-spaces">
            {INTRO_SPACES.map((sp) => { const w = WAYS[sp.id]; return (
              <div key={sp.id} className="lp-card lp-space" data-space={sp.id}>
                <div className="lp-space-top"><IconSquare icon={w.icon} tint={w.tint} size={44} /><div className="kb-words"><b>{w.title}</b><h2 className="lp-space-name">{sp.name}<span className="sr-only">:</span> <span>{sp.sub}</span></h2></div></div>
                <p>{sp.line}</p>
                <ul className="lp-space-list">
                  {sp.things.map(([t, b]) => <li key={t}><b>{t}</b><span className="small muted">{b}</span></li>)}
                </ul>
                <div className="lp-space-acts"><a className="btn outline" href={w.to}>{w.label}</a>{full && <a href={`#${sp.id}`} className="small lp-space-go">See {sp.name} ↓</a>}</div>
              </div>
            ); })}
          </div>
          {full && <RulesWhenNear />}
          <Box title={HOW_TITLE} testId="how-it-works">
            <ol className="lp-steps lp-steps-3">
              {HOW_STEPS.map(([t, b], k) => <li key={t}><span className="lp-num">{k + 1}</span><b>{t}</b><p className="small muted">{b}</p></li>)}
            </ol>
            <p className="kb-fine">{HOW_MONEY}</p>
          </Box>
          {full && <Box id="checks" title="Four questions every strategy has to answer.">
            <div className="lp-checks">
              {CHECKS.map((c) => (
                <div key={c.title} className="lp-check">
                  <div className="lp-art" aria-hidden="true">{c.art}</div>
                  <b>{c.title}</b>
                  <p className="small muted">{c.body}</p>
                </div>
              ))}
            </div>
          </Box>}
          {full && <Box title="Everything inside" note="press one to read it"><PubBoxes cols={3} label="Everything inside StratLab" start={section ?? undefined} boxes={INSIDE} /></Box>}
        </div>
      </section>}

      {full && <>
      {/* ADS-1: the landing page's one slot, among the lower sections (not the hero, not beside a sign-in button); nothing while ads are off */}
      <div className="lp-wrap"><PublicAd /></div>
      </>}

      </>}

      {!slim && <Pricing top={plansOnly ? { heading: heading ?? "Plans and prices", error } : undefined} />}
      {/* signed out, the plans page has the same side-by-side tables as signed in, loaded only here (R60-012) */}
      {plansOnly && <section className="lp-sec lp-compare"><div className="lp-wrap"><Suspense fallback={null}><PlanCompare /></Suspense></div></section>}

      {full && <MakerWhenNear />}
      {!plansOnly && <>
      {(full || slim === "faq") && <section id="faq" className={`lp-sec${full ? "" : " lp-sec-first"}`}>
        <div className="lp-wrap lp-stack">
          {/* /help: its own heading and the few places people ask for, above the same questions (DK-011: it was the FAQ under another name) */}
          {heading === "Help" ? (
            <>
              <Head title="Help" h1>The questions people ask first are on this page. The links below go to the rest, and the Contact page reaches a person.</Head>
              <ul className="lp-help-links" aria-label="Where to find help">
                {HELP_LINKS.map(([to, label, icon, tint]) => <li key={to}><Link to={to}><IconSquare icon={icon} tint={tint} size={36} /><b>{label}</b><span className="lp-go" aria-hidden="true">›</span></Link></li>)}
              </ul>
            </>
          ) : faqOnly && (
            <Head title={heading!} h1>
              {intro ? `${intro} ` : ""}Anything not answered here, <Link className="link" to="/contact">the Contact page</Link> reaches a person.
            </Head>
          )}
          <div className="lp-card lp-questions">
            <div className="kb-head"><h2>{full ? "Good to know." : "Questions"} <small>{FAQ.length}</small></h2></div>
            {full && <p className="muted">Anything not answered here, <Link className="link" to="/contact">the Contact page</Link> reaches a person.</p>}
            <PubBoxes cols={2} label="Questions" all="Open every one" boxes={questionBoxes()} heading="h3" />
          </div>
        </div>
      </section>}

      {heading === "Help" && <section id="words" className="lp-sec"><div className="lp-wrap lp-stack">
        <Box title="The words, explained." note="new to shares?"><p className="muted">One or two plain sentences each. Facts, not advice.</p>
        <Suspense fallback={null}><Words /></Suspense></Box></div></section>}

      {!login && <section className="lp-final ruled">
        <div className="lp-wrap stack g20 lp-center">
          <p className="serif lp-h2 lp-final-h">Is your trading idea skill or luck?</p>
          <p className="lp-p">Sign in with Google{emailSignInOn() ? " or your email" : ""}: a new account has Pro free for 7 days, no card.</p>
          <div className="row wrap g12 lp-final-ways">
            {cta("Continue with Google", true)}
            <EmailWay className="lp-cta-2" />
          </div>
        </div>
      </section>}
      </>}
      </main>

      <footer className="lp-foot">
        <div className="lp-wrap">
          <SiteFoot>Research and paper trading on simulated money. Past results don't predict future returns. StratLab gives facts, not investment advice, and is not a SEBI-registered investment adviser or research analyst. {DATA_LINE} © {new Date().getFullYear()} StratLab.</SiteFoot>
        </div>
      </footer>
    </div>
  );
}

/** The three plans, priced in rupees (the currency every card is charged in) with the dollar figure beside each price (item 34,
 * owner 29 Oct: "₹699 a month (about $8)", whatever the browser's locale; LIVE1B-078 had an en-US browser read "$8" alone), with the
 * same lines as the Plans page. One look in every case: while the prices are coming the cards are drawn with their amounts held back
 * (so nothing flashes and then changes, and nothing moves), and if they can't be read the cards show the rupee prices with a line saying so. */

function Pricing({ top }: { top?: { heading: string; error: string | null } } = {}) {
  const { pricing, status, rate } = usePricing();
  const loading = status === "loading";
  // owner, 16 Nov: rupees or US dollars on a switch in view; dollars for the US region until the visitor picks (lib/priceCurrency)
  const pc = usePriceCur();
  const usd = usdRowOf(pricing), cur = usd ? pc.cur : "INR", usdOn = usdCheckoutOn();
  // what's on sale today comes from the server (plans.offer_state), the same answer the Plans page reads
  const offer = pricing?.offer ?? null;
  const rupees = (p: PlanId, year = false) => `₹${PRICE[p][year ? 1 : 0].toLocaleString("en-IN")}`;
  const intro = pricingIntro(offer, LIMITS.pro, "landing");
  const [chosen, setPeriod] = useState<"month" | "year" | null>(null);
  // price102 (owner, 28 Nov, GTM P1): the founding-member yearly prices while the server says they run, on the yearly cards charged in rupees
  const founding = offer?.payments ? foundingOf(offer) : null;
  // LIVE20B-003 (auto105): Yearly first while the founding prices run, until the visitor picks
  const period = chosen ?? (founding && offer?.yearly ? "year" : "month");
  // the fine print's yearly prices are the ones a card shows: dollars while dollars are shown (LIVE10B-002: "Paying yearly: Basic
  // ₹6,999" in the dollar view)
  const yearly = (p: "basic" | "pro") => (cur === "USD" && usd ? dollarText(usd[`${p}_year`]) : rupees(p, true));
  // "incl. GST" only while the invoices carry GST (the seller's GSTIN is set); nothing speaks of it before (R7M-001)
  const gst = pricing?.invoice?.gst === true;
  const small = finePrint(offer, { currency: "INR", inRupees: false, inRupeesYear: false,
    year: { basic: yearly("basic"), pro: yearly("pro") }, charged: { basic: rupees("basic"), pro: rupees("pro") },
    gst });
  const showYear = !!(offer?.yearly && offer.payments);
  // the sample deck's line, drawn once: under the cards, or on a phone on the landing page in the prices' fold (live5)
  const deckLine = <p className="small muted" data-testid="sample-deck-line">{DECK_LINE} <SampleDeckLink label="Download a sample deck" /><SampleDeckPageLink /></p>;
  const foundingOn = !!founding && period === "year" && checkoutCur(cur, usd, "year", usdOn) === "INR";
  // /plans on its own (`top`): the page's one heading and one short line, so the cards are in view on a desktop screen (DK-004: an h1,
  // an eyebrow and a second heading put them 620 px down). The launch offer's longer lede moves under the cards.
  const line = intro.title === "Plans" ? intro.lede : intro.title;
  // a plan's name is one level under the heading above the cards: the landing page's section title (h2) makes it an h3; on /plans the page's h1 is
  // the heading above, and an h3 there skipped a level (A11Y-012)
  const PlanHeading = top ? "h2" : "h3";
  const [phone] = useState(phoneNow);
  return (
    <section id="pricing" className={`lp-sec${top ? " lp-sec-first" : ""}`} aria-busy={loading}>
      <div className="lp-wrap stack g32">
        {top ? (
          <div className="lp-head">
            <h1 className="serif lp-h2 lp-page-h1">{top.heading}</h1>
            {top.error && <p className="banner" role="alert">{top.error}</p>}
            {loading ? <span className="lp-skel lp-skel-p lp-skel-p-one" /> : <p className="lp-p">{line}</p>}
          </div>
        ) : loading ? (
          <div className="lp-head lp-head-skel"><span className="eyebrow">Plans</span><span className="lp-skel lp-skel-h" /><span className="lp-skel lp-skel-p" /></div>
        ) : <Head eyebrow="Plans" title={intro.title}>{intro.lede}</Head>}
        <PaymentsPausedNotice />
        {/* yearly only where it can be bought: a yearly price nobody can pay would be one more contradiction. The row keeps its height either way. */}
        <div className="lp-period">
          {showYear && !loading ? (
            <Seg label="Billing period" value={period} onChange={(v) => setPeriod(v as "month" | "year")}
              options={[{ value: "month", label: "Monthly" }, { value: "year", label: cur === "USD" ? YEARLY_LABEL_USD : YEARLY_LABEL, short: YEARLY_SHORT }]} />
          ) : loading ? <span className="lp-skel lp-skel-seg" /> : <span className="small muted">Prices are per month</span>}
          {/* LIVE18B-003: the currency switch's place is held while the prices come (on a phone it is a second row: the cards moved 62px) */}
          {loading && <span className="lp-skel lp-skel-cur" />}
          {!loading && usd && <CurrencySwitch cur={cur} auto={pc.auto} onChange={pc.choose} />}
        </div>
        {/* LIVE20B-003/004 (auto105): the saving, the deadline and the places left in one line (the cards say the renewal); rupees only, said */}
        {founding && !loading && <p className="small lp-center lp-founding" data-testid="founding-banner">{founding.badge && !offer?.paused ? [founding.badge, founding.places].filter(Boolean).join(" · ") + "." : founding.line}{cur === "USD" && founding.inr_only ? ` ${founding.inr_only}` : ""}</p>}
        {/* ux128 (C22-4): the rupee and the dollar prices are two price lists on purpose: said once, so a different figure reads as intent */}
        {/* its place is held from the start-up frame, whichever currency shows (and while the prices come): the line arriving 94 px tall moved the cards on a phone */}
        {/* plans149: the rupee line is the start-up frame's own words, from the first draw (the LCP on a phone: a longer line drawn later was a larger paint) */}
        {top && <p className="small muted lp-center lp-india" data-testid="india-pricing">{cur === "USD"
          ? (!loading && usd ? `US dollar prices. In India StratLab is billed in rupees: Basic ${rupees("basic")} and Pro ${rupees("pro")} a month.` : "")
          : loading || usd ? INDIA_PRICING_LINE : ""}</p>}
        <div className="lp-prices">
          {PLAN_IDS.map((p) => {
            const year = showYear && period === "year" && p !== "free";
            const act = landingAction(offer, p);
            const per = showYear && period === "year" ? "year" : "month";     // Free's $0 follows the switch too (R17-001)
            // the card's price in the currency shown, and beside it the dollar figure of a rupee price or the rupee charge of a dollar one
            const offerPrice = foundingOn && year ? foundingPrice(founding, p) : null;
            const inr = offerPrice ?? PRICE[p][year ? 1 : 0];
            const price = p === "free" ? null : cardPrice({ plan: p, period: year ? "year" : "month", cur, inr, usd, checkoutOn: usdOn, aboutUsd: (v) => aboutUsd(v, rate) });
            // price102: beside an offer's rupee price, its own dollar figure, not the standard plan's US price
            const about = offerPrice != null && !price?.usdShown ? aboutUsd(offerPrice, rate) : price?.about ?? null;
            // a year's saving in the currency shown (in rupees with its dollar figure)
            const save = p !== "free" && year ? (price?.usdShown && usd ? yearlySaving(usd[p], usd[`${p}_year`]) : yearlySaving(PRICE[p][0], inr)) : null;
            const saveText = save == null ? "" : price?.usdShown ? dollarText(save) : `₹${save.toLocaleString("en-IN")} (${aboutUsd(save, rate)})`;
            return (
              <div key={p} className={`lp-card lp-price${p === "pro" ? " lp-price-top" : ""}`} data-plan={p}>
                <div className="stack g2">
                  <PlanHeading className="h2">{PLAN_NAME[p]}</PlanHeading>
                  <span className="small muted">{WHO[p]}</span>
                </div>
                <div className="stack g2">
                  {loading ? <span className={`lp-skel lp-skel-amount${p === "free" ? " lp-skel-amount-one" : ""}`} role="img" aria-label="Loading the price" /> : (
                    <div className="lp-amount-row">
                      <div className="serif lp-amount">{price ? price.shown : freePrice(cur, usd)}<span className="small muted">{p === "free" ? " always" : ` / ${per}`}</span>
                        {offerPrice != null && !price?.usdShown && <s className="small muted lp-was" data-testid={`was-${p}`}>{rupees(p, true)}</s>}</div>
                      {about && <span className="small muted" data-testid={`about-${p}`}>{about}</span>}
                    </div>
                  )}
                  {/* only when it has something to say: an empty note kept a two-line gap under Basic's and Pro's prices (item 44) */}
                  {/* LIVE18B-003: no placeholder for it while the prices come: on a monthly price with no GST it has nothing to say, and its
                      placeholder took 21px away from every card when the prices came */}
                  {p !== "free" && !loading && (gst || save != null) && (
                    <span className="small lp-price-note">
                      {gst && price?.chargedCur !== "USD" ? "incl. GST" : ""}
                      {save != null && <span className="lp-save">{`Saves ${saveText} a year against paying monthly`}</span>}
                      {offerPrice != null && <span className="lp-offer-note" data-testid={`founding-${p}`}>{founding!.card?.[p] ?? founding!.note[p]}</span>}
                    </span>
                  )}
                </div>
                {"note" in act ? <span className="lp-plan-note small muted">{act.note}</span>
                  : "paused" in act ? <div className="lp-plan-ways"><PayPausedButton /></div>
                  // LIVE11B-001: the Google and email buttons are ONE row of the card's four-row subgrid (name, price, ways in, list): as two
                  // children the email button took the list's row and the list ran under it, its ticks boxed under "Sign in with email"
                  : <div className="lp-plan-ways"><button type="button" className={`btn ${p === "pro" ? "" : "outline"}`} disabled={loading} onClick={() => void signIn(act.buy ? `/plans?plan=${p}` : null)}>{act.label}</button>
                    <EmailWay next={act.buy ? `/plans?plan=${p}` : null} className="lp-plan-email" label={act.label.replace("Continue with Google", "Sign in with email")} />
                    {/* conv101 (P7): what lowers the risk of paying, beside the button, not only in the fine print */}
                    <span className="small muted lp-plan-cancel" data-testid={`cancel-note-${p}`}>{p === "free" ? "7 days of Pro free · No card" : oneTimePlans(offer) ? ONE_PAYMENT_NOTE : CANCEL_NOTE}</span></div>}
                {/* on a phone the five lines are one fold under the button (LIVE5 partial: three cards of five lines were 2,100 px) */}
                <PhoneFold label={`What ${PLAN_NAME[p]} includes`}>
                <ul className="lp-plan-list">
                  {/* LIVE4-020: the same five lines as the Plans page's cards (one source, lib/plans KEY); every feature is in its table */}
                  {KEY[p].map((f) => <li key={f}><span aria-hidden="true">✓</span>{f}</li>)}
                </ul>
                </PhoneFold>
              </div>
            );
          })}
        </div>
        <AllFeatures />
        {/* 30 Dec 2026: these lines stood loose under the cards; one outlined box holds them all, in the start-up frame too (scripts/seoPages.mjs) */}
        <Box title={top ? "Good to know" : "About the plans" /* the landing page's questions, just under it, are "Good to know." */} testId="plans-know"><div className="lp-know">
        {/* on the landing page the line is under the hero (or, on a phone, in the footer) */}
        {top && <p className="small muted" data-testid="plans-trust">{TRUST_LINE} {DATA_LINE}</p>}
        {/* LIVE14B-007 / LIVE14A-012: the table promises Free "a sample deck to download": the signed-out /plans gives the link too */}
        {/* conv101: on the landing page too, with the sample deck's own page (its link previews when shared) */}
        {/* price102 (GTM P2): Free makes one theme deck a month, a PDF marked "Made with StratLab"; on a phone on the landing page it sits in the prices' fold (live5) */}
        {(top || !phone) && deckLine}
        {!loading && top && intro.title !== "Plans" && <p className="small muted">{intro.lede}</p>}
        {top && !loading && (pricing?.tax_pass || pricing?.deck_pass) && <Suspense fallback={null}><OneTimePrices pricing={pricing} /></Suspense>}
        {loading ? <span className="lp-skel lp-skel-fine" /> : <PhoneFold label="Prices, invoices and renewals"><p className="small muted" data-testid="usd-note">{[...small, cur === "USD" && usd ? usdPricesNote(usd, period, usdOn) : usdNote(rate, pricing?.usd_inr?.fallback, usd)].join(" ")}</p>
          {/* on the landing page on a phone the sample deck goes with the prices' small print, one fold away (live5) */}
          {!top && phone && deckLine}
          {/* LIVE20B-005 (auto105): the student price, signed out too; Apply signs in, then opens the form on Plans */}
          {offer?.student && <p className="small muted" data-testid="student-line">{offer.student.line} <button type="button" className="link" onClick={() => void startSignIn("/plans?student=1")}>Apply</button></p>}</PhoneFold>}
        </div></Box>
      </div>
    </section>
  );
}

/** Every feature of each plan, one fold under the even cards (the cards say the five main points: LIVE4-020). The lists load when the
 * fold is first opened, so the landing page's JavaScript stays under its 450 KB (R5V-020). */
function AllFeatures() {
  const [lists, setAll] = useState<typeof import("../lib/planFeatures") | null>(null);
  const sample = useSampleDeck();
  const all = lists?.featuresNow(sample !== null);
  const load = (e: SyntheticEvent<HTMLDetailsElement>) => {
    if (all || !e.currentTarget.open) return;
    void import("../lib/planFeatures").then(setAll).catch(() => undefined);
  };
  return (
    <div className="lp-faq lp-all-features"><details onToggle={load} data-testid="all-features">
      <summary>Every feature, plan by plan</summary>
      {all ? <div className="lp-all-grid">{PLAN_IDS.map((p) => (
        <div key={p} data-plan={p}><h3>{PLAN_NAME[p]}</h3><ul className="lp-plan-list">{all[p].map((f) => f.endsWith(":") ? <li key={f} className="small muted lp-plan-sub">{f}</li> : <li key={f}><span aria-hidden="true">✓</span>{f}</li>)}</ul></div>
      ))}</div> : <p className="small muted">Opening the lists…</p>}
    </details></div>
  );
}

/** Idea → rules → verdict, cycling through three examples until someone picks one. All three are laid on top of one
 * another, so the card is always as tall as the tallest and nothing around it moves when the example changes. The tabs
 * follow the usual keyboard pattern: one tab stop, the arrow keys move between them. */
const TEASER = { verdict: "Held up on unseen years." };
/** The three samples a visitor sees: the first one held up, and it is of the visitor's own market (an Indian stock for India, Bitcoin for the Americas). */
const demosFor = (region: "IN" | "US") => DEMOS.filter((d) => !d.home || d.home === region);
function HeroDemo() {
  const [demos] = useState(() => demosFor(homeRegion()));
  const [i, setI] = useState(0);
  const [auto, setAuto] = useState(true);
  const [paused, setPaused] = useState(false);
  const base = useId();
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    if (!auto || paused || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = setInterval(() => setI((x) => (x + 1) % demos.length), 6000);
    return () => clearInterval(t);
  }, [auto, paused]);
  const pick = (k: number, focus = false) => { setI(k); setAuto(false); if (focus) tabs.current[k]?.focus(); };
  const onKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const to = e.key === "ArrowRight" || e.key === "ArrowDown" ? (i + 1) % demos.length
      : e.key === "ArrowLeft" || e.key === "ArrowUp" ? (i + demos.length - 1) % demos.length
      : e.key === "Home" ? 0 : e.key === "End" ? demos.length - 1 : -1;
    if (to < 0) return;
    e.preventDefault();
    pick(to, true);
  };
  return (
    <div className="lp-card lp-demo" role="group" aria-label="Example: an idea, its rules and its result"
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      {/* the tabs and the way to stop them changing, in one row above the card: below it, the button floated alone under the
          tallest of the three examples (DK-009) */}
      <div className="lp-demo-bar">
        <div className="lp-demo-tabs" role="tablist" aria-label="Example ideas">
          {demos.map((x, k) => (
            <button key={x.tab} ref={(el) => { tabs.current[k] = el; }} type="button" role="tab" id={`${base}-t${k}`} aria-controls={`${base}-p${k}`}
              aria-selected={k === i} tabIndex={k === i ? 0 : -1} onKeyDown={onKey} onClick={() => pick(k)}>{x.tab}</button>
          ))}
        </div>
        <span className="lp-sample">Sample result</span>
        {/* the examples change on their own every 6 s: a plain way to stop that, not only hovering or picking one (R68-007, WCAG 2.2.2) */}
        <button type="button" className="lp-demo-pause" onClick={() => setAuto((a) => !a)}>
          {auto ? "Pause the examples" : "Play the examples"}
        </button>
      </div>
      <div className="lp-demo-stack">
        {demos.map((d, k) => (
          <div key={d.tab} role="tabpanel" id={`${base}-p${k}`} aria-labelledby={`${base}-t${k}`} className={`lp-demo-body${k === i ? " on" : " off"}`}>
            <p className="lp-demo-idea"><span className="sr-only">You write: </span>"{d.idea}"</p>
            <p className="lp-demo-rule"><span className="small muted">StratLab reads</span> {d.rule.map(([w, tok], n) => tok ? <span key={n} className="lp-tok">{w}</span> : <span key={n}> {w} </span>)}</p>
            <Curve points={d.curve} tone={d.tone} />
            <div className="lp-demo-verdict">
              <div className="spread g8"><span className={`serif lp-verdict tone-${d.tone}`}>{d.verdict}</span></div>
              <p className="lp-why">{d.why}</p>
              <div className="small lp-checklist">
                {d.checks.map(([t, s]) => <div key={t} className="spread"><span>{t}</span><b data-status={s}>{STATUS[s]}</b></div>)}
              </div>
              {/* ux124 (R-012): the card is an illustration; the real ones, by strategy and date, are one link away */}
              <p className="small muted lp-sample-note">{d.meta}. An example of how a verdict reads. {d.real ? <>The real one for <Link to={d.real[0]}>{d.real[1]}</Link>, no sign-in</> : <Link to="/library">Open a real one from the library, no sign-in</Link>}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** A sample's curve, as made up as the sample itself: the years the rule was tuned on, then the ones it had not seen, on their own ground. */
function Curve({ points, tone }: { points: number[]; tone: "blue" | "orange" | "ink" }) {
  const n = points.length - 1, lo = Math.min(...points), hi = Math.max(...points), y = (v: number) => 74 - ((v - lo) / (hi - lo || 1)) * 66;
  const d = "M" + points.map((v, i) => `${((i / n) * 300).toFixed(1)} ${y(v).toFixed(1)}`).join(" L");
  return (
    <figure className={`lp-curve tone-${tone}`} aria-hidden="true">
      <svg viewBox="0 0 300 80" preserveAspectRatio="none"><rect x="210" y="0" width="90" height="80" /><path className="fill" d={`${d} L300 80 L0 80 Z`} /><path d={d} /></svg>
      <figcaption><span>Years it was tuned on</span><span>Unseen years</span></figcaption>
    </figure>);
}

function ResearchMock() {
  // what a company page's AI read looks like: plain numbers from reported results and prices, never scores. The company,
  // its ticker and every figure are made up, and the card says so where it can't be missed (no live quote, no day's change)
  const facts: [string, string][] = [["Growth", "Sales, 3 years 68.2% a year · Net profit, 3 years 91.4% a year"],
    ["Price trend", "6.1% above the 200-day average · 1-year change +32.5% · Stage 2 (advancing)"],
    ["Debt and cash", "Debt to equity 0.11 · Cash from operations 94% of net profit"],
    ["Margins and returns", "EBITDA margin 33% → 62% over 5 years · ROE 41.9%"]];
  return (
    <div className="lp-card lp-rmock" aria-label="Illustration of a company research page: a made-up company with made-up figures">
      <span className="lp-illus">Illustration: a made-up company and made-up figures</span>
      <div className="spread lp-top">
        <div className="stack g2"><span className="eyebrow">SAMPLE · made-up ticker</span><b className="serif lp-rm-title">Sample Motors Inc.</b></div>
        <div className="stack g4 lp-end"><b className="serif lp-rm-title">$183.20</b><span className="k-delta up">Last close ▲ 1.33%</span></div>
      </div>
      <div className="lp-rfacts">
        {facts.map(([l, t]) => <div key={l} className="stack g1"><b className="small">{l}</b><span className="small muted">{t}</span></div>)}
        <span className="small lp-illus-note">Facts from reported results and prices, never advice. A real company's page shows its own numbers.</span>
      </div>
      <div className="lp-ridea">
        <b className="small">A rule template to test</b>
        <p className="small">"Enter when the 20-day EMA crosses above the 50-day EMA; exit when it crosses back below; 7% stop loss."</p>
        <span className="small muted">A template for a test, not a suggestion. The test shows how it would have done on past prices.</span>
        <button type="button" className="btn sm lp-idea-btn" onClick={() => void signIn("/new")}>Continue with Google to test it →</button>
        <EmailWay next="/new" small />
      </div>
    </div>
  );
}

/** conv101 (P1): "Try one idea now, no sign-in", straight under the hero: a real backtest of one of the library's rule sets on a well-known stock,
 * opened with one press (its code and its list load then). */
function GuestTrySection() {
  const [open, setOpen] = useState(false);
  // Release 102 (live5: the landing page on a phone stays under 9,000 px): on a phone the section is its heading and its button; the tool says
  // what it does once opened, and the facts-not-advice line is in the page's footer there
  const [phone] = useState(phoneNow);
  // Release 107: the hero's main button (#try) and an ad's address (utm_source, fbclid, ?from=ad) open the try-out and bring it into view
  useEffect(() => {
    const ask = (scroll: boolean) => {
      setOpen(true);
      if (scroll) window.setTimeout(() => document.getElementById("try")?.scrollIntoView({ behavior: "instant" }), 60);
    };
    if (wantsTryOut(location.search) || location.hash === "#try") ask(true);
    const onHash = () => { if (location.hash === "#try") ask(false); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  return (
    <section id="try" className={`lp-sec lp-try${phone ? " lp-try-phone" : ""}`} aria-labelledby="try-h">
      <div className="lp-wrap"><div className="lp-card lp-try-card">
        {/* ux124 (R-015): one heading on every screen; the desktop's eyebrow no longer repeats "no sign-in" */}
        <div className="lp-try-head">
          <div className="stack g6">
            {!phone && <span className="eyebrow">Free to try</span>}
            <h2 id="try-h" className="serif lp-h3">Try one idea now, no sign-in</h2>
            {!phone && <p className="lp-p">Pick a well-known rule set and a stock. StratLab runs its real test on five years of prices after every charge and shows the verdict, good or bad.</p>}
          </div>
          {!open && <button type="button" className="btn outline" data-testid="guest-open" onClick={() => setOpen(true)}>Try an idea, free</button>}
        </div>
        {open && <Suspense fallback={<div className="lp-card gt-card" aria-busy="true"><span className="lp-skel lp-skel-p" /><span className="lp-skel lp-skel-p" /></div>}><GuestTry /></Suspense>}
        {/* conv101 (P6): what StratLab is and isn't, in the Terms' own words, and where its figures come from, straight under the hero (the hero
            itself names no "facts": VR5-owner-2) */}
        {!phone && <p className="small muted lp-trust" data-testid="trust-line">{TRUST_LINE} {DATA_LINE}</p>}
      </div></div>
    </section>
  );
}

/** The public library's newest strategies, asked for once per page load and shared by the hero's proof button and the examples below
 * (the start-up asked for the same address early: lib/entry publicReads). */
let libList: Promise<{ entries: LibEntry[]; total: number }> | null = null;
const libraryList = () => (libList ??= publicGet<{ entries: LibEntry[]; total: number }>("/public/library?sort=new&limit=60").catch((e) => { libList = null; throw e; }));

/** fix125 (live21 B R-001): the button's words say where it goes. A verdict that held up and kept pace with buy and hold: "held up". One that
 * passed its checks but trailed buy and hold: "a verdict beside buy and hold" (its own page leads with the gap). The library list (before the list is here, or when
 * none qualifies): "real verdicts". The start-up frame (scripts/seoPages.mjs) says the list words, as it links to the library. */
const HERO_PROOF_HELD = "See a verdict that held up, no sign-in", HERO_PROOF_BEHIND = "See a verdict beside buy and hold, no sign-in", HERO_PROOF_LIST = "See real verdicts, no sign-in";

/** conv101 (P4): "See a verdict that held up, no sign-in": one real strategy whose checks all passed and that made money after costs, also on the
 * years it was never tuned on (lib/landingExamples heroExample, by rule), whose own page explains the checks and says how it did against buy
 * and hold. Until the list is here, or when none qualifies, the library itself. */
function HeroProof() {
  const [to, setTo] = useState("/library");
  const [words, setWords] = useState(HERO_PROOF_LIST);
  useEffect(() => {
    let live = true;
    libraryList().then((r) => {
      const best = heroExample(r.entries);
      if (live && best) { setTo(`/library/${encodeURIComponent(best.id)}`); setWords(matchedHold(best) ? HERO_PROOF_HELD : HERO_PROOF_BEHIND); }
    }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  return <span className="lp-or"><span className="muted">or</span> <Link className="link" to={to} data-testid="hero-proof">{words}</Link></span>;
}

/** The rules' picture and three of the rules themselves: real output anyone can open without signing in (one whose checks all passed and one that failed, from different
 * markets, lib/landingExamples.ts). Its code and its drawing come as a visitor nears it; its place is held, so nothing under it moves. Nothing published, or the
 * list couldn't be read: no card. */
const RulesCard = lazy(() => importWithRetry(() => import("../components/pub/RulesCard")).then((m) => ({ default: m.RulesCard })));
function RulesWhenNear() {
  const at = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);
  const [got, setGot] = useState<{ entries: LibEntry[]; total: number } | null>(null);
  useEffect(() => {
    const el = at.current;
    if (near || !el) return;
    if (!("IntersectionObserver" in window)) { setNear(true); return; }
    const io = new IntersectionObserver((seen) => { if (seen.some((e) => e.isIntersecting)) { setNear(true); io.disconnect(); } }, { rootMargin: "500px" });
    io.observe(el);
    return () => io.disconnect();
  }, [near]);
  useEffect(() => {
    if (!near) return;
    let live = true;
    libraryList().then((r) => { if (live) setGot(r); }).catch(() => { if (live) setGot({ entries: [], total: 0 }); });
    return () => { live = false; };
  }, [near]);
  if (got && !got.entries.length) return null;
  const hold = <div className="lp-card lp-rules-wait" aria-busy="true"><span className="lp-skel lp-skel-p" /><span className="lp-skel lp-skel-card" /></div>;
  const examples = got && pickExamples(got.entries);
  return (
    <div ref={at} id="examples" className="lp-anchor">
      {!got ? hold : <Suspense fallback={hold}><RulesCard rows={got.entries}>
        <div className="lp-real">
          <h3>Real verdicts, open to read.</h3>
          <p className="muted">StratLab's own strategies for every market it tests, run through the same test and up to four checks. Each shows its rules and the verdict it earned, the failures as plainly as the rest.</p>
          <div className="lp-examples">
            {examples!.map((e) => {
              const title = plainTerms(e.name), eyebrow = exampleEyebrow(e, title);
              return (
              <Link key={e.id} to={`/library/${encodeURIComponent(e.id)}`} className="lp-example">
                {eyebrow && <span className="small muted">{eyebrow}</span>}
                <b>{title}</b>
                <span className="small">{e.verdict.card_headline ?? e.verdict.fact_headline ?? e.verdict.headline}</span>
                {/* the count once: most headlines already end with it */}
                {cardChecks(e) && <span className="small muted">{cardChecks(e)}</span>}
                <span className="small lp-space-go">Open the verdict and rules →</span>
              </Link>
              );
            })}
          </div>
          <p><Link className="link" to="/library">{got.total > 1 ? `See all ${got.total} StratLab strategies` : "See StratLab's strategy"} and the verdict each earned</Link></p>
        </div>
      </RulesCard></Suspense>}
    </div>
  );
}

function ArtUnseen() {
  // the label is page text (readable at any size), not a drawn 8px one
  return (
    <>
      <svg viewBox="0 0 200 80">
        <rect x="140" y="4" width="56" height="72" rx="6" fill="var(--orange-soft)" />
        <polyline points="6,66 26,58 46,60 66,46 86,44 106,32 126,26 140,24" fill="none" stroke="var(--blue)" strokeWidth="2.5" strokeLinejoin="round" />
        <polyline points="140,24 156,34 170,30 184,48 196,56" fill="none" stroke="var(--orange)" strokeWidth="2.5" strokeLinejoin="round" />
      </svg>
      <span className="lp-art-tag">Unseen</span>
    </>
  );
}
function ArtNearby() {
  const cells = [0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 2, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0];
  return (
    <svg viewBox="0 0 200 80">
      {cells.map((c, k) => (
        <rect key={k} x={52 + (k % 5) * 20} y={2 + Math.floor(k / 5) * 15.5} width="17" height="13" rx="3"
          fill={c === 2 ? "var(--blue)" : c === 1 ? "var(--chip)" : "var(--orange-soft)"} stroke={c === 2 ? "var(--ink)" : "none"} />
      ))}
    </svg>
  );
}
function ArtDrawdown() {
  const paths = ["6,20 40,28 80,24 120,40 160,34 196,44", "6,20 40,34 80,40 120,36 160,52 196,48", "6,20 40,30 80,46 120,58 160,54 196,62", "6,20 40,26 80,30 120,28 160,40 196,36"];
  return (
    <svg viewBox="0 0 200 80">
      {paths.map((p, k) => <polyline key={k} points={p} fill="none" stroke={k === 2 ? "var(--orange)" : "var(--dash)"} strokeWidth={k === 2 ? 2.5 : 1.5} />)}
      <line x1="6" y1="72" x2="196" y2="72" stroke="var(--line-2)" strokeDasharray="3 3" />
    </svg>
  );
}
function ArtTrades() {
  return (
    <svg viewBox="0 0 200 80">
      {Array.from({ length: 30 }, (_, k) => (
        <circle key={k} cx={14 + (k % 10) * 19} cy={16 + Math.floor(k / 10) * 22} r="6.5" fill={k < 5 ? "var(--blue)" : "var(--chip)"} />
      ))}
    </svg>
  );
}
