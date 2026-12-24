/** Run this when the browser is free (Safari has no such call: a moment later), but never put off for long by a reader who keeps scrolling.
 *  Returns how to call it off. */
export function whenFree(run: () => void): () => void {
  if (typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(run, { timeout: 250 });
    return () => window.cancelIdleCallback(id);
  }
  const id = window.setTimeout(run, 40);
  return () => window.clearTimeout(id);
}
