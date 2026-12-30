import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { importWithRetry } from "../lib/lazyRetry";
import { onPausedOpened, openPaused, PAUSED_LABEL, PAUSED_WORDS, usePaused } from "../lib/payPause";

/* The one notice while new payments are paused (lib/payPause.ts), for every page, signed in or not. Plain markup: the landing page draws it too. */

/** The notice in the page, above what can be bought. Nothing while payments are on. */
export function PaymentsPausedNotice() {
  return usePaused() ? <div className="k-notice pay-paused" role="note" aria-label={PAUSED_LABEL} data-testid="payments-paused"><span>{PAUSED_WORDS}</span></div> : null;
}

/** What stands where a pay button was: quiet, says why, and opens the notice. */
export function PayPausedButton({ className = "" }: { className?: string }) {
  return <button type="button" className={`btn outline ${className}`.trim()} aria-haspopup="dialog" onClick={openPaused} data-testid="pay-paused">{PAUSED_LABEL}</button>;
}

const Box = lazy(() => importWithRetry(() => import("./PaymentsPausedDialog")));
/** Draws the notice over the page when it is asked for; once in each half of the site (main.tsx, visitor/visitorMain.tsx). `onOpen` asks the
 * server again, so a page left open since gets its pay buttons back once payments are on. */
export function PaymentsPausedHost({ onOpen }: { onOpen: () => void }) {
  const [open, setOpen] = useState(false);
  const ask = useRef(onOpen);
  ask.current = onOpen;
  useEffect(() => onPausedOpened(() => { setOpen(true); ask.current(); }), []);
  return open ? <Suspense fallback={null}><Box onClose={() => setOpen(false)} /></Suspense> : null;
}
