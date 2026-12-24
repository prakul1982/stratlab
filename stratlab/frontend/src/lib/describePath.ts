/* What the sign-in page says an address is ("Sign in to see RELIANCE"). Apart from deepLinks so the landing page's code does not carry the
 * menu's whole page list (lib/nav.ts) it needs only here: it was 20 KB on the landing's first download (rel106, landing budget). */
import { locate, locateGroup } from "./nav";
import { clean, isAppPath } from "./deepLinks";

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
    return { what: deep ? `the full analysis of ${symbol}` : symbol, company: { region: co[1].toUpperCase() as "IN" | "US", symbol, deep } };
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
