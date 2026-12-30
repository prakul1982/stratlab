/** Every page of Admin, in menu order (Release 245; the owner, 26 Dec: "I need every data point of everything"): a group, and in it one page for each job.
 * The menu, the search box, the routes, the tab titles and Home's map are all made from these two lists. To add a page: a line here and
 * its view in AdminPage's VIEWS (unit/admin245.test.mjs checks that the two agree). */
export type GroupId = "people" | "money" | "posts" | "data" | "decks" | "checks" | "system";
export const GROUPS: { id: GroupId; label: string }[] = [
  { id: "people", label: "People" }, { id: "money", label: "Money" }, { id: "posts", label: "Emails and posts" }, { id: "data", label: "Data" },
  { id: "decks", label: "Decks and library" }, { id: "checks", label: "Checks" }, { id: "system", label: "System" },
];

export interface Place { group: GroupId; path: string; label: string; lede: string; /** other words a person may look for it by */ words?: string; /** a sub-address the page reads itself (:kind) */ sub?: string }
const P = (group: GroupId, path: string, label: string, lede: string, words = "", sub?: string): Place => ({ group, path, label, lede, words, ...(sub ? { sub } : {}) });

export const PLACES: Place[] = [
  P("people", "users", "Users", "Everyone with an account: their plan, when they joined, when they last came and what they used this month.", "plan email delete change trial account customers"),
  P("people", "ending", "Plans ending", "Plans you gave by hand that end soon or have just ended, and sign-ins that never got a profile.", "expire renew given orphan"),
  P("people", "tests", "Test accounts", "Accounts of your own for trying a plan the way a customer sees it.", "tier sign-in link reviewer"),
  P("people", "view-as", "See it as a plan", "Look at the whole site the way a Free, Basic or Pro customer sees it.", "view as free basic pro"),
  P("people", "invites", "Invites", "Free months people earned by bringing friends, and the ones waiting for your look.", "referral reward friend"),
  P("people", "feedback", "Feedback", "What people reported from the Feedback button. Each new one is also emailed to you.", "bug idea report inbox"),
  P("people", "leaving", "Why people leave", "The reasons people gave when they cancelled a plan.", "exit survey cancel churn"),
  P("people", "live", "Paper trading now", "Every paper trading session running at this moment.", "sessions stop"),

  P("money", "payments", "Payments", "Read from Razorpay now, and the switch that pauses new payments.", "pause stop accept razorpay subscription failed refund revenue webhook"),
  P("money", "decks", "Decks sold", "Company decks bought one at a time.", "deck pass 99 single"),
  P("money", "refunds", "Refund check", "Whether a buyer had already downloaded before asking for the money back.", "refund cancel"),
  P("money", "offers", "Offers and students", "The launch offer, the founding price and student requests.", "launch promo founding discount student college"),
  P("money", "prices", "Prices outside India", "What each plan costs in every other currency.", "currency dollar euro plans"),
  P("money", "invoices", "Invoices", "Every invoice, and the seller's details printed on them.", "gst seller pan address tax"),

  P("posts", "emails", "Every email", "Every email StratLab sends, as a reader gets it. The market briefs are the newest real issues; the rest use made-up details.", "preview newsletter brief template", ":kind"),
  P("posts", "follows", "Follow emails", "Emails about the companies and themes people follow: the switch and the daily limit.", "follow cap"),
  P("posts", "signup", "Growth and sign-up emails", "The emails after sign-up, the weekly index article, shared pages and guest saves.", "welcome loops weekly index share"),
  P("posts", "linkedin", "LinkedIn", "The daily theme post on the StratLab page: connect it, switch it on, see the next one and the last ones.", "social post x twitter"),
  P("posts", "blog", "Blog", "Articles waiting for you, and the ones that are up.", "article publish"),
  P("posts", "maker", "Who makes StratLab", "The short note about the maker on the front page.", "landing founder about photo"),

  P("data", "jobs", "Jobs", "Everything that runs by itself, when it ran, when it runs next, and a button to run it now.", "background schedule cron log run now breadth"),
  P("data", "sources", "Sources", "Every outside place the data comes from, with its last good answer and its last failure.", "nse bse sec amfi zerodha feed health"),
  P("data", "broker", "Broker login", "Indian prices, paper trading and market breadth need the broker's login each trading day.", "zerodha kite automatic login token live price feed"),
  P("data", "holidays", "Holidays", "The days each exchange is shut, and where each list came from.", "calendar exchange closed"),
  P("data", "funds", "Fund houses", "Mutual fund houses whose monthly portfolios are read, month by month.", "amfi ppfas scheme portfolio mutual"),
  P("data", "ipos", "IPO documents", "IPO papers waiting to be read, and the history of past IPOs.", "drhp rhp queue prospectus listing"),
  P("data", "customers", "Customers and suppliers", "Names found in filings that wait to be matched to a company.", "supply chain names queue"),
  P("data", "updates", "Business updates", "Which companies' monthly and quarterly business figures are read, and how far back.", "coverage sales deposits volumes reliability"),

  P("decks", "month", "Decks this month", "How many decks people opened or downloaded.", "count downloads"),
  P("decks", "themes", "Theme decks", "How each theme is served: its grade, known issues, your switches and going back to the last good one.", "engine grade rollback switch"),
  P("decks", "companies", "Company decks", "How each company's deck is served: its grade, known issues, and flags waiting for a second look.", "engine grade rollback flags hold"),
  P("decks", "ask", "Ask this analysis", "Questions people ask about a deck: the switch, daily limits, use and cost.", "question chat limit"),
  P("decks", "rollup", "A theme's companies", "One theme's companies with every check each of them passed or failed.", "roll-up x-ray"),
  P("decks", "kept", "Kept themes", "Every theme worked out once and served to everyone.", "library map refresh remove flagged missing"),
  P("decks", "files", "Kept deck files", "Every stored theme deck with its publication check.", "gate old remove"),
  P("decks", "strangers", "Wrong descriptions", "Companies whose stored description opens on another company.", "stranger name"),
  P("decks", "results", "Kept results", "What is worked out once and kept for everybody, how often each was used, and its size.", "shared stores saved searches hit rate"),
  P("decks", "rebuild", "Page rebuild", "How many company pages have been made again with today's rules.", "stored pages facts version"),

  P("checks", "features", "Every feature", "The daily check that opens every feature and says what passed.", "platform health test"),
  P("checks", "market", "Whole market", "Every listed company's figures compared with their source, one at a time, all day.", "audit mismatch"),
  P("checks", "audit", "Company audit", "The full analysis run on a set of companies you choose, each figure compared with its source.", "data audit nifty 50"),
  P("checks", "notes", "Theme notes", "What the theme engine noticed about a theme's coverage. It works on these itself.", "coverage gap engine"),
  P("checks", "reported", "Reported strategies", "Library strategies that users reported.", "moderate hide"),
  P("checks", "rules", "Rates and rules", "Tax rates, charges, lot sizes and other rules StratLab uses, and the official pages they come from.", "tax stt brokerage charges watch"),

  P("system", "errors", "Server errors", "Crashes since the server started, and the last ones from before it.", "crash ref code bug"),
  P("system", "ai", "AI and its cost", "Every AI provider: whether it answers, how well, and what it cost this month.", "claude groq gemini model key spend credit fill site"),
  P("system", "services", "Services", "Email, alerts, error reports and the other services, each with its light and a test.", "sentry telegram brevo resend mail finnhub test email bills"),
  P("system", "storage", "Storage", "How full each database is, what fills it, and the nightly cleaner.", "supabase database size space"),
  P("system", "memory", "Memory", "What the server holds in memory now, and which heavy job has its turn.", "ram cache railway"),
  P("system", "fixed", "Fixed by itself", "What failed, what StratLab tried, and what it put right without you.", "autofix self healing retry"),
  P("system", "build", "Build", "Which version of the code is running, and when the server last started.", "release commit deploy real prices testing"),
];

export const placePath = (p: Place): string => `/admin/${p.group}/${p.path}`;
export const placesOf = (g: GroupId): Place[] => PLACES.filter((p) => p.group === g);
const at = (key: string): string => `/admin/${key}`;

/** Where each address of the Admin before this one went (kept in emails, bookmarks and the server's own links): its page now. */
const OLD: Record<string, string> = {
  users: "people/users", feedback: "people/feedback", social: "posts/linkedin", emails: "posts/emails", quality: "checks/market", library: "decks/kept", engines: "decks/themes",
};
/** The even older ?tab= names. */
const OLD_TABS: Record<string, string> = { users: "people/users", billing: "money/payments", checks: "data/jobs", services: "system/services" };

/** An Admin address as it is written today: an old section's opens the page that took its place, a group's own opens its first page. `search` is kept. Null when it is
 * already a page's address, or names nothing. */
export function moved(pathname: string, search = ""): string | null {
  const [, admin, a = "", b = "", ...rest] = pathname.replace(/\/+$/, "").split("/");
  if (admin !== "admin") return null;
  const q = new URLSearchParams(search);
  if (!a) {
    const to = OLD_TABS[q.get("tab") ?? ""];
    if (!to) return null;
    q.delete("tab");
    return at(to) + (q.size ? `?${q}` : "");
  }
  const tail = search && !search.startsWith("?") ? `?${search}` : search;
  if (a === "data" && !b && q.get("kite")) return at("data/broker") + tail;           // the morning alert's link signs in to the broker
  if (OLD[a]) return at([OLD[a], b, ...rest].filter(Boolean).join("/")) + tail;
  if (!b && GROUPS.some((g) => g.id === a)) return placePath(placesOf(a as GroupId)[0]) + tail;
  return null;
}

/** The page an address opens, and null for Home. */
export function placeAt(pathname: string): Place | null {
  const [, , a = "", b = ""] = pathname.split("/");
  return PLACES.find((p) => p.group === a && p.path === b) ?? null;
}

export type Hit = { key: string; label: string; where: string; to: string };
const fold = (s: string) => s.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
/** What the search box finds: the pages, by their name, group, words and what they show, then the jobs and the sources by name. A page whose own name starts with what was
 * typed comes first. */
export function find(query: string, extra: Hit[] = []): Hit[] {
  const words = fold(query).split(" ").filter(Boolean);
  if (!words.length) return [];
  const has = (text: string) => { const t = ` ${fold(text)}`; return words.every((w) => t.includes(` ${w}`)); };
  const rank = (label: string) => (fold(label).startsWith(words.join(" ")) ? 0 : has(label) ? 1 : 2);
  const pages = PLACES.filter((p) => has(`${p.label} ${groupLabel(p.group)} ${p.words ?? ""} ${p.lede}`))
    .map((p) => ({ key: `${p.group}/${p.path}`, label: p.label, where: groupLabel(p.group), to: placePath(p) }))
    .sort((a, b) => rank(a.label) - rank(b.label));
  return [...pages, ...extra.filter((h) => has(`${h.label} ${h.where}`))];
}
export const groupLabel = (g: GroupId): string => GROUPS.find((x) => x.id === g)!.label;
