import { Link, useLocation } from "react-router-dom";
import { BoxRow, Rows } from "../kit/blocks";
import { emailSignInOn } from "../../lib/signin";

/* The sign-in pages' two halves (30 Dec 2026, the approved picture 111): beside the card with the ways in, what signing in gives. /login, /signup and "Sign in to see …"
 * draw the same (pages/Login.tsx, SiteFrame.tsx SignInFrame), and the start-up frame draws it from the HTML (scripts/seoPages.mjs signInWhy). */

/** What signing in gives, in three boxes beside the card. */
export function SignInWhy() {
  return (
    <div className="lp-in-why">
      <p className="serif lp-in-says">Is your trading idea <em>skill</em> or luck?</p>
      <p className="muted">Test it on years of real prices, read any company from its own filings, and work out your share tax.</p>
      <Rows label="What signing in gives">
        <BoxRow icon="check" tint="green" name="Pro is free for your first 7 days">No card. After that you are on Free.</BoxRow>
        <BoxRow icon="lock" tint="blue" name="No password to remember">{emailSignInOn() ? "Google, or a one-time code by email" : "Your Google account signs you in"}</BoxRow>
        <BoxRow icon="wallet" tint="gold" name="Your money data stays yours">Only you can see it. Delete it any time.</BoxRow>
      </Rows>
    </div>);
}

/** Sign in or Sign up: two addresses of the same page, each keeping what its address asks for (a plan picked on a card). */
export function SignInSwitch({ signup }: { signup: boolean }) {
  const { search } = useLocation();
  return <nav className="lp-in-switch" aria-label="Sign in or sign up"><Link to={`/login${search}`} aria-current={signup ? undefined : "page"}>Sign in</Link><Link to={`/signup${search}`} aria-current={signup ? "page" : undefined}>Sign up</Link></nav>;
}
