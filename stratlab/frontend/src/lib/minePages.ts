import { MINE_NAME } from "./spaces";

/** My space's own pages and the account's, on All features and on Help, listed beside the three spaces' groups: every page, as the lede says (DI-015:
 * Settings, Account, Plans, Help, Contact and the assistant were missing). */
/** `words`: what a search also finds the page by. A line stays near the length of its neighbours', so no box of a row stands half empty beside it. */
export const MINE_PAGES: { to: string; label: string; line: string; words?: string }[] = [
  { to: "/mine", label: MINE_NAME, line: "Your net worth, today's change, the markets, what is coming up and your watchlist, in the order you choose." },
  { to: "/news", label: "Today's brief", line: "A short brief after each market close, for India, the US and the companies you follow." },
  { to: "/research/watchlist", label: "Watchlist", line: "The companies you follow, and the Alerts tab: a message when a stock or the market does what you asked about." },
  { to: "/calendar", label: "Calendar", line: "Results, corporate actions, IPO dates, market events and your own money dates, day by day." },
  { to: "/settings#accounts", label: "Connected accounts", line: "Your broker's files, your funds and the statements inbox, and the brokers, EPF, NPS and tax statement that update by themselves.",
    words: "holdings file tradebooks funds statement connections Zerodha Upstox Dhan IBKR" },
  { to: "/settings", label: "Settings", line: "Where alerts and emails go, what you see first, the theme and the connection check." },
  { to: "/account", label: "Account", line: "Your profile, plan, usage, invoices, how you sign in and your data." },
  { to: "/plans", label: "Plans", line: "What each plan includes, and the prices." },
  { to: "/invite", label: "Invite friends", line: "Your invite link, and the free months you earn when friends join." },
  { to: "/app", label: "Get the app", line: "Put StratLab on your phone's home screen and get notifications." },
  { to: "/assistant", label: "Connect an AI assistant", line: "Keys that let Claude or ChatGPT use your StratLab, each one revocable." },
  { to: "/help", label: "Help", line: "The tour, every explanation StratLab has written, and how to reach a person." },
  { to: "/contact", label: "Contact us", line: "Write to a person at StratLab." },
];
/** Each space's own home, first in its card. */
export const HOME_LINE: Record<string, string> = {
  trade: "Your notebooks, paper trading and options in one place.",
  invest: "Your watchlist at a glance, today's results and red flags, and any company to look up.",
  money: "Your holdings, this year's tax estimate and everything you own.",
};
