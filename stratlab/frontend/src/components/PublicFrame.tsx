import { useRef, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { LegalLinks } from "./LegalLinks";
import { Logo } from "./Logo";
import { SkipLink } from "./SkipLink";
import { signedInHere, startSignIn, warmSignIn } from "../lib/signin";
import { useDetailsDismiss } from "../lib/useDetailsDismiss";
import { BROWSE_COMPANIES } from "../content/seo";
import "./publicframe.css";

/** The site's public pages, the same list as the pages the server draws (backend stock_pages.PUBLIC_MENU, AS1) and the landing page's
 * header (NAV3, LIVE9A-019), and the menu index.html draws before the app starts: none asks for sign-in. The logo is the way home. */
export const PUBLIC_MENU: [string, string][] = [["/stocks", "Companies"], ["/themes", "Themes"], ["/library", "Library"], ["/tax/advance-tax", "Tax"],
  ["/pricing", "Plans"], ["/blog", "Blog"], ["/help", "Help"]];
/* (30 Dec 2026, the approved pictures 61 and 115: Tax joined the menu; About and Contact stand in the footer's box and in the tabs over the About, Contact and policy pages) */

/** The menu's page an address belongs to, underlined there; undefined on the home page and the pages outside the menu. */
export const menuAt = (path: string): string | undefined => {
  const p = path.replace(/\/+$/, "") || "/";
  if (p === "/plans") return "/pricing";
  if (["/faq", "/about", "/contact", "/terms", "/privacy", "/refunds"].includes(p)) return "/help";
  return PUBLIC_MENU.find(([to]) => p === to || p.startsWith(`${to}/`))?.[0];
};

/** The public menu's links, the one that is open underlined. */
export const MenuLinks = () => {
  const at = menuAt(useLocation().pathname);
  return <>{PUBLIC_MENU.map(([to, label]) => <a key={to} href={to} aria-current={to === at ? "page" : undefined}>{label}</a>)}</>;
};

/** The footer's way to the public pages that show real work: the strategy library with the verdict each earned, the
 * company pages (DK-008: the library was reachable from one link far down the landing page) and the blog, the daily
 * market briefs and research (BLOG-1; a page of the API, like the companies, so a plain link). Under them, the company
 * directories (SEO-1), so every company page is a few links from any public page: plain links, the API serves them. seo208: India's IPOs
 * and market data pages too. */
export const SiteLinks = () => (
  <>
    <nav className="k-row k-small legal-links" aria-label="Explore">
      <Link className="muted" to="/library">Strategy library</Link>
      <a className="muted" href="/stocks">Companies</a>
      <a className="muted" href="/themes">Themes</a>
      <a className="muted" href="/blog">Blog</a>
      <Link className="muted" to="/plans">Plans</Link>
      <a className="muted" href="/status">Data status</a>
      {/* seo208: India's public IPO and market data pages (the API draws them, so plain links), as the server's own footer has them */}
      <a className="muted" href="/ipo/in">IPOs</a>
      <a className="muted" href="/market/in">Market data</a>
      <a className="muted" href="/streak-alternative">Streak alternative</a>
    </nav>
    <nav className="k-row k-small legal-links" aria-label="Browse companies" data-browse-companies>
      <span className="muted">Browse companies:</span>
      {BROWSE_COMPANIES.map(([to, name]) => <a key={to} className="muted" href={to}>{name}</a>)}
    </nav>
  </>
);

/** The foot of every public page: the site's links and the policies in one outlined box, and under it what the page's own frame says the site is. */
export const SiteFoot = ({ children }: { children?: ReactNode }) => <><div className="foot-box"><SiteLinks /><LegalLinks /></div>{children && <p className="small muted foot-line">{children}</p>}</>;

/** For someone already signed in: a plain link (a whole page load, so the app starts, not the visitor's landing page). */
export const OpenApp = ({ className = "btn outline sm" }: { className?: string }) => <a className={className} href="/">Open StratLab</a>;

/** The frame around every public page that isn't the landing page itself (a shared verdict, StratLab's library, "Sign in
 * to see …", "Page not found"): the logo home, a way in, the page in a `main`, and the policies at the bottom. */
/** `foot` false: the footer waits (a page whose words are still on their way: drawn under a short page, it moved down when they came,
 * LIVE8A-017's layout shift on /about at 390). */
export function PublicFrame({ children, className = "", action, foot = true }: { children: ReactNode; className?: string; action?: ReactNode; foot?: boolean }) {
  const menu = useRef<HTMLDetailsElement>(null);
  useDetailsDismiss(menu);
  return (
    <div className="pub">
      <SkipLink />
      <header className="pub-nav">
        <Link to="/" aria-label="StratLab home"><Logo size={40} /></Link>
        {/* wider screens: the same links as a row, as on the landing page and the company pages (R80-017: a visitor reading a
            strategy had no way to Plans or the questions but the logo) */}
        <nav className="pub-links" aria-label="Site">
          <MenuLinks />
        </nav>
        {/* on a phone (640px and under) the way to the rest of the site: the same `details` Menu the landing page has. Beside a
            page's own wide button (/library's "Continue with Google") the Menu sits mid-header, so its list opens from the
            button's left edge, under it, not out to the screen's left edge (R29A-009) */}
        <details className={`lp-menu pub-menu${action ? " pub-menu-start" : ""}`} ref={menu}>
          <summary>Menu</summary>
          <nav aria-label="Site (menu)">
            <MenuLinks />
          </nav>
        </details>
        {action ?? (signedInHere() ? <OpenApp /> : <a className="btn outline sm" href="/" onPointerEnter={warmSignIn} onFocus={warmSignIn} onTouchStart={warmSignIn} onClick={(e) => { e.preventDefault(); void startSignIn(); }}>Sign in</a>)}
      </header>
      <main id="main" tabIndex={-1} className={`pub-main k-page ${className}`.trim()}>{children}</main>
      {foot && <footer className={`pub-main ${className}`.trim()}><SiteFoot /></footer>}
    </div>
  );
}
