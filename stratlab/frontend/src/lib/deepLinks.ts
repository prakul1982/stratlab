/* What an address in the app is, for someone who isn't signed in (or for a page that doesn't exist): the app's own
 * addresses, the landing page's, and a name for each ("Holdings", "this notebook", the company's symbol), so a signed-out
 * visitor on /research/IN/RELIANCE gets "Sign in to see RELIANCE" instead of the landing page at that address, and an
 * address nobody routes gets "Page not found". unit/deepLinks.test.mjs checks APP_ROUTES against main.tsx's routes. */
import { locate, locateGroup } from "./nav";
import { isAdVisit } from "./entry";

/** Every route main.tsx has for a signed-in person (its <Route path>s, without the catch-all). */
export const APP_ROUTES = [
  "/", "/mine", "/all", "/home", "/features", "/trade/g/:group", "/invest/g/:group", "/money/g/:group", "/trade", "/invest", "/money",
  "/notebooks", "/new", "/n/:id", "/n/:id/market", "/n/:id/compare", "/n/:id/e/:v", "/import", "/library", "/options", "/options/backtest",
  "/trade/positioning", "/trade/positioning/stocks", "/options/s/:sid", "/paper", "/paper/:sid", "/trade/journal",
  "/trade/fo-changes", "/trade/closing-auction", "/trade/replay", "/trade/signals", "/trade/signals/:sid", "/trade/events",
  "/research/search", "/plans", "/pricing", "/upgrade", "/help", "/faq", "/tour", "/account", "/settings", "/assistant", "/app", "/invite", "/admin/*", "/news",
  "/holdings", "/tax-report", "/money/net-worth", "/money/mutual-funds", "/money/tax-tools", "/money/calendar",
  "/money/us-tax", "/money/itr", "/money/sip-test", "/money/rates", "/alerts", "/research", "/research/themes",
  "/research/pulse", "/research/compare", "/research/watchlist", "/research/scan", "/research/scans", "/scans",
  "/watchlist", "/research/screens", "/research/rotation", "/invest/breadth", "/invest/etf-gaps", "/invest/holders",
  "/invest/business-updates", "/invest/stock-lending", "/invest/margin-funding", "/invest/ipos", "/invest/ipos/:id", "/dev/kit", "/research/filings",
  "/research/results", "/research/corporate-actions", "/research/IN/:symbol/deep", "/research/US/:symbol/deep",
  "/research/investor", "/chart/:market/:symbol", "/research/:region/:symbol", "/login", "/signup", "/about",
  // IA-1: the one Calendar's own page and Market today's Flows tab
  "/calendar", "/invest/flows", "/invest/heatmap", "/invest/movers",
  // R15: the ad landing; signed in, it is home
  "/start",
  // f5: the Calendar's earnings calls and Invest's business groups
  "/research/earnings-calls", "/invest/groups", "/invest/groups/:slug",
];

const PATTERNS = APP_ROUTES.map((r) => new RegExp("^" + r.replace(/\/\*$/, "(/.*)?").replace(/:[A-Za-z]+/g, "[^/]+") + "/?$"));

/** The landing page and its sections: shown to a visitor as the landing page, scrolled to the section. */
export const LANDING_SECTIONS: Record<string, string | null> = { "/": null, "/pricing": "pricing", "/plans": "pricing", "/upgrade": "pricing", "/help": "faq", "/faq": "faq", "/features": "trade",
  "/login": null, "/signup": null, "/tour": "about" };     // a visitor's tour is the page's three spaces and how it works, not a sign-in wall (LIVE9B-029)

const clean = (path: string) => path.split(/[?#]/)[0] || "/";

/** One of the app's addresses (a page a signed-in person can open, or one that redirects to one). */
export function isAppPath(path: string): boolean {
  const p = clean(path);
  return PATTERNS.some((re) => re.test(p));
}

/** /plans (and /pricing and /upgrade, which are it), the signed-in Plans page's address: a visitor gets the prices on their own page, not the landing page scrolled to
 * them (R22-005: on a phone the page's top showed for 1.4 s and then jumped about 8,900 px). */
export const isPlansPath = (path: string): boolean => ["/plans", "/pricing", "/upgrade"].includes(clean(path).replace(/(.)\/$/, "$1"));

/** The landing addresses that draw only their own part of the page, not the whole of it scrolled to a section (RC2B-032):
 * the questions (/help, /faq), the three spaces (/about) and the way in (/login, /signup). */
export function slimOf(path: string): "faq" | "about" | "login" | null {
  const p = clean(path).replace(/(.)\/$/, "$1");
  return p === "/help" || p === "/faq" ? "faq" : p === "/login" || p === "/signup" ? "login" : null;
}

/** A landing-page address for a visitor: "/", "/pricing", "/help"… (the section to scroll to, or null for the top). */
export function landingSection(path: string): string | null | undefined {
  const p = clean(path).replace(/(.)\/$/, "$1");
  return p in LANDING_SECTIONS ? LANDING_SECTIONS[p] : undefined;
}

/** `restricted`: an address only some accounts open (the admin pages): a visitor is asked to sign in, with no promise
 * of what is there (R6V-013). */
export type Described = { what: string; company?: { region: "IN" | "US"; symbol: string; deep: boolean }; restricted?: boolean };

/** A name for what's at this address, for "Sign in to see …". Null for an address the app doesn't have. */
export function describePath(path: string): Described | null {
  const p = clean(path).replace(/(.)\/$/, "$1");
  if (!isAppPath(p)) return null;
  const co = p.match(/^\/research\/(IN|US)\/([^/]+?)(\/deep)?$/i);
  if (co && !["themes", "pulse", "compare", "watchlist", "scan", "scans", "screens", "rotation", "filings", "results", "corporate-actions", "investor"].includes(co[2].toLowerCase())) {
    let symbol = co[2];
    try { symbol = decodeURIComponent(symbol); } catch { /* keep it as written */ }
    symbol = symbol.toUpperCase().slice(0, 20);
    const deep = !!co[3];
    return { what: deep ? `the deep dive on ${symbol}` : symbol, company: { region: co[1].toUpperCase() as "IN" | "US", symbol, deep } };
  }
  if (/^\/chart\/[^/]+\/[^/]+$/.test(p)) return { what: "this chart" };
  if (/^\/n\/[^/]+\/e\//.test(p)) return { what: "this experiment" };
  if (/^\/n\/[^/]+\/compare$/.test(p)) return { what: "this comparison of experiments" };
  if (/^\/n\/[^/]+/.test(p)) return { what: "this notebook" };
  if (/^\/paper\/[^/]+$/.test(p)) return { what: "this paper trading session" };
  if (/^\/options\/s\/[^/]+$/.test(p)) return { what: "this options session" };
  if (/^\/trade\/signals\/[^/]+$/.test(p)) return { what: "this signal session" };
  if (/^\/admin(\/|$)/.test(p)) return { what: "StratLab", restricted: true };
  const named: Record<string, string> = {
    "/": "your StratLab", "/mine": "My space", "/all": "My space", "/trade": "your Trade home", "/invest": "your Invest home",
    "/money": "your Money home", "/notebooks": "your notebooks", "/new": "the idea builder", "/plans": "the plans",
    "/account": "your account", "/settings": "your settings", "/assistant": "your AI assistant keys", "/app": "the app",
    "/invite": "your invite link", "/tour": "the tour", "/news": "your briefs", "/features": "everything StratLab does", "/dev/kit": "the design kit",
  };
  if (named[p]) return { what: named[p] };
  const g = locateGroup(p);
  if (g) return { what: g.group.label };
  const at = locate(p);
  // a tab renamed by IA-1 is named with its entry: "Find stocks: Figures"
  return { what: at ? (at.page.was ? `${at.group.label}: ${at.page.label}` : at.page.label) : "this page" };
}

/** What a visitor (no account) gets at an address. The landing page and its sections, the policies, a shared verdict
 * and StratLab's own library are open to everyone; an address inside the app asks for sign-in; anything else is not found. */
export type VisitorView =
  | { kind: "landing"; section: string | null; panel?: "login" | "signup" }
  | { kind: "legal" } | { kind: "verdict"; token: string } | { kind: "library" } | { kind: "libraryEntry"; id: string }
  | { kind: "gate" } | { kind: "notfound" } | { kind: "ad" };


const LEGAL = /^\/(about|terms|privacy|refunds|contact)$/;

export function visitorView(path: string, search = ""): VisitorView {
  const p = clean(path).replace(/(.)\/$/, "$1");
  // R15: the ad landing, at its own address and on "/" for a visit from the ad
  if (p === "/start" || (p === "/" && isAdVisit(search))) return { kind: "ad" };
  if (LEGAL.test(p)) return { kind: "legal" };
  const v = p.match(/^\/verdict\/([^/]+)$/);
  if (v) return { kind: "verdict", token: safeDecode(v[1]) };
  if (p === "/library") return { kind: "library" };
  const lib = p.match(/^\/library\/([^/]+)$/);
  if (lib) return { kind: "libraryEntry", id: safeDecode(lib[1]) };
  const section = landingSection(p);
  if (section !== undefined) return { kind: "landing", section, panel: p === "/login" ? "login" : p === "/signup" ? "signup" : undefined };
  // /research/XX/TCS: only India and the US have company pages, so another "market" is a mistyped address, not a page to sign in for
  const co = p.match(/^\/research\/([^/]+)\/([^/]+)(\/deep)?$/);
  if (co && !/^(IN|US)$/i.test(co[1])) return { kind: "notfound" };
  return isAppPath(p) ? { kind: "gate" } : { kind: "notfound" };
}

function safeDecode(s: string): string {
  try { return decodeURIComponent(s); } catch { return s; }
}
