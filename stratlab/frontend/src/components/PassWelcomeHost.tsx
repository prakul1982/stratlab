import { lazy, Suspense } from "react";
import { importWithRetry } from "../lib/lazyRetry";
import { useGuideOpen } from "../lib/onboarding";
import { setPassWelcome, usePassWelcome } from "../lib/passWelcome";

/* Where the app shows the big welcome after a private Pro link. Drawn once in the app's frame (Shell); its code is fetched only when there is
 * someone to welcome, and it waits while the first-run question or a tour is open. */
const PassWelcome = lazy(() => importWithRetry(() => import("./PassWelcome")).then((m) => ({ default: m.PassWelcome })));

export function PassWelcomeHost() {
  const w = usePassWelcome();
  const guide = useGuideOpen();
  if (!w || guide) return null;
  return <Suspense fallback={null}><PassWelcome who={w} onClose={() => setPassWelcome(null)} /></Suspense>;
}
