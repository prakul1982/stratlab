import { guardThisPage } from "../lib/addressGuard";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, useLocation } from "react-router-dom";
import { LoadGuard } from "../components/LoadGuard";
import { Tracking } from "../components/Tracking";
import { pageview } from "../lib/analytics";
import { isPublicForAll, wantsAccount } from "../lib/entry";
import { VisitorApp } from "./VisitorApp";
import { useFeedbackOpen } from "../components/FeedbackOpen";
import { PaymentsPausedHost } from "../components/PaymentsPaused";
import { publicPost } from "../lib/http";
import { seekPart } from "../lib/scrollMemory";

/* The public half of the site, on its own: no sign-in library, no account state, no menu. A page load for someone with no
 * saved sign-in runs this. If the person signs in meanwhile (in another tab) or follows a link into the app, the page
 * loads again as a whole so the app starts. */

/** Whether this browser now has what the app needs (a saved sign-in). */
const signedInNow = () => wantsAccount({ supabaseUrl: window.STRATLAB_CONFIG?.SUPABASE_URL, storage: localStorage });

function Watch() {
  const { pathname, hash } = useLocation();
  useEffect(() => seekPart(hash), [pathname, hash]);             // a link to a part of a page lands on it (Release 236)
  useEffect(() => { pageview(pathname); }, [pathname]);          // usage analytics: off without a key
  // a link from a policy page to an address inside the app, for someone who is signed in: load the whole app
  // (also when the config never loaded on a page anyone can see: the app address can't tell who is signed in, R20-002)
  useEffect(() => { if (!isPublicForAll(pathname) && (signedInNow() || !window.STRATLAB_CONFIG)) location.reload(); }, [pathname]);
  useEffect(() => {
    const on = () => { if (signedInNow() && !isPublicForAll(location.pathname)) location.reload(); };
    window.addEventListener("storage", on);                      // signed in from another tab
    return () => window.removeEventListener("storage", on);
  }, []);
  return null;
}

const FeedbackDialog = lazy(() => import("../components/Feedback"));
/** Help & feedback for a visitor: the dialog downloads only once asked for, and sends with a plain request. */
function VisitorFeedback() {
  const [open, setOpen] = useFeedbackOpen();
  return open ? <Suspense fallback={null}><FeedbackDialog onClose={() => setOpen(false)} me={false} send={(body) => publicPost("/feedback", body)} /></Suspense> : null;
}

export function startVisitor(root: HTMLElement) {
  guardThisPage();
  createRoot(root).render(
    <StrictMode>
      <LoadGuard>
        {/* page moves are not transitions, as in the app (R17-003): a first click shows the next page's loading bar at once */}
        <BrowserRouter useTransitions={false}>
          <Watch />
          <VisitorApp />
          <Tracking />{/* after the page (LIVE8B-004, LIVE8A-017): its arrival never pushes the page down */}
          {/* Help & feedback for a visitor: a plain request, none of the app's account code (owner, 4 Nov) */}
          <VisitorFeedback />
          <PaymentsPausedHost onOpen={() => void import("../lib/currency").then((m) => m.pricingAgain()).catch(() => undefined)} />
        </BrowserRouter>
      </LoadGuard>
    </StrictMode>,
  );
}
