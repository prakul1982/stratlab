import type { IconName, Tint } from "../../components/kit/blocks";
/** Every page of Admin, in menu order (Release 245; the owner, 26 Dec: "I need every data point of everything"): a group, and in it one page for each job.
 * The menu, the search box, the routes, the tab titles and Home's map are all made from these two lists. To add a page: a line here and
 * its view in AdminPage's VIEWS (unit/admin245.test.mjs checks that the two agree). */
export type GroupId = "people" | "money" | "posts" | "data" | "decks" | "checks" | "system";
export const GROUPS: { id: GroupId; label: string; icon: IconName; tint: Tint }[] = [
  { id: "people", label: "People", icon: "person", tint: "green" }, { id: "money", label: "Money", icon: "wallet", tint: "gold" }, { id: "posts", label: "Emails and posts", icon: "mail", tint: "purple" },
  { id: "data", label: "Data", icon: "list", tint: "blue" }, { id: "decks", label: "Decks and library", icon: "layers", tint: "orange" }, { id: "checks", label: "Checks", icon: "check", tint: "green" },
  { id: "system", label: "System", icon: "sliders", tint: "grey" },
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

  P("money", "payments", "Payments", "Read from the payment service now, and the switch that pauses new payments.", "pause stop accept razorpay cashfree subscription failed refund revenue webhook"),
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

/** The pages as the menu lists them (30 Dec 2026, the approved picture 33: small pages joined, nothing removed). A page is one or more of the places above; each keeps its own
 * address, its name and its words, and stands as a box at the top of the page it is a part of. Every place is in exactly one page (unit/admin245.test.mjs). */
export interface Part { at: string; name: string; what: string; icon: IconName; tint: Tint }
export interface Page { group: GroupId; label: string; lede: string; parts: Part[] }
const T = (at: string, name: string, what: string, icon: IconName, tint: Tint): Part => ({ at, name, what, icon, tint });
/** a page that is one place: its own name and words */
const one = (group: GroupId, key: string): Page => { const p = PLACES.find((x) => `${x.group}/${x.path}` === key)!; return { group, label: p.label, lede: p.lede, parts: [{ at: key, name: p.label, what: "", icon: "list", tint: "blue" }] }; };
export const PAGES: Page[] = [
  { group: "people", label: "Accounts", lede: "Who has an account, whose plan is ending, and the accounts you test with.", parts: [
    T("people/users", "Users", "everyone, and their plan", "people", "blue"), T("people/ending", "Plans ending", "given by hand", "clock", "orange"),
    T("people/tests", "Test accounts", "your own", "key", "purple"), T("people/view-as", "See it as a plan", "Free, Basic or Pro", "eye", "green")] },
  one("people", "people/invites"),
  { group: "people", label: "What people say", lede: "Reports from the Feedback button, and the reasons given for leaving.", parts: [
    T("people/feedback", "Feedback", "reports and ideas", "question", "blue"), T("people/leaving", "Why people leave", "reasons given", "flag", "orange")] },
  one("people", "people/live"),

  { group: "money", label: "Payments and refunds", lede: "What was paid, the decks sold one at a time, and whether a buyer can be refunded.", parts: [
    T("money/payments", "Payments", "and the pause switch", "wallet", "green"), T("money/decks", "Decks sold", "one at a time", "layers", "orange"), T("money/refunds", "Refund check", "downloaded or not", "check", "blue")] },
  { group: "money", label: "Offers and prices", lede: "The offers that run, students, and what each plan costs in every currency.", parts: [
    T("money/offers", "Offers and students", "launch and founding", "percent", "purple"), T("money/prices", "Prices outside India", "every currency", "coins", "gold")] },
  one("money", "money/invoices"),

  { group: "posts", label: "Emails", lede: "Every email StratLab sends, and the switches for the ones that repeat.", parts: [
    T("posts/emails", "Every email", "as a reader gets it", "mail", "blue"), T("posts/follows", "Follow emails", "switch and limit", "bell", "purple"), T("posts/signup", "Growth and sign-up", "welcome, weekly, shares", "line", "green")] },
  { group: "posts", label: "Posts", lede: "What StratLab says in public: LinkedIn, the blog and the note about its maker.", parts: [
    T("posts/linkedin", "LinkedIn", "the daily post", "news", "blue"), T("posts/blog", "Blog", "waiting and up", "book", "purple"), T("posts/maker", "Who makes StratLab", "on the front page", "person", "gold")] },

  one("data", "data/jobs"),
  { group: "data", label: "Sources and calendar", lede: "Where the data comes from, the broker's daily login, and the days the exchanges are shut.", parts: [
    T("data/sources", "Sources", "is each one answering", "list", "blue"), T("data/broker", "Broker login", "each trading day", "key", "orange"), T("data/holidays", "Holidays", "exchange days off", "calendar", "purple")] },
  { group: "data", label: "Read from papers", lede: "What StratLab reads out of documents: IPO papers, fund portfolios, filings and monthly updates.", parts: [
    T("data/ipos", "IPO documents", "waiting to be read", "doc", "blue"), T("data/funds", "Fund houses", "monthly portfolios", "wallet", "gold"), T("data/customers", "Customers and suppliers", "names to match", "building", "green"),
    T("data/updates", "Business updates", "how far back", "news", "purple")] },

  { group: "decks", label: "Themes", lede: "The theme decks people download, the companies in each theme, and what the engine keeps and notices.", parts: [
    T("decks/themes", "Decks", "how each is served", "percent", "orange"), T("decks/rollup", "Companies", "in each theme", "list", "blue"), T("decks/kept", "Kept themes", "all of them", "book", "purple"),
    T("decks/files", "Kept files", "old copies", "download", "green"), T("checks/notes", "Notes", "the engine's", "news", "gold")] },
  { group: "decks", label: "Company pages", lede: "How each company's deck is served, wrong descriptions, and pages made again with today's rules.", parts: [
    T("decks/companies", "Decks", "how each is served", "building", "orange"), T("decks/strangers", "Wrong descriptions", "another company's words", "warn", "red"), T("decks/rebuild", "Page rebuild", "today's rules", "sliders", "blue")] },
  { group: "decks", label: "How decks are used", lede: "How many are opened, and the questions people ask about them.", parts: [
    T("decks/month", "This month", "opened and downloaded", "download", "blue"), T("decks/ask", "Questions asked", "limits and cost", "question", "purple")] },
  one("decks", "decks/results"),

  one("checks", "checks/features"),
  { group: "checks", label: "Figures against their source", lede: "Every company's figures compared with where they came from.", parts: [
    T("checks/market", "Whole market", "one at a time, all day", "list", "blue"), T("checks/audit", "Company audit", "a set you choose", "building", "orange")] },
  one("checks", "checks/reported"), one("checks", "checks/rules"),

  { group: "system", label: "Errors and fixes", lede: "What went wrong, and what StratLab put right without you.", parts: [
    T("system/errors", "Server errors", "since the restart", "warn", "red"), T("system/fixed", "Fixed by itself", "tried and put right", "check", "green")] },
  one("system", "system/ai"), one("system", "system/services"),
  { group: "system", label: "Storage and memory", lede: "How full the databases are, and what the server holds now.", parts: [
    T("system/storage", "Storage", "databases and cleaner", "layers", "blue"), T("system/memory", "Memory", "the server's, now", "pulse", "purple")] },
  one("system", "system/build"),
];
/** The page a place is a part of. */
export const pageOf = (p: Place): Page => PAGES.find((x) => x.parts.some((t) => t.at === `${p.group}/${p.path}`))!;
export const pagesOf = (g: GroupId): Page[] => PAGES.filter((p) => p.group === g);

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
  const pages = PLACES.filter((p) => has(`${p.label} ${groupLabel(p.group)} ${pageOf(p).label} ${p.words ?? ""} ${p.lede}`))
    .map((p) => ({ key: `${p.group}/${p.path}`, label: p.label, where: pageOf(p).parts.length > 1 ? pageOf(p).label : groupLabel(p.group), to: placePath(p) }))
    .sort((a, b) => rank(a.label) - rank(b.label));
  return [...pages, ...extra.filter((h) => has(`${h.label} ${h.where}`))];
}
export const groupLabel = (g: GroupId): string => GROUPS.find((x) => x.id === g)!.label;
