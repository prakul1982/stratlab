import { lazy, Suspense, useLayoutEffect, useRef, type ComponentType } from "react";
import { useLocation } from "react-router-dom";
import { NOT_FOUND_TITLE, signedOutTitleLite } from "../lib/titleLite";
import { isPlansPath, slimOf, visitorView } from "../lib/deepLinks";
import { applySeo, seoFor, type SeoKind } from "../lib/seo";
import { HOME_TITLE, landingHeading, landingIntro, withBrand } from "../content/seo";
import { heldStartup } from "../lib/held";
import { Opening } from "../components/LoadGuard";
import { importWithRetry } from "../lib/lazyRetry";
import { PublicMarkets } from "../components/watch/PublicLauncher";

/* What someone without an account sees, at any address: the landing page (at a section, or with a sign-in panel), the
 * policies, a shared verdict, StratLab's own strategy library, "Sign in to see …" on an address inside the app, or "Page
 * not found". The app uses it for the same people (signed out, or in the moment before sign-in is known), and a plain
 * visitor's page load runs only this (visitor/visitorMain.tsx), without the sign-in library. Each page's code loads when
 * it is opened. */

const page = <K extends string>(load: () => Promise<Record<K, any>>, name: K) => lazy(() => importWithRetry(load).then((m) => ({ default: m[name] as ComponentType<any> })));
export const loadLogin = () => import("../pages/Login");
export const loadLegal = () => import("../pages/LegalPage");
export const loadGate = () => import("../pages/Gate");
export const loadVerdict = () => import("../pages/PublicVerdict");
export const loadLibrary = () => import("../pages/PublicLibrary");
export const loadAd = () => import("../pages/AdLanding");
export const loadTax = () => import("../pages/TaxLanding");
const Login = page(loadLogin, "Login");
const LegalPage = page(loadLegal, "LegalPage");
const SignInGate = page(loadGate, "SignInGate");
const NotFound = page(loadGate, "NotFound");
const PublicVerdict = page(loadVerdict, "PublicVerdict");
const PublicLibrary = page(loadLibrary, "PublicLibrary");
const PublicLibraryEntry = page(loadLibrary, "PublicLibraryEntry");
const AdLanding = page(loadAd, "AdLanding");
const TaxLanding = page(loadTax, "TaxLanding");

/** The first page's code, started at once (in parallel with the rest of the start-up) for an address. */
export function warmVisitorPage(path: string): Promise<unknown> {
  const v = visitorView(path);
  const load = v.kind === "tax" ? loadTax : v.kind === "landing" ? loadLogin : v.kind === "legal" ? loadLegal : v.kind === "verdict" ? loadVerdict
    : v.kind === "library" || v.kind === "libraryEntry" ? loadLibrary : loadGate;
  return load().catch(() => undefined);       // only a head start: the page itself reports a failed download
}

const BOOT_PATH = location.pathname;

/** `userId`: someone signed in who opened a page anyone sees (a policy, a shared verdict): their Market Watch, not the visitor's board. */
export function VisitorApp({ userId }: { userId?: string } = {}) {
  const { pathname, search } = useLocation();
  const view = visitorView(pathname, search);
  const kind: SeoKind = view.kind === "gate" ? "gate" : view.kind === "notfound" ? "notfound" : view.kind === "verdict" ? "verdict" : "public";
  // the tab's title and what search engines are told, before the page adds anything of its own (a verdict names itself)
  const first = useRef(true);
  useLayoutEffect(() => {
    const start = first.current;
    first.current = false;
    // a strategy's page arrives with its own title and tags from the build; until its data is here the tab keeps them, not
    // "Strategy library" for a second and then its name again (R10V-006)
    if (start && view.kind === "libraryEntry" && document.title && document.title !== HOME_TITLE) return;
    if (view.kind === "tax") return;        // tax122: the page sets its own title, description and canonical address (pages/TaxLanding.tsx), as the ad landing does
    const title = view.kind === "notfound" ? NOT_FOUND_TITLE : view.kind === "verdict" ? withBrand("Shared verdict")
      : view.kind === "libraryEntry" ? withBrand("Strategy library") : signedOutTitleLite(pathname) ?? withBrand("Sign in");
    document.title = title;
    applySeo(seoFor(pathname, kind, view.kind === "libraryEntry" ? { index: false } : {}), title);
    // an app address names the page it waits for ("Sign in: Holdings"): the menu's page list is fetched for it, not carried by the landing page
    if (!["notfound", "verdict", "libraryEntry"].includes(view.kind) && !signedOutTitleLite(pathname)) {
      let live = true;
      void import("../lib/title").then((m) => { if (live) { const t = m.signedOutTitle(pathname); document.title = t; applySeo(seoFor(pathname, kind, {}), t); } }).catch(() => undefined);
      return () => { live = false; };
    }
  }, [pathname, kind, view.kind]);

  // while a page's code downloads, the page is still a page: a main landmark with a heading (R6V-013)
  const wait = <main id="main" tabIndex={-1}><h1 className="sr-only">StratLab</h1><Opening label="Opening StratLab" /></main>;
  // ...and when the page came with its own words (a cold /library, /pricing or /faq), those words stay on screen while its
  // code downloads, instead of a splash that replaces them for a second (R10V-006); with none, the splash
  // (not for /faq: its words are one heading, and the landing page then drew above it and scrolled to its questions, a
  // 0.6 layout shift on a phone; the splash replaces nothing that moves (R80-003))
  // only for the address the visit opened on: a click to another page (no transition now, R17-003) waits on the splash, not on
  // the first page's words
  const words = pathname !== BOOT_PATH || (view.kind === "landing" && view.section === "faq") ? "" : heldStartup();
  const fallback = words ? <div style={{ display: "contents" }} data-held dangerouslySetInnerHTML={{ __html: words }} /> : wait;
  return (
    <>
    {/* the ad landing waits on the splash: the words held for "/" are the full landing page's, not its own */}
    <Suspense fallback={view.kind === "ad" ? wait : fallback}>
      {view.kind === "ad" ? <AdLanding />
        : view.kind === "tax" ? <TaxLanding />
        : view.kind === "landing" ? <Login section={view.section} heading={landingHeading(pathname)} intro={landingIntro(pathname)} plansOnly={isPlansPath(pathname)} slim={slimOf(pathname) ?? undefined} />
        : view.kind === "legal" ? <LegalPage />
        : view.kind === "verdict" ? <PublicVerdict token={view.token} />
        : view.kind === "library" ? <PublicLibrary />
        : view.kind === "libraryEntry" ? <PublicLibraryEntry id={view.id} />
        : view.kind === "gate" ? <SignInGate />
        : <NotFound signedIn={false} />}
    </Suspense>
    {/* Market Watch on a public page only for someone signed in (LIVE5-007: the round button sat over the Free plan's bullets on an
        iPhone, for visitors the board wasn't for); outside the page's own loading (MW-1) */}
    {userId && <PublicMarkets userId={userId} />}
    </>
  );
}
