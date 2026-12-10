/** seo161 (Sentry STRATLAB-WEB-6): an error is the page's own only when its stack runs through the site's own scripts. A browser
 *  extension's script injected into the page (`r["@context"].toLowerCase` at /invest:3, Safari, 17 Nov) has frames only in the
 *  page itself or in the extension's files, none in the site's bundle (/assets/… once built, /src/… in development), and is
 *  dropped. An error with no stack at all is kept: there is nothing to tell it by. */
type Frame = { filename?: string };
type Event = { exception?: { values?: { stacktrace?: { frames?: Frame[] } }[] } };

const OURS = /^(?:https?:\/\/[^/]+)?\/(?:assets|src)\//;

export function isOurs(event: Event): boolean {
  const frames = (event.exception?.values ?? []).flatMap((v) => v.stacktrace?.frames ?? []);
  return frames.length == 0 || frames.some((f) => OURS.test(f.filename ?? ""));
}
