import { useRef, type ReactNode } from "react";
import { Logo } from "./Logo";
import { MenuLinks, SiteFoot } from "./PublicFrame";
import { SkipLink } from "./SkipLink";
import { SignInWhy } from "./pub/SignInParts";
import { useDetailsDismiss } from "../lib/useDetailsDismiss";

/** The line under every sign-in page's footer logo: the same words as the landing page's and /login's footer (pages/Login.tsx). */
// conv101 (P6): with the Terms' own sentence on SEBI, word for word as the landing page's footer (content/trust.ts TRUST_LINE)
export const SITE_DISCLAIMER = "Research and paper trading on simulated money. Past results don't predict future returns. StratLab gives facts, not investment advice, and is not a SEBI-registered investment adviser or research analyst.";

/* LIVE11B-002: one sign-in design. A signed-out visit to an app address ("Sign in to see Holdings") is drawn in /login's own frame: its
 * header (the logo home, the public pages' links, the phone's Menu), its ruled band with the sign-in in one centred column, and its
 * footer with the logo, the disclaimer and the links, not the narrower public-page frame with a "Sign in" button and no disclaimer.
 * The classes are /login's (pages/Login.tsx), so both pages share one set of rules in styles.css. */
export function SignInFrame({ children, solo = false }: { children: ReactNode; /** a page with a tool of its own in the column: no card, nothing beside it */ solo?: boolean }) {
  const menu = useRef<HTMLDetailsElement>(null);
  useDetailsDismiss(menu);
  return (
    <div className="lp">
      <SkipLink />
      <header className="lp-nav">
        <a href="/" className="brand" aria-label="StratLab home"><Logo size={46} /></a>
        <nav aria-label="Site">
          <MenuLinks />
        </nav>
        <details className="lp-menu" ref={menu}>
          <summary>Menu</summary>
          <nav aria-label="Site (menu)">
            <MenuLinks />
          </nav>
        </details>
      </header>
      <main id="main" tabIndex={-1}>
        <section className="lp-hero ruled">
          <div className={`lp-wrap lp-hero-grid lp-hero-solo ${solo ? "lp-hero-login" : "lp-in"}`}>
            <div className={`stack g22 lp-hero-copy${solo ? " gate" : " lp-card lp-in-card"}`}>{children}</div>
            {!solo && <SignInWhy />}
          </div>
        </section>
      </main>
      <footer className="lp-foot">
        <div className="lp-wrap"><SiteFoot>{SITE_DISCLAIMER} © {new Date().getFullYear()} StratLab.</SiteFoot></div>
      </footer>
    </div>
  );
}
