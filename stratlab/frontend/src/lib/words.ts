/* The short names a page prints, in plain words, for a reader who never invested (whole-site review, 31 Dec 2026). The (i) beside a page's title
 * ends with the ones that page shows, so a new page or a new figure needs nothing of its own. Facts about how each is worked out, never a call.
 * Loaded only with the (i)'s box. No imports, so the unit tests load it alone. */

/** which box of Help each stands in */
export type ShortGroup = "company" | "prices" | "chart" | "test" | "options" | "tax";
const BY_GROUP: Record<ShortGroup, [name: string, seen: RegExp, means: string][]> = {
  company: [
    ["P/E", /\bP\/E\b/, "the share price divided by a year's profit per share."],
    ["Price to book", /\bP\/B\b|\bPrice to book\b/i, "the share price divided by what the company owns less what it owes, per share."],
    ["EV/EBITDA", /\bEV\/EBITDA\b/, "the price of the whole company, its debt included, divided by a year's EBITDA."],
    ["EBITDA", /(?:^|[^/])\bEBITDA\b/, "profit before interest, tax and the yearly wear of its assets. The margin is its share of sales."],
    ["OPM", /\bOPM\b/, "operating profit margin: what is left of each ₹100 of sales after running costs."],
    ["Net margin", /\bnet margin\b/i, "what is left of each 100 of sales after every cost, interest and tax."],
    ["Sales growth", /\b(?:sales|revenue) growth\b/i, "how much more was sold than in the same months a year before, in percent."],
    ["Bad loans (NPA)", /\bbad loans\b|\bNPAs?\b/i, "loans whose borrowers have stopped paying. Gross is all of them; net leaves out what the bank has already set aside for them."],
    ["Core capital (CET1)", /\bCET1\b/, "a bank's own money as a share of the risks it has taken. It takes the losses first."],
    ["Forward P/E", /\b(?:forward|fwd) P\/E\b/i, "the share price divided by the profit per share analysts expect for the next year."],
    ["ROCE", /\bROCE\b/, "a year's operating profit as a share of all the money in the business, borrowed or not."],
    ["ROE", /\bROE\b/, "a year's profit as a share of the shareholders' own money in the business."],
    ["ROA", /\bROA\b/, "a year's profit as a share of everything the company owns."],
    ["EPS", /\bEPS\b/, "a year's or a quarter's profit divided by the number of shares."],
    ["Debt to equity", /\bdebt to equity\b|\bD\/E\b/i, "what the company has borrowed for each 1 of its shareholders' own money."],
    ["Free cash flow", /\bfree cash flow\b/i, "the cash left after running the business and paying for its new assets."],
    ["DCF", /\bDCF\b/, "discounted cash flow: the cash a company may make in later years, each year's cut down to what it is worth today."],
    ["Beta", /\bBeta\b/, "how much the share tends to move when the market moves 1%. At 1.2, about 1.2%."],
    ["CAGR", /\bCAGR\b/, "the steady growth a year that takes a figure from its start to its end."],
    ["Dividend yield", /\bdividend yield\b/i, "a year's dividends as a share of the price."],
    ["Promoters", /\bpromoters?\b/i, "the founders or the group in control of an Indian company."],
    ["Pledged shares", /\bpledged?\b/i, "shares an owner has put up as security for a loan."],
    ["ASM", /\bASM\b/, "a list of shares the exchange watches more closely, with higher margins."],
    // dates and share issues
    ["Ex-date", /\bex-dates?\b/i, "own the share before this day to get the dividend or the new shares."],
    ["Record date", /\brecord dates?\b/i, "the day the company reads who owns its shares."],
    ["Bonus issue", /\bbonus issues?\b/i, "new shares given free to each owner; the price falls to match."],
    ["Rights issue", /\brights issues?\b/i, "new shares offered to the owners first, at a set price."],
    ["Buyback", /\bbuybacks?\b/i, "the company buys back its own shares."],
    ["QIP", /\bQIP\b/, "new shares sold to large investors such as funds, not to the public."],
    ["Offer for sale", /\boffer for sale\b|\bOFS\b/i, "shares today's owners sell in the issue. That money goes to them, not to the company."],
  ],
  prices: [
    ["FII or FPI", /\bF(?:II|PI)s?\b/, "large investors from outside India, such as foreign funds."],
    ["DII", /\bDIIs?\b/, "large Indian investors: mutual funds, insurers, pension funds and banks."],
    ["India VIX", /\bIndia VIX\b/, "how much NIFTY option prices expect the index to swing in the next 30 days, as a yearly %."],
    ["Breadth", /\bbreadth\b/i, "how many shares take part in a move, not only the largest."],
    ["Price band", /\bprice band\b/i, "the lowest and the highest price a bid for one share can name in an IPO."],
    ["bp", /\b\d+ ?bps?\b/, "a basis point: 0.01 of a percentage point."],
    ["NAV", /\bNAV\b/, "what one unit of a fund is worth: all it holds divided by its units."],
    ["AUM", /\bAUM\b/, "all the money a fund looks after."],
    ["TER", /\bTER\b/, "what a fund charges a year, as a share of your money. It is already taken out of the returns."],
    ["TRI", /\bTRI\b/, "an index counted with its dividends put back in."],
    ["XIRR", /\bXIRR\b/, "your return a year, counting the day each rupee went in or came out."],
    ["SIP", /\bSIPs?\b/, "the same amount put in every month."],
    ["Riskometer", /\briskometer\b/i, "the fund's own risk label, from Low to Very High, set by SEBI's rules."],
    ["Yield to maturity", /\byield to maturity\b/i, "the return a year if every bond is held to its end and pays in full."],
    ["Macaulay duration", /\bmacaulay\b/i, "the average wait, in years, for a bond's money to come back."],
    ["Treasury bill", /\bTreasury bills?\b|\bT-bills?\b/, "a loan to the government of up to a year, sold for less than it pays back."],
    ["Repo rate", /\brepo rate\b/i, "the rate at which the Reserve Bank lends to banks overnight."],
    ["Margin funding", /\bmargin funding\b|\bMTF\b/i, "buying shares with part of the money lent by the broker, at interest."],
  ],
  options: [
    ["F&O", /\bF&O\b/, "futures and options: contracts on a share's or an index's price at a later date."],
    ["Lot", /(?:^|\n|[^a\s]\s)lots?\b/i, "the smallest number that can be bought at once."],
    ["Expiry", /\bexpir(?:y|ies)\b/i, "the last day of a contract."],
    ["Strike", /\bstrikes?\b/i, "the price written into an option."],
    ["Call and put", /\b(?:calls? (?:and|or) puts?|call option|put option|puts? for each call)\b|\bPuts open\b/i, "a call gains when the price rises above its strike, a put when it falls below."],
    ["ATM, ITM and OTM", /\b(?:ATM|ITM|OTM)\b/, "a strike at today's price; one that would pay if it ended now; one that would not."],
    ["Premium", /\bnet premium\b|\bpremium (?:paid|received)\b|\bby premium\b/i, "the price of an option."],
    ["Open contracts (OI)", /\bopen interest\b|\bopen contracts\b|\bcontracts open\b|\bOI\b/i, "futures or options bought and sold and not closed yet."],
    ["Put-call ratio", /\bput-call ratio\b|\bPCR\b|\bputs for each call\b/i, "puts open for each call open. Above 1, there are more puts."],
    ["Max pain", /\bmax pain\b/i, "the strike at which the options open today would pay their buyers the least."],
    ["Implied volatility (IV)", /\b[Ii]mplied volatility\b|\bIV\b(?=[\s\S]*[Ss]trike)/, "the yearly swing an option's price stands for."],
    ["Delta", /\bdelta\b|\bDelta\b(?! [A-Z])/, "how much an option's price moves when the share or the index moves by 1."],
    ["Theta", /\btheta\b/i, "what an option loses in a day if nothing else changes."],
    ["Vega", /\bvega\b/i, "how much an option's price moves when implied volatility moves by 1 point."],
    ["Straddle", /\bstraddles?\b/i, "a call and a put at the same strike, both bought or both sold."],
    ["Strangle", /\bstrangles?\b/i, "a call at a higher strike and a put at a lower one, both bought or both sold."],
    ["Iron condor", /\bcondors?\b/i, "a call and a put sold, and one of each bought further out to cap the loss."],
  ],
  test: [
    ["Backtest", /\bback-?test(?:s|ed|ing)?\b/i, "a rule tried on past prices."],
    ["Paper trading", /\bpaper (?:trad\w+|sessions?|orders?)\b/i, "practice with pretend money at real prices."],
    ["Stop loss", /\bstop[- ]loss\b/i, "a price, set before, at which a losing trade is closed."],
    ["Trailing stop", /\btrailing stop\b/i, "a stop that follows the price when it goes your way."],
    ["Drawdown", /\bdrawdowns?\b/i, "the fall from a high to the low after it."],
  ],
  tax: [
    ["TDS", /\bTDS\b/, "tax taken out before the money reaches you."],
    ["STT", /\bSTT\b/, "a tax on each trade on an Indian exchange."],
    ["ITR", /\bITR\b/, "the income tax return, the form you file each year."],
    ["AIS", /\bAIS\b/, "the income tax department's own list of your income and trades."],
    ["Schedule 112A", /\b112A\b/, "the part of the return that lists shares and equity funds sold after more than a year."],
    ["Slab rate", /\bslab\b/i, "the tax rate for your level of income."],
  ],
  chart: [
    ["Supertrend", /\bsupertrend\b/i, "a line that trails the price: under it while it rises, over it while it falls."],
    ["Stage 2", /\bstage 2 ?(?:\+|and|only|$)/im, "the price is above a rising 150-day average."],
    ["RSI", /\bRSI\b/, "momentum from 0 to 100: high after a run of gains, low after a run of losses."],
    ["EMA", /\bEMA\b/, "an average of past closes that leans on the newest."],
    ["MACD", /\bMACD\b/, "the gap between a fast and a slow average of the price."],
    ["ATR", /\bATR\b/, "the average range of a candle, from its high to its low."],
    ["Bollinger bands", /\bbollinger\b/i, "lines above and below an average, wider when the price swings more."],
    ["200-day average", /\b200-day average\b/i, "the average of the last 200 days' closing prices."],
    ["Golden cross", /\bgolden cross\b/i, "the 50-day average rising above the 200-day average."],
  ],
};
const WORDS = (Object.keys(BY_GROUP) as ShortGroup[]).flatMap((group) => BY_GROUP[group].map(([name, seen, means]) => ({ group, name, seen, means })));

/** The words of `text` a beginner may not know, each once, in the order the page shows them. `said`: what the box already explains, left out. */
export function wordsIn(text: string, said = ""): { name: string; means: string }[] {
  return WORDS.map(({ name, seen, means }) => ({ name, means, at: text.search(seen), told: said.includes(`${name}:`) || said.includes(`${name}.`) || said.includes(`${name},`) }))
    .filter((w) => w.at >= 0 && !w.told).sort((a, b) => a.at - b.at).map(({ name, means }) => ({ name, means }));
}
export const EVERY_WORD = WORDS.map(({ name, group, means }) => ({ name, group, means }));
