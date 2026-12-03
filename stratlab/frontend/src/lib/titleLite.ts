/* The titles a visitor's tab gets that need no menu (lib/nav.ts): apart from title.ts so the landing page's first download does not carry the
 * menu's whole page list (rel106, landing budget). title.ts adds "Sign in: <page>" for an app address. */
import { HOME_TITLE, withBrand } from "../content/seo";
import { isAppPath } from "./deepLinks";

/** The pages anyone can open, with the name each gives its tab: the policies, the sign-in addresses and the landing page's
 * "about". Every public page has a title of its own, never the sign-in page's. */
export const PUBLIC_TITLES: Record<string, string> = {
  "/terms": "Terms", "/privacy": "Privacy", "/refunds": "Refunds", "/contact": "Contact",
  "/login": "Sign in", "/signup": "Sign up", "/about": "About", "/faq": "Questions", "/library": "Strategy library",
};

/** The title of a page nothing is at. */
export const NOT_FOUND_TITLE = withBrand("Page not found");

/** The title for a visitor at an address that needs no menu name (the public pages, the plans, a page nothing is at); undefined for an
 * app address, which the sign-in title names with its page (title.ts signedOutTitle). */
export function signedOutTitleLite(path: string): string | undefined {
  const p = path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
  if (PUBLIC_TITLES[p]) return withBrand(PUBLIC_TITLES[p]);
  if (p === "/plans" || p === "/pricing" || p === "/upgrade") return withBrand("Plans");      // signed in or out, one name (LIVE13A-023)
  if (p === "/help") return withBrand("Help");
  if (p === "/") return HOME_TITLE;
  if (p === "/tour") return withBrand("How StratLab works");          // a visitor's tour: the landing's spaces and steps (LIVE9B-029)
  if (p === "/features") return withBrand("What StratLab does");      // its own title, not the home page's (DI-033)
  if (p === "/app") return withBrand("Get the app");                 // readable signed out: the install steps (DI-029)
  if (!isAppPath(p)) return NOT_FOUND_TITLE;
  return undefined;
}
