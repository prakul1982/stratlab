import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { locate, locateGroup } from "./nav";
import { NOT_FOUND_TITLE, PUBLIC_TITLES, signedOutTitleLite } from "./titleLite";
import { BRAND, withBrand } from "../content/seo";

/** The browser tab's title. Every page gets one from the one map of pages (lib/nav.ts): "Holdings · StratLab", the page's
 * own name in the menu and the brand, one pattern everywhere (owner, 18 Nov; content/seo.ts withBrand). A page that knows something
 * more specific (a company's name, a notebook's name) sets it with `useDocTitle`. */
export { withBrand };
export const DEFAULT_TITLE = BRAND;

/** Pages that are not in a space's menu, by address. */
const OWN: Record<string, string> = {
  "/mine": "My space", "/account": "Account", "/settings": "Settings", "/assistant": "Connect an AI assistant", "/app": "Get the app",
  "/invite": "Invite friends", "/plans": "Plans", "/features": "All features", "/dev/kit": "Design kit", "/new": "New notebook",
  "/trade": "Trade home", "/invest": "Invest home", "/money": "Money home", "/research/compare": "Compare", "/research/compare/deck": "Compare companies", "/help": "Help",
};

/** A notebook's tab titles: the notebook itself is "<notebook>", one of its runs "Run v2: <notebook>" and the compare
 * page "Compare runs: <notebook>", so a notebook and its run pages never share a title. */
export const notebookTitle = (name: string | null | undefined, page?: string | null) => (name ? (page ? `${page}: ${name}` : name) : null);

/** The title an address gets before the page adds anything of its own. */
export function titleFor(path: string): string {
  return withBrand(pageName(path));
}

/** The page's own name for its tab (null where the address names no page): the name it has in the menu, alone. A renamed
 * tab ("Breadth", was "Market breadth") and an entry page ("Practise") are named like every other page, not "Breadth · Market
 * today" beside "Movers" (LIVE13A-023). */
export function pageName(path: string): string | null {
  const p = path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
  if (OWN[p]) return OWN[p];
  if (p === "/admin" || p.startsWith("/admin/")) return "Admin";                  // Admin names its own page once it has opened (pages/AdminPage.tsx)
  const company = p.match(/^\/research\/(IN|US)\/([^/]+)(\/deep)?$/);
  if (company) {
    // the company's name from the first frame when it has been opened before (R8O-009: "POLYCAB · StratLab" until the
    // page's numbers arrived)
    const sym = decodeURIComponent(company[2]).toUpperCase();
    const name = knownName(company[1], sym);
    return `${companyName(name, sym)}${company[3] ? " full analysis" : ""}`;
  }
  const chart = p.match(/^\/chart\/([^/]+)\/([^/]+)$/);
  if (chart) { let sym = chart[2]; try { sym = decodeURIComponent(sym); } catch { /* as written */ } return `${sym.toUpperCase()} chart`; }
  const g = locateGroup(p);
  if (g) return g.group.label;
  return locate(p)?.page.label ?? null;
}

/** A company's name for its tab: "Reliance Industries (RELIANCE)", or the symbol alone when the name is the symbol or not
 * known yet. The page's first frame and the drawn page give the same title, with no price in it (owner, 18 Nov). */
export const companyName = (name: string | null | undefined, symbol: string) =>
  name && name.toUpperCase() !== symbol.toUpperCase() ? `${name} (${symbol})` : symbol;

const NAMES_KEY = "stratlab.company-names";

/** A company's name as its page last gave it, kept on this device for the tab's title (at most 200 companies). */
export function rememberName(region: string, symbol: string, name: string | null | undefined) {
  if (!name) return;
  try {
    const all = JSON.parse(localStorage.getItem(NAMES_KEY) || "{}") as Record<string, string>;
    const k = `${region}:${symbol.toUpperCase()}`;
    if (all[k] === name) return;
    delete all[k];
    all[k] = name;
    const keys = Object.keys(all);
    for (const old of keys.slice(0, Math.max(0, keys.length - 200))) delete all[old];
    localStorage.setItem(NAMES_KEY, JSON.stringify(all));
    window.dispatchEvent(new Event("stratlab:company-name"));     // the breadcrumb names the company (LIVE20B-012)
  } catch { /* storage off */ }
}

export function knownName(region: string, symbol: string): string | null {
  try { return (JSON.parse(localStorage.getItem(NAMES_KEY) || "{}") as Record<string, string>)[`${region.toUpperCase()}:${symbol.toUpperCase()}`] ?? null; }
  catch { return null; }
}

const PLAIN_KEY = "stratlab.company-no-line";

/** Whether a company's page has a line on what the company does, kept on this device: the page's wait holds the line's place only where it comes. */
export function rememberLine(region: string, symbol: string, has: boolean) {
  try {
    const all = JSON.parse(localStorage.getItem(PLAIN_KEY) || "[]") as string[], k = `${region}:${symbol.toUpperCase()}`;
    if (all.includes(k) === !has) return;
    localStorage.setItem(PLAIN_KEY, JSON.stringify([...all.filter((x) => x !== k), ...(has ? [] : [k])].slice(-200)));
  } catch { /* storage off */ }
}
export function lineExpected(region: string, symbol: string): boolean {
  try { return !(JSON.parse(localStorage.getItem(PLAIN_KEY) || "[]") as string[]).includes(`${region.toUpperCase()}:${symbol.toUpperCase()}`); }
  catch { return true; }
}

export { PUBLIC_TITLES, NOT_FOUND_TITLE, signedOutTitleLite };

/** The title for a visitor who isn't signed in: "Sign in: Options builder · StratLab" on an app address (so a tab says
 * what it is waiting for), "Plans · StratLab" on /pricing and /plans, "Terms · StratLab" on a policy, "Page not found ·
 * StratLab" where nothing is, the brand alone on the landing page itself. */
export function signedOutTitle(path: string): string {
  const known = signedOutTitleLite(path);
  if (known) return known;
  const p = path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
  if (p === "/admin" || p.startsWith("/admin/")) return withBrand("Sign in");     // never names a page only some open
  const name = pageName(p);
  return withBrand(name ? `Sign in: ${name}` : "Sign in");
}

/** Set the tab's title from a page (runs after the shell's default for the address, so it wins). Pass null while the
 * page has nothing better than the default. */
export function useDocTitle(name: string | null | undefined) {
  const { pathname } = useLocation();
  useEffect(() => { if (name) document.title = withBrand(name); }, [name, pathname]);
}
