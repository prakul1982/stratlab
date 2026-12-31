import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { keptPass } from "../lib/share";
import { Card, CardHead } from "../components/kit/Card";
import { BoxRow } from "../components/kit/blocks";
import { PageHeader } from "../components/kit/PageHeader";
import { Google } from "../components/IconsLite";
import { PublicFrame } from "../components/PublicFrame";
import { publicGet, type ApiError } from "../lib/http";
import { describePath } from "../lib/describePath";
import { emailSignInOn, signIn, signInEnded, signInUnfinished } from "../lib/signin";
import { UNFINISHED_SIGNIN } from "../lib/signinError";
import { hasSavedSession, wantsTryOut } from "../lib/entry";
import { LoadFailed } from "../components/LoadGuard";
import { useDocTitle, withBrand } from "../lib/title";
import { AppLink, InstallSteps, onPhone } from "../components/InstallSteps";
import { EmailSignIn } from "../components/EmailSignIn";
import { SignInFrame } from "../components/SiteFrame";

/* The pages between a visitor and what they asked for: signed out on an app address ("Sign in to see …") and an address
 * nothing is at ("Page not found"). Each says what happened and offers the way on; none moves anyone somewhere else
 * without saying so. These need no account code, so they load with the landing page's small start-up. (A signed-in
 * person's "You don't have access" and Help are in AppGates.tsx.) */

// conv101 (P1): /new for a visitor: one of the library's rule sets tried right here, no sign-in (its code loads only on this address)
const GuestTry = lazy(() => import("../components/GuestTry").then((m) => ({ default: m.GuestTry })));

const SignInButton = ({ label = "Continue with Google", second }: { label?: string; /** under a page's own main button */ second?: boolean }) => (
  <button type="button" className={`btn lp-cta${second ? " outline" : ""}`} onClick={() => void signIn()}><Google />{label}</button>
);

type PublicCompany = { region: string; symbol: string; name: string; page: string };
/** What the lookup of a company's public page found: not yet, the page, or no company at the address. */
type Lookup = { state: "checking" } | { state: "found"; co: PublicCompany } | { state: "none" } | { state: "unknown" };

/** A visitor on an app address (a company, a notebook, Holdings): what is there, and sign-in that comes back to it. A
 * company is looked up first, so the page never promises "Sign in to see NOPESYMBOL": it names the company once it is
 * known, says there is none when there isn't, and until then says "this company". */
export function SignInGate() {
  const loc = useLocation();
  const d = describePath(loc.pathname) ?? { what: "this page" };
  const [look, setLook] = useState<Lookup>({ state: "checking" });
  const region = d.company?.region, symbol = d.company?.symbol;
  useEffect(() => {
    if (!region || !symbol) return;
    let live = true;
    setLook({ state: "checking" });
    publicGet<PublicCompany>(`/public/company/${region}/${encodeURIComponent(symbol)}`)
      .then((c) => { if (live) setLook(c?.page?.startsWith("/stocks/") ? { state: "found", co: c } : { state: "none" }); })
      .catch((e: ApiError) => { if (live) setLook(e.status === 404 ? { state: "none" } : { state: "unknown" }); });
    return () => { live = false; };
  }, [region, symbol]);
  const co = look.state === "found" ? look.co : null;
  const deep = !!d.company?.deep;
  const none = !!d.company && look.state === "none";
  const what = d.company ? (co ? (deep ? `the full analysis of ${co.name}` : co.name) : deep ? "this company's full analysis" : "this company's page") : d.what;
  // signed out by the server in the middle of a visit (a 401): said so, with where they were kept, so it isn't taken for a first visit (RC7-009)
  const ended = !none && signInEnded();
  // a sign-in that came back but couldn't be completed: said in words, with Continue with Google to try again (LIVE3-009)
  const unfinished = !none && !ended && signInUnfinished();
  const title = none ? `No company page for ${symbol}` : ended ? "You were signed out" : unfinished ? "That sign-in didn't finish" : d.restricted ? "Sign in to StratLab" : `Sign in to see ${what}`;
  useEffect(() => {
    if (none) document.title = withBrand("Company not found");
    else if (co) document.title = withBrand(`Sign in: ${co.name}`);
  }, [none, co]);
  // a saved sign-in, or settings that never loaded: signed out isn't known, so no sign-in prompt (R20-002)
  const unsure = !window.STRATLAB_CONFIG || hasSavedSession(window.STRATLAB_CONFIG.SUPABASE_URL, (() => { try { return localStorage; } catch { return null; } })());
  if (unsure) return <main><LoadFailed what="your account" /></main>;
  // Get the app is readable signed out: putting StratLab on the home screen needs no account (DI-029)
  if (loc.pathname.replace(/\/$/, "") === "/app") return (
    <PublicFrame className="gate">
      <PageHeader title="Get the app" lede="Put StratLab on your phone's home screen, with its own icon and full screen. Sign in once it opens, and turn on notifications in it." />
      <Card label="Install StratLab">
        <CardHead title="Install StratLab" level={2} />
        <InstallSteps ios={/iphone|ipad|ipod/i.test(navigator.userAgent)} phone={onPhone()} />
        {!onPhone() && <AppLink />}
      </Card>
      <div className="gate-actions">
        <SignInButton />
        <Link className="btn quiet" to="/">What is StratLab?</Link>
      </div>
    </PublicFrame>
  );
  // LIVE11B-002: the words name both ways in while email sign-in is on, and Google alone only while it is the only way
  const email = emailSignInOn();
  const how = email ? "sign in with Google or your email" : "sign in with Google";
  const guestNew = !none && !ended && !unfinished && loc.pathname.replace(/\/$/, "") === "/new";
  if (guestNew) return <GuestNewFirst email={email} search={loc.search} />;
  return (
    <SignInFrame>
      <h1 className="serif lp-h1 lp-own-h1">{title}</h1>
      <p className="serif lp-lede">{none ? `StratLab has no company page at this address. Check the symbol, or ${how} to search every listed company.`
          : unfinished ? `${UNFINISHED_SIGNIN} This page opens once you're in.`
          : ended ? `Your sign-in ended, so StratLab can't show ${what} until you sign in again. Sign in and this page opens where you left it. What you saved is still in your account.`
          : d.company ? `Company pages, with their numbers, filings, owners and charts, are inside StratLab. It's free to start: ${how} and the page opens if StratLab has one for this company.`
          : d.restricted ? `${how.charAt(0).toUpperCase()}${how.slice(1)} to continue. It's free to start.`
          : `${what.charAt(0).toUpperCase()}${what.slice(1)} ${/s$/.test(what) && !/^this /.test(what) ? "are" : "is"} in your StratLab account. Sign in and this page opens.`}</p>
      {!none && keptPass() && <p className="lp-lede" data-testid="pass-ready"><b>Your Pro link is ready.</b> {how.charAt(0).toUpperCase()}{how.slice(1)} and Pro switches on for that account. No card needed.</p>}
      <div className="row wrap g12">
        <SignInButton />
      </div>
      {/* sign-in by email under Google's, the same form as /login's, while /config.js switches it on (owner, 16 Nov) */}
      <EmailSignIn />
      {co && (
        <Card label="Public page">
          <CardHead title={`${co.name} without signing in`} level={2} />
          <p className="k-small k-muted">The public page has the price, the year's range, key reported numbers and recent filings.</p>
          <a className="link" href={co.page}>Open the public page for {co.name}</a>
        </Card>
      )}
      {/* LIVE12B-004: the same consent line as /login's: this block makes an account the same way */}
      <p className="small muted">Google sign-in reads only your name and email address{email ? "; email sign-in reads only your email address" : ""}. By continuing you agree to the <Link className="link" to="/terms">Terms</Link> and <Link className="link" to="/privacy">Privacy policy</Link>. No card needed. <Link className="link" to="/">What is StratLab?</Link></p>
    </SignInFrame>
  );
}

/** Release 107: /new for a signed-out visitor (a paid ad said "Free, no sign-up", and the page said "Sign in to see the idea builder", 20 s visits,
 * no sign-ups). The no-sign-in try-out is first, in the first screen: a rule in plain words, an NSE stock, Run, then the result against buy and
 * hold with the skill-or-luck verdict. The free account is the next step under it. The same try-out as the landing's (components/GuestTry). */
function GuestNewFirst({ email, search }: { email: boolean; search: string }) {
  const q = new URLSearchParams(search);
  useEffect(() => { document.title = withBrand("Test a trading rule on a real stock, free: no sign-up"); }, []);
  // an ad's address (or #try) goes straight to the try-out block
  useEffect(() => {
    if (!wantsTryOut(search) && location.hash !== "#try") return;
    // already in the first screen (it is, at the top of this page): left where it is, with its heading above it
    const at = document.getElementById("try")?.getBoundingClientRect();
    if (at && (at.top > window.innerHeight * 0.6 || at.top < 0)) document.getElementById("try")?.scrollIntoView({ behavior: "instant" });
  }, [search]);
  return (
    <SignInFrame solo>
      <span className="lp-over">Free, no sign-up</span>
      <h1 className="serif lp-h1 lp-own-h1">Test a trading rule on a real stock</h1>
      <p className="serif lp-lede">Pick a rule, pick a stock, press Run. StratLab tests it on five years of real prices after every charge, and says whether the result looks like skill or luck.</p>
      <section id="try" className="stack g12 gt-try-first" aria-label="Try it now, no sign-in" data-testid="gate-try">
        <Suspense fallback={<div className="lp-card gt-card gt-compact gt-hold" aria-busy="true"><span className="lp-skel lp-skel-p" /><span className="lp-skel lp-skel-p" /></div>}>
          <GuestTry symbol={q.get("symbol")} market={q.get("market")} where="new" compact />
        </Suspense>
      </section>
      <section className="stack g12" aria-labelledby="gate-next" data-testid="gate-next">
        <h2 id="gate-next" className="serif lp-h3">Next: save it, try your own rule, get alerts</h2>
        <p className="small muted">A free account keeps your tests, lets you write your own rule in plain words and sends alerts, and a new one has Pro free for 7 days. No card.</p>
        <div className="row wrap g12"><SignInButton label="Sign up free with Google" second /></div>
        <EmailSignIn />
      </section>
      <p className="small muted">Google sign-in reads only your name and email address{email ? "; email sign-in reads only your email address" : ""}. By continuing you agree to the <Link className="link" to="/terms">Terms</Link> and <Link className="link" to="/privacy">Privacy policy</Link>. <Link className="link" to="/">What is StratLab?</Link></p>
    </SignInFrame>
  );
}

/** An address nothing is at: say so, show it, and offer search and the homes. Signed out, links to the pages anyone can open. */
export function NotFound({ signedIn }: { signedIn: boolean }) {
  const loc = useLocation();
  useDocTitle("Page not found");          // its own tab title (signed out, VisitorApp titles it the same way)
  const body = (
    <>
      <PageHeader title="Page not found"
        lede={<>There's no page at <span className="gate-path">{loc.pathname}</span>. The address may be mistyped, or the page has moved.</>} />
      {signedIn ? (
        <>
          <div className="gate-actions">
            <button type="button" className="btn" onClick={() => window.dispatchEvent(new Event("stratlab:search"))}>Search StratLab</button>
            <Link className="btn quiet" to="/">Go to My space</Link>
          </div>
          <div className="gate-links" aria-label="Places to go">
            <BoxRow icon="pulse" tint="orange" to="/trade" name="Trade">Test trading ideas and paper trade them.</BoxRow>
            <BoxRow icon="building" tint="blue" to="/invest" name="Invest">Research any Indian or US company.</BoxRow>
            <BoxRow icon="wallet" tint="gold" to="/money" name="Money">Holdings, tax and what you own.</BoxRow>
            <BoxRow icon="question" tint="purple" to="/help" name="Help">The tour, search and how to reach a person.</BoxRow>
          </div>
        </>
      ) : (
        <>
          {/* no sign-in button on a page that isn't there: the way home, then the places to go (LIVE8A-013) */}
          <div className="gate-actions">
            <Link className="btn" to="/">Go to the StratLab home page</Link>
          </div>
          <nav className="gate-links" aria-label="Places to go">
            <BoxRow icon="coins" tint="gold" to="/pricing" name="Plans">What Free, Basic and Pro include and cost.</BoxRow>
            <BoxRow icon="question" tint="purple" to="/faq" name="Questions">Advice, real trades, options, invites and your data.</BoxRow>
            <BoxRow icon="check" tint="green" to="/library" name="Strategy library">StratLab's own strategies with the verdict each earned.</BoxRow>
            <BoxRow icon="mail" tint="blue" to="/contact" name="Contact us">Questions reach a person.</BoxRow>
          </nav>
          <p className="k-small k-muted">Looking for a company? Public company pages are at <span className="gate-path">/stocks/in/SYMBOL</span> for India and <span className="gate-path">/stocks/us/SYMBOL</span> for the US, for example <a className="link" href="/stocks/in/TCS">TCS</a> or <a className="link" href="/stocks/us/AAPL">AAPL</a>.</p>
        </>
      )}
    </>
  );
  return signedIn ? <div className="k-page gate">{body}</div> : <PublicFrame className="gate">{body}</PublicFrame>;
}

